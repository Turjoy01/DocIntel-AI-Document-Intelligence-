import type { Line, TaxCode } from "./types";

const FALLBACK_RATES: Record<string, number> = { T10: 0.1, T08: 0.08 };

export interface Bracket {
  code: string;
  base: number;
  tax: number;
}

export interface ComputedTotals {
  brackets: Bracket[];
  subtotal: number;
  tax: number;
  total: number;
}

export function rateOf(code: string, taxCodes: TaxCode[] | undefined): number {
  return taxCodes?.find((t) => t.tax_code === code)?.rate ?? FALLBACK_RATES[code] ?? 0;
}

/** Mirrors the accounting API: tax is floor(base × rate) per tax code, then summed. */
export function computeTotals(lines: Line[], taxCodes: TaxCode[] | undefined): ComputedTotals {
  const bases = new Map<string, number>();
  for (const line of lines) bases.set(line.tax_code, (bases.get(line.tax_code) ?? 0) + line.amount);
  const brackets = [...bases.entries()]
    .sort(([a], [b]) => b.localeCompare(a))
    .map(([code, base]) => ({ code, base, tax: Math.floor(base * rateOf(code, taxCodes)) }));
  const subtotal = brackets.reduce((sum, b) => sum + b.base, 0);
  const tax = brackets.reduce((sum, b) => sum + b.tax, 0);
  return { brackets, subtotal, tax, total: subtotal + tax };
}

export function lineMathOk(line: Line): boolean | null {
  if (line.quantity == null || line.unit_price == null) return null;
  return line.quantity * line.unit_price === line.amount;
}
