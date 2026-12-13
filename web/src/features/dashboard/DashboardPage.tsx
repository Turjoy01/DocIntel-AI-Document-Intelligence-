import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  FileCheck2,
  FileStack,
  GitCompareArrows,
  Search,
  Sparkles,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "../../lib/api";
import { formatRelative, formatYen, humanize } from "../../lib/format";
import { qk, useInvoices, useStats } from "../../lib/queries";
import { ATTENTION, STATUS_META } from "../../lib/status";
import { Badge, Button, Card, EmptyState, Skeleton } from "../../components/ui/primitives";

export function DashboardPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: stats, isLoading: statsLoading } = useStats();
  const { data: invoices = [], isLoading: invLoading } = useInvoices();
  const { data: activity = [] } = useQuery({ queryKey: qk.activity(8), queryFn: () => api.activity(8) });

  const registerReady = useMutation({
    mutationFn: api.registerReady,
    onSuccess: (res) => {
      toast.success(`Approved ${res.registered.length} document${res.registered.length === 1 ? "" : "s"}`);
      qc.invalidateQueries();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const by = stats?.by_status ?? {};
  const amt = stats?.amount_by_status ?? {};
  const readyCount = by.ready ?? 0;
  const reviewCount = (by.needs_review ?? 0) + (by.held ?? 0);
  const blockedCount = (by.blocked ?? 0) + (by.duplicate ?? 0) + (by.error ?? 0);
  const registeredCount = by.registered ?? 0;
  const totalCount = stats?.total ?? 0;

  const kpis = [
    { label: "Total Documents", count: totalCount, amount: Object.values(amt).reduce((a, b) => a + (b ?? 0), 0), icon: FileStack, tone: "text-stone-700 bg-stone-100" },
    { label: "Ready to Approve", count: readyCount, amount: amt.ready ?? 0, icon: FileCheck2, tone: "text-teal-800 bg-teal-50" },
    { label: "Needs Review", count: reviewCount + blockedCount, amount: (amt.needs_review ?? 0) + (amt.held ?? 0) + (amt.duplicate ?? 0), icon: AlertTriangle, tone: "text-amber-700 bg-amber-50" },
    { label: "Approved", count: registeredCount, amount: amt.registered ?? 0, icon: CheckCircle2, tone: "text-emerald-700 bg-emerald-50" },
  ];

  const attention = invoices.filter((i) => ATTENTION.has(i.status));

  if (statsLoading || invLoading) {
    return (
      <div className="mx-auto max-w-[1380px] space-y-6 p-8">
        <Skeleton className="h-36" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28" />)}
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[1380px] space-y-6 p-6 lg:p-8">
      <Card className="border-teal-200/80 bg-gradient-to-r from-teal-50/80 via-white to-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-2xl">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-100/80 px-2.5 py-0.5 text-[11px] font-semibold text-teal-800">
              <Sparkles className="h-3 w-3" />
              PDF · Scanned Images · Excel · CSV
            </div>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-stone-900">AI Document Intelligence Workspace</h1>
            <p className="mt-1 text-sm text-stone-600">
              Ingest multi-page PDFs, scanned receipts, and Excel/CSV ledgers. Validate calculations deterministically, cross-verify documents, and search semantically.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            {totalCount === 0 && (
              <Button variant="primary" onClick={() => navigate("/invoices")}>
                <Upload className="h-4 w-4" />
                Upload documents
              </Button>
            )}
            {readyCount > 0 && (
              <Button variant="primary" onClick={() => registerReady.mutate()} disabled={registerReady.isPending}>
                <CheckCircle2 className="h-4 w-4" />
                Approve {readyCount} ready
              </Button>
            )}
            <Button variant="secondary" onClick={() => navigate("/cross-verify")}>
              <GitCompareArrows className="h-4 w-4 text-teal-700" />
              Cross-Verify
            </Button>
            <Button variant="secondary" onClick={() => navigate("/search")}>
              <Search className="h-4 w-4 text-teal-700" />
              Semantic Search
            </Button>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((kpi, idx) => {
          const Icon = kpi.icon;
          return (
            <motion.div
              key={kpi.label}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.18, delay: idx * 0.03 }}
            >
              <Card className="p-5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-stone-500">{kpi.label}</span>
                  <span className={`flex h-8 w-8 items-center justify-center rounded-xl ${kpi.tone}`}>
                    <Icon className="h-4 w-4" />
                  </span>
                </div>
                <div className="mt-3 flex items-baseline justify-between gap-2">
                  <span className="mono-num text-2xl font-bold text-stone-900">{kpi.count}</span>
                  <span className="mono-num text-xs font-medium text-stone-500">{formatYen(kpi.amount)}</span>
                </div>
              </Card>
            </motion.div>
          );
        })}
      </div>

      {totalCount === 0 ? (
        <EmptyState
          icon={<FileStack className="h-5 w-5" />}
          title="No documents processed yet"
          description="Upload PDFs, scanned images, Excel workbooks, or CSV files to extract structured data, validate calculations, and search semantically."
          action={
            <Button variant="primary" onClick={() => navigate("/invoices")}>
              <Upload className="h-4 w-4" />
              Upload documents
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2 overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#f0eeea] px-5 py-4">
              <div>
                <h3 className="text-sm font-semibold text-stone-900">Validation & Review Queue</h3>
                <p className="text-xs text-stone-500">Exceptions flagged by deterministic math, date, and duplicate checks</p>
              </div>
              <Badge tone={attention.length ? "warning" : "success"}>{attention.length} open</Badge>
            </div>
            {attention.length === 0 ? (
              <div className="px-5 py-12 text-center text-sm text-stone-500">
                All validation checks passed or resolved.
              </div>
            ) : (
              <div className="divide-y divide-[#f0eeea]">
                {attention.map((inv) => {
                  const meta = STATUS_META[inv.status];
                  return (
                    <Link
                      key={inv.id}
                      to={`/invoices/${inv.id}`}
                      className="flex items-center justify-between gap-4 px-5 py-3.5 hover:bg-stone-50/80 transition-colors"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="truncate text-sm font-medium text-stone-900">
                            {inv.supplier_name ?? inv.filename}
                          </span>
                          <Badge tone={meta.tone} dot>{meta.label}</Badge>
                        </div>
                        <p className="mt-0.5 truncate text-xs text-stone-500">
                          {inv.invoice_number ?? inv.filename} — {inv.reason ?? "Requires review"}
                        </p>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="mono-num text-sm font-semibold text-stone-900">{formatYen(inv.total_amount)}</div>
                        <div className="text-[11px] font-medium text-teal-700">Inspect →</div>
                      </div>
                    </Link>
                  );
                })}
              </div>
            )}
          </Card>

          <div className="space-y-5">
            <Card className="p-5 space-y-3">
              <h3 className="text-sm font-semibold text-stone-900">Quick Intelligence Tools</h3>
              <Link
                to="/cross-verify"
                className="flex items-center justify-between rounded-xl border border-[#e7e5e4] bg-stone-50/70 px-3.5 py-2.5 text-xs font-medium text-stone-800 hover:border-teal-300 hover:bg-teal-50/40 transition-colors"
              >
                <span className="flex items-center gap-2"><GitCompareArrows className="h-4 w-4 text-teal-700" /> PDF ↔ PDF / Excel Cross-Verify</span>
                <ArrowRight className="h-3.5 w-3.5 text-stone-400" />
              </Link>
              <Link
                to="/search"
                className="flex items-center justify-between rounded-xl border border-[#e7e5e4] bg-stone-50/70 px-3.5 py-2.5 text-xs font-medium text-stone-800 hover:border-teal-300 hover:bg-teal-50/40 transition-colors"
              >
                <span className="flex items-center gap-2"><Search className="h-4 w-4 text-teal-700" /> Hybrid & Vector Semantic Search</span>
                <ArrowRight className="h-3.5 w-3.5 text-stone-400" />
              </Link>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold text-stone-900">LLM Extraction Usage</h3>
              <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
                <div className="rounded-xl bg-stone-50 p-3">
                  <dt className="text-xs text-stone-500">Live Calls</dt>
                  <dd className="mono-num mt-1 text-base font-semibold text-stone-900">{stats?.usage.calls ?? 0}</dd>
                </div>
                <div className="rounded-xl bg-stone-50 p-3">
                  <dt className="text-xs text-stone-500">Est. Cost</dt>
                  <dd className="mono-num mt-1 text-base font-semibold text-stone-900">
                    ${(stats?.usage.est_cost_usd ?? 0).toFixed(4)}
                  </dd>
                </div>
              </dl>
            </Card>

            <Card className="overflow-hidden">
              <div className="flex items-center justify-between border-b border-[#f0eeea] px-5 py-3.5">
                <h3 className="text-sm font-semibold text-stone-900">Recent Audit Log</h3>
                <Link to="/activity" className="text-xs font-medium text-teal-700 hover:text-teal-800">View all</Link>
              </div>
              <div className="divide-y divide-[#f0eeea]">
                {activity.length === 0 ? (
                  <div className="px-5 py-6 text-center text-xs text-stone-500">No events yet.</div>
                ) : (
                  activity.map((item) => (
                    <div key={item.id} className="flex items-start gap-2.5 px-5 py-2.5 text-xs">
                      <Clock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-stone-400" />
                      <div className="min-w-0 flex-1">
                        <span className="font-medium text-stone-800">{humanize(item.action)}</span>
                        <span className="text-stone-500"> · {item.actor}</span>
                      </div>
                      <span className="shrink-0 text-stone-400">{formatRelative(item.at)}</span>
                    </div>
                  ))
                )}
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
