import { useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileSpreadsheet, FileText, Loader2, Search, Upload } from "lucide-react";
import { toast } from "sonner";
import { api, pageUrl } from "../../lib/api";
import { cn } from "../../lib/cn";
import { formatYen } from "../../lib/format";
import { qk, useInvoices } from "../../lib/queries";
import { IN_FLIGHT, STATUS_META, STATUS_TABS } from "../../lib/status";
import { Badge, Button, Card, EmptyState, Input, Skeleton } from "../../components/ui/primitives";

export function InboxPage() {
  const [tab, setTab] = useState("all");
  const [search, setSearch] = useState("");
  const [dragging, setDragging] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const qc = useQueryClient();

  const { data: invoices = [], isLoading } = useInvoices();

  const upload = useMutation({
    mutationFn: (files: File[]) => api.upload(files),
    onSuccess: (created) => {
      toast.success(`Uploaded ${created.length} file${created.length === 1 ? "" : "s"}`);
      qc.invalidateQueries({ queryKey: qk.invoices });
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const registerReady = useMutation({
    mutationFn: api.registerReady,
    onSuccess: (res) => {
      toast.success(`Registered ${res.registered.length} invoice${res.registered.length === 1 ? "" : "s"}`);
      if (res.failed.length) toast.error(`${res.failed.length} failed to register`);
      qc.invalidateQueries();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const activeTab = STATUS_TABS.find((t) => t.key === tab) ?? STATUS_TABS[0]!;
  const readyCount = invoices.filter((i) => i.status === "ready").length;

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return invoices.filter((inv) => {
      if (activeTab.statuses && !activeTab.statuses.includes(inv.status)) return false;
      if (!q) return true;
      return [inv.filename, inv.supplier_name, inv.invoice_number, inv.partner_code, inv.reason]
        .filter(Boolean)
        .some((v) => v!.toLowerCase().includes(q));
    });
  }, [invoices, activeTab, search]);

  const handleFiles = (list: FileList | null) => {
    const files = Array.from(list ?? []);
    if (files.length) upload.mutate(files);
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-5 p-6 lg:p-8 pb-24">
      <input
        ref={fileRef}
        type="file"
        multiple
        accept=".pdf,.jpg,.jpeg,.png,.webp,.tif,.tiff,.xlsx,.xls,.csv"
        className="hidden"
        onChange={(e) => {
          handleFiles(e.target.files);
          e.target.value = "";
        }}
      />

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFiles(e.dataTransfer.files);
        }}
        className={cn(
          "flex flex-wrap items-center justify-between gap-4 rounded-xl border-2 border-dashed bg-white px-5 py-4 transition-colors",
          dragging ? "border-teal-600 bg-teal-50/50" : "border-stone-200 hover:border-stone-300",
        )}
      >
        <div className="flex items-center gap-3.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700">
            <Upload className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-semibold text-slate-900">Drop business documents here</div>
            <div className="text-xs text-slate-500">PDF (digital or scanned), JPG, PNG, TIFF, XLSX, XLS, CSV — multiple files supported</div>
          </div>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="primary" onClick={() => fileRef.current?.click()} disabled={upload.isPending}>
            <Upload className="h-4 w-4" />
            Select files
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1 rounded-xl border border-[#e7e5e4] bg-white p-1">
          {STATUS_TABS.map((t) => {
            const count = t.statuses ? invoices.filter((i) => t.statuses!.includes(i.status)).length : invoices.length;
            const active = t.key === tab;
            return (
              <button
                key={t.key}
                onClick={() => setTab(t.key)}
                className={cn(
                  "flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                  active ? "bg-teal-700 text-white shadow-xs" : "text-stone-600 hover:bg-stone-100 hover:text-stone-900",
                )}
              >
                {t.label}
                <span className={cn("mono-num rounded-full px-1.5 py-0.2 text-[10px]", active ? "bg-white/20 text-white" : "bg-slate-100 text-slate-500")}>
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Filter supplier, number…" className="pl-9" />
        </div>
      </div>

      {isLoading ? (
        <Skeleton className="h-80" />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-5 w-5" />}
          title={invoices.length === 0 ? "Inbox is empty" : "No documents match this filter"}
          description={
            invoices.length === 0
              ? "Drag and drop PDFs, scanned images, Excel workbooks, or CSV files above to start extraction."
              : "Try switching status tabs or clearing your search query."
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-[#eef0f4] bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3 pl-4 pr-2">Document</th>
                  <th className="px-3 py-3">Supplier</th>
                  <th className="px-3 py-3">Invoice No.</th>
                  <th className="px-3 py-3">Issue Date</th>
                  <th className="px-3 py-3 text-right">Total</th>
                  <th className="px-3 py-3">Checks</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="py-3 pl-2 pr-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#eef0f4]">
                {filtered.map((inv) => {
                  const meta = STATUS_META[inv.status];
                  const inFlight = IN_FLIGHT.has(inv.status);
                  const pct = inv.checks_total ? Math.round((inv.checks_passed / inv.checks_total) * 100) : 0;
                  return (
                    <tr key={inv.id} className="group hover:bg-slate-50/80 transition-colors">
                      <td className="py-3 pl-4 pr-2">
                        <Link to={`/invoices/${inv.id}`} className="flex items-center gap-3">
                          {inv.doc_kind === "spreadsheet" ? (
                            <div className="flex h-10 w-8 shrink-0 items-center justify-center rounded border border-emerald-200 bg-emerald-50 text-emerald-700">
                              <FileSpreadsheet className="h-4 w-4" />
                            </div>
                          ) : (
                            <img
                              src={pageUrl(inv.id, 1)}
                              alt={inv.filename}
                              loading="lazy"
                              className="h-10 w-8 shrink-0 rounded border border-slate-200 bg-slate-50 object-cover"
                            />
                          )}
                          <div className="min-w-0">
                            <div className="truncate font-medium text-stone-900 group-hover:text-teal-800">{inv.filename}</div>
                            <div className="text-[11px] text-slate-400">
                              {inv.doc_kind === "spreadsheet"
                                ? `${inv.sheet_count || 1} ${(inv.sheet_count || 1) === 1 ? "sheet" : "sheets"}`
                                : `${inv.page_count} ${inv.page_count === 1 ? "page" : "pages"}`}
                            </div>
                          </div>
                        </Link>
                      </td>
                      <td className="px-3 py-3">
                        <div className="font-medium text-slate-800">{inv.supplier_name ?? "—"}</div>
                        {inv.customer_name && (
                          <span className="text-[11px] text-slate-500">To: {inv.customer_name}</span>
                        )}
                      </td>
                      <td className="mono-num px-3 py-3 text-xs text-slate-700">{inv.invoice_number ?? "—"}</td>
                      <td className="mono-num px-3 py-3 text-xs text-slate-600">{inv.issue_date ?? "—"}</td>
                      <td className="mono-num px-3 py-3 text-right font-medium text-slate-900">{formatYen(inv.total_amount)}</td>
                      <td className="px-3 py-3">
                        {inFlight ? (
                          <span className="inline-flex items-center gap-1.5 text-xs text-sky-600">
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            {inv.status === "queued" ? "Queued" : "Reading…"}
                          </span>
                        ) : (
                          <div className="w-24">
                            <div className="flex items-center justify-between text-[11px] text-slate-500">
                              <span className="mono-num">{inv.checks_passed}/{inv.checks_total}</span>
                            </div>
                            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                              <div
                                style={{ width: `${pct}%` }}
                                className={cn(
                                  "h-full rounded-full",
                                  pct === 100 ? "bg-emerald-500" : inv.status === "needs_review" ? "bg-amber-400" : "bg-rose-500",
                                )}
                              />
                            </div>
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-3">
                        <Badge tone={meta.tone} dot>{meta.label}</Badge>
                        {inv.accounting_id && (
                          <div className="mono-num mt-0.5 text-[11px] text-emerald-700">{inv.accounting_id}</div>
                        )}
                        {inv.reason && !inv.accounting_id && (
                          <div className="mt-0.5 max-w-[220px] truncate text-[11px] text-slate-500" title={inv.reason}>
                            {inv.reason}
                          </div>
                        )}
                      </td>
                      <td className="py-3 pl-2 pr-4 text-right">
                        <Link
                          to={`/invoices/${inv.id}`}
                          className="inline-flex h-8 items-center rounded-lg border border-stone-200 bg-white px-3 text-xs font-medium text-stone-700 hover:border-teal-400 hover:bg-teal-50 hover:text-teal-800 transition-colors"
                        >
                          {inv.status === "registered" ? "Inspect" : "Review"}
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {readyCount > 0 && (
        <div className="fixed bottom-6 left-1/2 z-30 flex -translate-x-1/2 items-center gap-4 rounded-2xl border border-teal-200 bg-white/95 px-5 py-3 shadow-[0_12px_28px_-6px_rgba(28,25,23,0.16)] backdrop-blur-sm">
          <div className="text-sm text-stone-700">
            <span className="mono-num font-semibold text-teal-800">{readyCount}</span> document{readyCount === 1 ? "" : "s"} passed all verification checks
          </div>
          <Button variant="primary" onClick={() => registerReady.mutate()} disabled={registerReady.isPending}>
            <CheckCircle2 className="h-4 w-4" />
            {registerReady.isPending ? "Approving…" : `Approve ${readyCount} ready`}
          </Button>
        </div>
      )}
    </div>
  );
}
