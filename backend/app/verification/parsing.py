import re
import unicodedata
from datetime import date

ERAS = {"令和": 2018, "平成": 1988, "昭和": 1925, "R": 2018, "H": 1988, "S": 1925}
NEGATIVE_MARKS = ("△", "▲", "-", "−", "ー", "–")
_DIGITS = re.compile(r"\d+")


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def parse_amount(text: str | None) -> int | None:
    if text is None:
        return None
    s = normalize(text)
    if not s or s in {"-", "—", "なし"}:
        return None
    s = re.sub(r"[$€£¥￥円,\s]|USD|EUR|GBP|JPY", "", s).rstrip("-−")
    negative = s.startswith(NEGATIVE_MARKS) or (s.startswith("(") and s.endswith(")"))
    s = s.lstrip("".join(NEGATIVE_MARKS)).strip("()")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        raise ValueError(f"not a numeric amount: {text!r}")
    value = int(round(float(s)))
    return -value if negative else value


def parse_quantity(text: str | None) -> int | None:
    if text is None or not normalize(text):
        return None
    s = normalize(text).replace(",", "")
    if not re.fullmatch(r"\d+(\.0+)?", s):
        raise ValueError(f"not a whole quantity: {text!r}")
    return int(s.split(".")[0])


def parse_date(text: str | None, reference_year: int | None = None) -> date | None:
    if not text:
        return None
    s = normalize(text).replace(" ", "")
    era_match = re.match(r"(令和|平成|昭和|[RHS])\.?(元|\d+)[年./-]", s)
    year: int | None = None
    if era_match:
        era, era_year = era_match.groups()
        year = ERAS[era] + (1 if era_year == "元" else int(era_year))
        s = s[era_match.end():]
        parts = _DIGITS.findall(s)[:2]
    else:
        parts = _DIGITS.findall(s)
        if parts and len(parts[0]) == 4:
            year, parts = int(parts[0]), parts[1:3]
        else:
            parts = parts[:2]
    year = year or reference_year
    if year is None or len(parts) < 2:
        raise ValueError(f"unrecognised date: {text!r}")
    return date(year, int(parts[0]), int(parts[1]))


def parse_rate(text: str | None) -> float | None:
    if not text:
        return None
    s = normalize(text)
    if "軽減" in s or "※" in s:
        return 0.08
    match = re.search(r"\d+(\.\d+)?", s)
    return float(match.group()) / 100 if match else None


def normalize_name(name: str) -> str:
    s = normalize(name).replace(" ", "")
    for token in ("株式会社", "有限会社", "合同会社", "(株)", "(有)", "㈱", "㈲", "御中", "様"):
        s = s.replace(normalize(token), "")
    return s.lower()


def normalize_registration(number: str | None) -> str | None:
    if not number:
        return None
    digits = re.sub(r"\D", "", normalize(number))
    return f"T{digits}" if len(digits) == 13 else None
