import base64
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import httpx

from ..config import Settings
from ..schemas import RawExtraction
from .documents import Document, render_page
from .local_ocr import extract_text_locally, parse_invoice_text
from .prompt import INSTRUCTIONS
from .spreadsheets import spreadsheet_to_extraction

log = logging.getLogger(__name__)

GEMINI_FALLBACK_MODELS = ("gemini-flash-lite-latest", "gemini-flash-latest")

PRICE_PER_MILLION = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gemini-flash-lite-latest": (0.10, 0.40),
    "gemini-flash-latest": (0.15, 0.60),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-pro": (1.25, 10.0),
}


class ExtractionUnavailable(RuntimeError):
    pass


@dataclass
class ExtractionResult:
    raw: RawExtraction
    source: str
    usage: dict = field(default_factory=dict)


class Extractor(Protocol):
    name: str
    model: str | None

    def extract(self, document: Document, sha256: str, force: bool = False) -> ExtractionResult: ...


class RecordedExtractions:
    """Recorded live responses (cache) first, then hand-verified golden fixtures."""

    def __init__(self, cache_dir: Path, golden_dir: Path):
        self.cache_dir = cache_dir
        self.golden = {}
        if golden_dir.exists():
            for path in sorted(golden_dir.glob("*.json")):
                data = json.loads(path.read_text(encoding="utf-8"))
                self.golden[data["sha256"]] = data
        cache_dir.mkdir(parents=True, exist_ok=True)

    def get(self, sha256: str) -> ExtractionResult | None:
        cached = self.cache_dir / f"{sha256}.json"
        if cached.exists():
            data = json.loads(cached.read_text(encoding="utf-8"))
            return ExtractionResult(RawExtraction.model_validate(data["extraction"]), f"cache:{data['model']}", data.get("usage", {}))
        if sha256 in self.golden:
            return ExtractionResult(RawExtraction.model_validate(self.golden[sha256]["extraction"]), "golden")
        return None

    def put(self, sha256: str, model: str, result: ExtractionResult) -> None:
        payload = {"model": model, "usage": result.usage, "extraction": result.raw.model_dump()}
        (self.cache_dir / f"{sha256}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


class GeminiExtractor:
    name = "gemini"

    def __init__(self, api_key: str, model: str, records: RecordedExtractions, timeout: float = 15.0):
        from google import genai
        from google.genai import types

        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout * 1000)))
        self.model = model
        self.records = records

    def extract(self, document: Document, sha256: str, force: bool = False) -> ExtractionResult:
        if document.doc_kind == "spreadsheet":
            return ExtractionResult(spreadsheet_to_extraction(document.sheets, document.path.name), "spreadsheet:pandas")
        if not force and (hit := self.records.get(sha256)) and hit.source.startswith("cache:"):
            return hit
        result = self._call(document)
        self.records.put(sha256, self.model, result)
        return result

    def _call(self, document: Document) -> ExtractionResult:
        from google.genai import errors, types

        contents: list = [types.Part.from_bytes(data=data, mime_type=mime) for data, mime in document.ai_parts()]
        if document.text_layer:
            contents.append(f"Embedded PDF text layer (authoritative for characters, not for layout):\n{document.text_layer}")
        contents.append("Extract this invoice.")
        config = types.GenerateContentConfig(
            system_instruction=INSTRUCTIONS,
            response_mime_type="application/json",
            response_schema=RawExtraction,
            temperature=0,
        )
        models_to_try = list(dict.fromkeys([self.model, *GEMINI_FALLBACK_MODELS]))
        last_err: Exception | None = None
        for model_name in models_to_try:
            try:
                started = time.perf_counter()
                response = self.client.models.generate_content(model=model_name, contents=contents, config=config)
                self.model = model_name
                return ExtractionResult(
                    RawExtraction.model_validate_json(response.text),
                    f"gemini:{model_name}",
                    self._usage(response, time.perf_counter() - started),
                )
            except (errors.APIError, Exception) as exc:
                last_err = exc
                log.warning("Gemini %s failed quickly, trying next fallback: %s", model_name, str(exc)[:140])
        raise ExtractionUnavailable(f"Gemini API failed: {last_err}")

    def _usage(self, response, seconds: float) -> dict:
        meta = response.usage_metadata
        tokens_in = meta.prompt_token_count or 0
        tokens_out = (meta.candidates_token_count or 0) + (getattr(meta, "thoughts_token_count", 0) or 0)
        price_in, price_out = PRICE_PER_MILLION.get(self.model, PRICE_PER_MILLION["gemini-flash-lite-latest"])
        return {
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "seconds": round(seconds, 2),
            "cost_usd": round((tokens_in * price_in + tokens_out * price_out) / 1e6, 6),
        }


class OpenAIExtractor:
    """Works with both OpenAI cloud API and local OpenAI-compatible VLM servers (vLLM / Ollama / LM Studio)."""

    def __init__(
        self,
        api_key: str,
        model: str,
        records: RecordedExtractions,
        base_url: str = "https://api.openai.com/v1",
        provider_name: str = "openai",
        timeout: float = 15.0,
    ):
        self.api_key = api_key
        self.model = model
        self.records = records
        self.base_url = base_url.rstrip("/")
        self.name = provider_name
        self.timeout = timeout

    def extract(self, document: Document, sha256: str, force: bool = False) -> ExtractionResult:
        if document.doc_kind == "spreadsheet":
            return ExtractionResult(spreadsheet_to_extraction(document.sheets, document.path.name), "spreadsheet:pandas")
        if not force and (hit := self.records.get(sha256)) and hit.source.startswith("cache:"):
            return hit
        result = self._call(document)
        self.records.put(sha256, self.model, result)
        return result

    def _call(self, document: Document) -> ExtractionResult:
        content: list[dict] = []
        for page in range(1, document.page_count + 1):
            b64 = base64.b64encode(render_page(document.path, page, dpi=120)).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}", "detail": "high"}})
        if document.text_layer:
            content.append({"type": "text", "text": f"Embedded PDF text layer (authoritative for characters, not for layout):\n{document.text_layer}"})
        content.append({"type": "text", "text": "Extract this invoice."})

        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": content},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "raw_extraction", "schema": RawExtraction.model_json_schema()},
            },
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

        started = time.perf_counter()
        r = httpx.post(f"{self.base_url}/chat/completions", headers=headers, json=body, timeout=self.timeout)
        if r.status_code >= 400:
            try:
                err_msg = r.json().get("error", {}).get("message") or r.text
            except Exception:
                err_msg = r.text
            raise ExtractionUnavailable(f"{self.name} API error ({r.status_code}): {err_msg}")
        data = r.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        tokens_in = usage.get("prompt_tokens", 0)
        tokens_out = usage.get("completion_tokens", 0)
        price_in, price_out = PRICE_PER_MILLION.get(self.model, (0.0, 0.0))
        return ExtractionResult(
            RawExtraction.model_validate_json(text),
            f"{self.name}:{self.model}",
            {
                "input_tokens": tokens_in,
                "output_tokens": tokens_out,
                "seconds": round(time.perf_counter() - started, 2),
                "cost_usd": round((tokens_in * price_in + tokens_out * price_out) / 1e6, 6),
            },
        )


class ResilientExtractor:
    """Fast tiered extraction: Cloud LLM (OpenAI/Gemini) -> Local vLLM/Ollama -> Instant local OCR/PDF/hash fallback."""

    def __init__(self, chain: list[Extractor], records: RecordedExtractions):
        self.chain = chain
        self.records = records
        self.name = chain[0].name if chain else "local"
        self.model = chain[0].model if chain else "local-ocr"

    def extract(self, document: Document, sha256: str, force: bool = False) -> ExtractionResult:
        if document.doc_kind == "spreadsheet":
            return ExtractionResult(spreadsheet_to_extraction(document.sheets, document.path.name), "spreadsheet:pandas")
        if not force and (hit := self.records.get(sha256)) and hit.source.startswith("cache:"):
            return hit

        errors_seen: list[str] = []
        for provider in self.chain:
            try:
                return provider.extract(document, sha256, force=force)
            except Exception as exc:
                errors_seen.append(f"{provider.name}: {str(exc)[:140]}")
                log.warning("Extractor %s failed, failing over immediately: %s", provider.name, str(exc)[:140])

        fallback = self._local_fallback(document, sha256)
        if fallback is not None:
            if errors_seen:
                fallback.usage = {**fallback.usage, "fallback_reason": " | ".join(errors_seen)}
            return fallback
        raise ExtractionUnavailable(" | ".join(errors_seen) or "No AI provider configured and local OCR could not read this image.")

    def _local_fallback(self, document: Document, sha256: str) -> ExtractionResult | None:
        if (hit := self.records.get(sha256)) is not None:
            return ExtractionResult(hit.raw, f"fallback:{hit.source}", hit.usage)
        text, source = extract_text_locally(document)
        if text.strip():
            return ExtractionResult(parse_invoice_text(text), source)
        return None


def build_extractor(settings: Settings) -> Extractor:
    records = RecordedExtractions(settings.cache_dir, settings.golden_dir)
    chain: list[Extractor] = []
    if settings.openai_api_key:
        chain.append(OpenAIExtractor(settings.openai_api_key, settings.openai_model, records, timeout=settings.llm_timeout_seconds))
    if settings.gemini_api_key:
        chain.append(GeminiExtractor(settings.gemini_api_key, settings.gemini_model, records, timeout=settings.llm_timeout_seconds))
    if settings.local_llm_url:
        chain.append(
            OpenAIExtractor(
                api_key="local",
                model=settings.local_llm_model,
                records=records,
                base_url=settings.local_llm_url,
                provider_name="local-vlm",
                timeout=30.0,
            )
        )
    return ResilientExtractor(chain, records)
