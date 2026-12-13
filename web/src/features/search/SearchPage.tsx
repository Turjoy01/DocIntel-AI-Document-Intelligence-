import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FileSpreadsheet, FileText, Search, Sparkles } from "lucide-react";
import { api } from "../../lib/api";
import { cn } from "../../lib/cn";
import { formatYen } from "../../lib/format";
import { STATUS_META } from "../../lib/status";
import { Badge, Card, EmptyState, Input, Select, Skeleton } from "../../components/ui/primitives";

export function SearchPage() {
  const [q, setQ] = useState("");
  const [mode, setMode] = useState<"hybrid" | "keyword" | "semantic">("hybrid");
  const [status, setStatus] = useState("");
  const [minAmount, setMinAmount] = useState("");
  const [maxAmount, setMaxAmount] = useState("");

  const { data: hits = [], isLoading } = useQuery({
    queryKey: ["search", q, mode, status, minAmount, maxAmount],
    queryFn: () => api.search({ q, mode, status: status || undefined, min_amount: minAmount || undefined, max_amount: maxAmount || undefined }),
  });

  return (
    <div className="mx-auto max-w-[1440px] space-y-5 p-6 lg:p-8">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-900">Document Search</h2>
        <p className="mt-0.5 text-sm text-slate-500">
          Keyword filtering and vector semantic search across extracted fields, PDF text layers, and Excel/CSV sheets
        </p>
      </div>

      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[240px]">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search by supplier, invoice no., line item, or concept (e.g. GPU, Freight, INV-2026)…"
              className="pl-9"
            />
          </div>
          <div className="flex items-center rounded-lg border border-slate-200 bg-slate-50 p-0.5">
            {(["hybrid", "keyword", "semantic"] as const).map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={cn(
                  "rounded-md px-3 py-1.5 text-xs font-medium capitalize transition-colors cursor-pointer",
                  mode === m ? "bg-white text-teal-800 shadow-xs" : "text-stone-600 hover:text-stone-900",
                )}
              >
                {m}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            {Object.entries(STATUS_META).map(([k, v]) => (
              <option key={k} value={k}>{v.label}</option>
            ))}
          </Select>
          <Input type="number" placeholder="Min amount" value={minAmount} onChange={(e) => setMinAmount(e.target.value)} />
          <Input type="number" placeholder="Max amount" value={maxAmount} onChange={(e) => setMaxAmount(e.target.value)} />
        </div>
      </Card>

      {isLoading ? (
        <Skeleton className="h-64" />
      ) : hits.length === 0 ? (
        <EmptyState
          icon={<Search className="h-5 w-5" />}
          title="No matching documents"
          description="Try broadening your search query, switching to Semantic/Hybrid mode, or clearing amount filters."
        />
      ) : (
        <div className="space-y-2.5">
          {hits.map((hit) => {
            const inv = hit.invoice;
            const meta = STATUS_META[inv.status];
            return (
              <Link key={inv.id} to={`/invoices/${inv.id}`} className="block">
                <Card className="p-4 hover:border-teal-400 hover:shadow-sm transition-all">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        {inv.doc_kind === "spreadsheet" ? (
                          <FileSpreadsheet className="h-4 w-4 text-emerald-600 shrink-0" />
                        ) : (
                          <FileText className="h-4 w-4 text-teal-700 shrink-0" />
                        )}
                        <span className="font-semibold text-slate-900">{inv.supplier_name ?? inv.filename}</span>
                        <span className="mono-num text-xs text-slate-500">{inv.invoice_number ?? inv.filename}</span>
                        <Badge tone={meta.tone} dot>{meta.label}</Badge>
                        <Badge tone="primary">
                          <Sparkles className="h-3 w-3" /> {Math.round(hit.score * 100)}% {hit.match_type}
                        </Badge>
                      </div>
                      {hit.snippet && (
                        <p className="mt-1.5 line-clamp-2 text-xs text-slate-600">{hit.snippet}</p>
                      )}
                    </div>
                    <div className="text-right shrink-0">
                      <div className="mono-num text-base font-semibold text-slate-900">{formatYen(inv.total_amount)}</div>
                      <div className="mono-num text-[11px] text-slate-400">{inv.issue_date ?? inv.filename}</div>
                    </div>
                  </div>
                </Card>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
