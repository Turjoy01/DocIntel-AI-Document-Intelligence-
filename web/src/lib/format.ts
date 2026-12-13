const num = new Intl.NumberFormat("en-US");
const dateTime = new Intl.DateTimeFormat("en-US", {
  year: "numeric",
  month: "short",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});
const relative = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

export const MINUS = "\u2212";

export function formatNumber(n: number): string {
  return n < 0 ? `${MINUS}${num.format(-n)}` : num.format(n);
}

export function formatYen(n: number | null | undefined, currency = "USD"): string {
  if (n == null) return "—";
  const sym = currency === "JPY" ? "¥" : currency === "EUR" ? "€" : currency === "GBP" ? "£" : "$";
  return n < 0 ? `${MINUS}${sym}${num.format(-n)}` : `${sym}${num.format(n)}`;
}

export function formatSigned(n: number): string {
  return n > 0 ? `+${num.format(n)}` : formatNumber(n);
}

export function formatDateTime(iso: string): string {
  return dateTime.format(new Date(iso));
}

export function formatRelative(iso: string): string {
  const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000);
  const abs = Math.abs(seconds);
  if (abs < 60) return relative.format(seconds, "second");
  if (abs < 3600) return relative.format(Math.round(seconds / 60), "minute");
  if (abs < 86400) return relative.format(Math.round(seconds / 3600), "hour");
  return relative.format(Math.round(seconds / 86400), "day");
}

export function humanize(value: string): string {
  const text = value.replace(/[_.-]+/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function parseInteger(text: string): number | null {
  const normalized = text.replace(/[,\s¥]/g, "").replace(/[\u2212△▲]/g, "-");
  if (!/^-?\d+$/.test(normalized)) return null;
  return Number(normalized);
}
