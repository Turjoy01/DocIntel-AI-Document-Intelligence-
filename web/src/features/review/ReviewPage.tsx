import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Info,
  PauseCircle,
  Plus,
  RefreshCw,
  Save,
  Send,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "../../lib/api";
import { cn } from "../../lib/cn";
import { formatDateTime, formatSigned, formatYen, humanize, parseInteger } from "../../lib/format";
import { qk, useInvoice, useInvoices } from "../../lib/queries";
import { CLOSED, STATUS_META } from "../../lib/status";
import { computeTotals, lineMathOk } from "../../lib/tax";
import type { CheckLevel, Draft, Line } from "../../lib/types";
import { Badge, Button, Card, Dialog, Input, Kbd, Skeleton } from "../../components/ui/primitives";
import { DocumentViewer } from "./DocumentViewer";
import { SpreadsheetViewer } from "./SpreadsheetViewer";

const CHECK_ICON: Record<CheckLevel, { icon: typeof CheckCircle2; cls: string; bg: string }> = {
  pass: { icon: CheckCircle2, cls: "text-emerald-600", bg: "bg-emerald-50 border-emerald-200" },
  info: { icon: Info, cls: "text-sky-600", bg: "bg-sky-50 border-sky-200" },
  warn: { icon: AlertTriangle, cls: "text-amber-600", bg: "bg-amber-50 border-amber-200" },
  fail: { icon: XCircle, cls: "text-rose-600", bg: "bg-rose-50 border-rose-200" },
};

export function ReviewPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: invoice, isLoading } = useInvoice(id);
  const { data: allInvoices = [] } = useInvoices();
  const taxCodes = [
    { tax_code: "T10", rate: 0.1, label: "10%" },
    { tax_code: "T08", rate: 0.08, label: "8%" },
    { tax_code: "T00", rate: 0.0, label: "0%" },
  ];
  const { data: activity = [] } = useQuery({
    queryKey: qk.invoiceActivity(id ?? ""),
    queryFn: () => api.invoiceActivity(id!),
    enabled: Boolean(id),
  });

  const [tab, setTab] = useState<"data" | "checks" | "history">("data");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [dirty, setDirty] = useState(false);
  const [split, setSplit] = useState(54);
  const draggingSplit = useRef(false);

  const [holdOpen, setHoldOpen] = useState(false);
  const [holdReason, setHoldReason] = useState("Requested corrected invoice from supplier");
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("Duplicate or invalid document");
  const [payloadOpen, setPayloadOpen] = useState(false);
  const [payloadJson, setPayloadJson] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    if (invoice?.draft) {
      setDraft(structuredClone(invoice.draft));
      setDirty(false);
    }
  }, [invoice?.id, invoice?.updated_at]);

  const idx = allInvoices.findIndex((i) => i.id === id);
  const prevId = idx > 0 ? allInvoices[idx - 1]?.id : null;
  const nextId = idx >= 0 && idx < allInvoices.length - 1 ? allInvoices[idx + 1]?.id : null;

  const invalidate = useCallback(() => {
    if (!id) return;
    qc.invalidateQueries({ queryKey: qk.invoice(id) });
    qc.invalidateQueries({ queryKey: qk.invoiceActivity(id) });
    qc.invalidateQueries({ queryKey: qk.invoices });
    qc.invalidateQueries({ queryKey: qk.stats });
    qc.invalidateQueries({ queryKey: qk.partners });
    qc.invalidateQueries({ queryKey: qk.ledger });
  }, [id, qc]);

  const saveMut = useMutation({
    mutationFn: (next: Draft) => api.saveDraft(id!, next),
    onSuccess: () => {
      setDirty(false);
      toast.success("Changes saved and re-verified");
      invalidate();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const annMut = useMutation({
    mutationFn: ({ index, action }: { index: number; action: "apply" | "dismiss" }) => api.resolveAnnotation(id!, index, action),
    onSuccess: (_, vars) => {
      toast.success(vars.action === "apply" ? "Applied handwritten change" : "Dismissed annotation");
      invalidate();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const reextractMut = useMutation({
    mutationFn: () => api.reextract(id!),
    onSuccess: () => {
      toast.success("Re-extracted invoice");
      invalidate();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const holdMut = useMutation({
    mutationFn: (reason: string) => api.hold(id!, reason),
    onSuccess: () => {
      setHoldOpen(false);
      toast.success("Invoice placed on hold");
      invalidate();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const releaseMut = useMutation({
    mutationFn: () => api.release(id!),
    onSuccess: () => {
      toast.success("Released from hold");
      invalidate();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const rejectMut = useMutation({
    mutationFn: (reason: string) => api.reject(id!, reason),
    onSuccess: () => {
      setRejectOpen(false);
      toast.success("Invoice rejected");
      invalidate();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const registerMut = useMutation({
    mutationFn: () => api.register(id!),
    onSuccess: (updated) => {
      setPayloadOpen(false);
      if (updated.status === "registered") {
        toast.success(`Registered as ${updated.accounting_id}`);
      } else {
        toast.error(updated.reason ?? "Registration rejected by accounting API");
      }
      invalidate();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const openPayloadPreview = useCallback(async () => {
    if (!id) return;
    if (dirty && draft) {
      await saveMut.mutateAsync(draft);
    }
    try {
      const p = await api.payload(id);
      setPayloadJson(p);
      setPayloadOpen(true);
    } catch (err) {
      toast.error((err as Error).message);
    }
  }, [id, dirty, draft, saveMut]);

  const blockingChecks = useMemo(() => (invoice?.checks ?? []).filter((c) => c.level === "fail"), [invoice?.checks]);
  const isClosed = invoice ? CLOSED.has(invoice.status) : false;
  const canRegister = Boolean(invoice && !isClosed && blockingChecks.length === 0 && draft);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing = target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (dirty && draft && !isClosed) saveMut.mutate(draft);
        return;
      }
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
        e.preventDefault();
        if (canRegister) openPayloadPreview();
        return;
      }
      if (typing) return;
      if (e.key.toLowerCase() === "j" && nextId) navigate(`/invoices/${nextId}`);
      if (e.key.toLowerCase() === "k" && prevId) navigate(`/invoices/${prevId}`);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [dirty, draft, isClosed, canRegister, nextId, prevId, navigate, saveMut, openPayloadPreview]);

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!draggingSplit.current) return;
      const pct = Math.min(70, Math.max(35, (e.clientX / window.innerWidth) * 100));
      setSplit(pct);
    };
    const onUp = () => {
      draggingSplit.current = false;
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, []);

  if (isLoading || !invoice) {
    return (
      <div className="p-8 space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-[72vh]" />
      </div>
    );
  }

  const meta = STATUS_META[invoice.status];
  const computed = computeTotals(draft?.lines ?? [], taxCodes);
  const lowConf = new Set(invoice.raw?.low_confidence_fields ?? []);
  const deltaTotal = draft?.total_amount != null ? draft.total_amount - computed.total : 0;

  const patchDraft = (patch: Partial<Draft>) => {
    if (!draft || isClosed) return;
    setDraft({ ...draft, ...patch });
    setDirty(true);
  };

  const patchLine = (index: number, patch: Partial<Line>) => {
    if (!draft || isClosed) return;
    const lines = draft.lines.map((l, i) => (i === index ? { ...l, ...patch } : l));
    setDraft({ ...draft, lines });
    setDirty(true);
  };

  const addLine = () => {
    if (!draft || isClosed) return;
    setDraft({
      ...draft,
      lines: [...draft.lines, { description: "", quantity: null, unit: "式", unit_price: null, amount: 0, tax_code: "T10" }],
    });
    setDirty(true);
  };

  const removeLine = (index: number) => {
    if (!draft || isClosed || draft.lines.length <= 1) return;
    setDraft({ ...draft, lines: draft.lines.filter((_, i) => i !== index) });
    setDirty(true);
  };

  const syncTotalsFromLines = () => {
    if (!draft || isClosed) return;
    patchDraft({ subtotal: computed.subtotal, tax_amount: computed.tax, total_amount: computed.total });
  };

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col overflow-hidden">
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-[#e7e5e4] bg-white px-4">
        <div className="flex items-center gap-3 min-w-0">
          <Link to="/invoices" className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900">
            <ArrowLeft className="h-3.5 w-3.5" /> Inbox
          </Link>
          <span className="text-slate-300">/</span>
          <span className="truncate text-sm font-semibold text-slate-900">{invoice.filename}</span>
          <Badge tone={meta.tone} dot>{meta.label}</Badge>
          {invoice.accounting_id && <Badge tone="success">{invoice.accounting_id}</Badge>}
        </div>

        <div className="flex items-center gap-2">
          <div className="hidden lg:flex items-center gap-2 mr-2 text-[11px] text-slate-400">
            <Kbd>J</Kbd><Kbd>K</Kbd> navigate
            <Kbd>⌘S</Kbd> save
            <Kbd>⌘↵</Kbd> register
          </div>
          <Button size="sm" variant="secondary" disabled={!prevId} onClick={() => prevId && navigate(`/invoices/${prevId}`)}>
            <ChevronLeft className="h-3.5 w-3.5" /> Prev
          </Button>
          <Button size="sm" variant="secondary" disabled={!nextId} onClick={() => nextId && navigate(`/invoices/${nextId}`)}>
            Next <ChevronRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div style={{ width: `${split}%` }} className="hidden md:block h-full shrink-0 border-r border-[#e7e5e4]">
          {invoice.doc_kind === "spreadsheet" ? (
            <SpreadsheetViewer invoiceId={invoice.id} filename={invoice.filename} sheets={invoice.sheets} />
          ) : (
            <DocumentViewer invoiceId={invoice.id} filename={invoice.filename} pageCount={invoice.page_count} />
          )}
        </div>

        <div
          onMouseDown={() => {
            draggingSplit.current = true;
          }}
          className="hidden md:block w-1 shrink-0 cursor-col-resize bg-transparent hover:bg-teal-500/40 transition-colors"
          title="Drag to resize"
        />

        <div className="flex min-w-0 flex-1 flex-col bg-[#faf9f6]">
          <div className="flex h-11 shrink-0 items-center justify-between border-b border-[#e7e5e4] bg-white px-4">
            <div className="flex items-center gap-1">
              {(["data", "checks", "history"] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={cn(
                    "rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                    tab === t ? "bg-teal-50 text-teal-800" : "text-stone-600 hover:bg-stone-100 hover:text-stone-900",
                  )}
                >
                  {t === "data" && "Extracted Data"}
                  {t === "checks" && `Checks (${invoice.checks_passed}/${invoice.checks_total})`}
                  {t === "history" && `History (${activity.length})`}
                </button>
              ))}
            </div>
            {invoice.extractor && <span className="mono-num text-[11px] text-slate-400">{invoice.extractor}</span>}
          </div>

          <div className="flex-1 overflow-y-auto p-4 lg:p-5 space-y-4">
            {invoice.status === "held" && (
              <div className="flex items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
                <div>
                  <div className="font-semibold">Invoice on hold</div>
                  <div>{invoice.hold_reason}</div>
                </div>
                <Button size="sm" variant="secondary" onClick={() => releaseMut.mutate()} disabled={releaseMut.isPending}>
                  Release hold
                </Button>
              </div>
            )}

            {invoice.duplicate_of && (
              <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
                <div>
                  <div className="font-semibold">Duplicate invoice blocked</div>
                  <div>{invoice.reason}</div>
                </div>
                <Link to={`/invoices/${invoice.duplicate_of}`} className="font-semibold text-rose-700 underline">
                  View original
                </Link>
              </div>
            )}

            {invoice.api_error && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
                <div className="font-semibold">Accounting API rejected this invoice</div>
                <div className="mt-0.5 mono-num">{String(invoice.api_error.code ?? "")}: {String(invoice.api_error.message ?? "")}</div>
              </div>
            )}

            {tab === "data" && draft && (
              <>
                {invoice.annotations.length > 0 && (
                  <Card className="border-amber-200 bg-amber-50/40 p-4 space-y-3">
                    <div className="flex items-center gap-2 text-xs font-semibold text-amber-900">
                      <Sparkles className="h-3.5 w-3.5 text-amber-600" />
                      Handwritten notes & stamps detected
                    </div>
                    {invoice.annotations.map((ann, i) => (
                      <div key={i} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200/80 bg-white px-3 py-2.5 text-xs">
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-slate-900">“{ann.text}”</span>
                            <Badge tone={ann.affects_field ? "warning" : "info"}>{ann.kind}</Badge>
                            {ann.resolution && <Badge tone="success">{ann.resolution}</Badge>}
                          </div>
                          {ann.interpretation && <p className="mt-0.5 text-slate-600">{ann.interpretation}</p>}
                        </div>
                        {ann.affects_field && !ann.resolution && !isClosed && (
                          <div className="flex items-center gap-1.5">
                            {ann.suggested_value && (
                              <Button size="sm" variant="primary" onClick={() => annMut.mutate({ index: i, action: "apply" })} disabled={annMut.isPending}>
                                Apply {ann.suggested_value}
                              </Button>
                            )}
                            <Button size="sm" variant="secondary" onClick={() => annMut.mutate({ index: i, action: "dismiss" })} disabled={annMut.isPending}>
                              Keep printed
                            </Button>
                          </div>
                        )}
                      </div>
                    ))}
                  </Card>
                )}

                <Card className="p-4 space-y-4">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="block text-xs font-medium text-slate-600 mb-1">Supplier (Vendor)</label>
                      <Input
                        disabled={isClosed}
                        value={draft.supplier_name ?? ""}
                        placeholder="Supplier name"
                        onChange={(e) => patchDraft({ supplier_name: e.target.value || null })}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-600 mb-1">Customer (Bill To)</label>
                      <Input
                        disabled={isClosed}
                        value={draft.customer_name ?? ""}
                        placeholder="Customer name"
                        onChange={(e) => patchDraft({ customer_name: e.target.value || null })}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                      <label className="flex items-center gap-1.5 text-xs font-medium text-slate-600 mb-1">
                        Invoice No.
                        {lowConf.has("invoice_number") && <span className="h-2 w-2 rounded-full bg-amber-500" title="Low AI confidence" />}
                      </label>
                      <Input
                        disabled={isClosed}
                        className="mono-num"
                        value={draft.invoice_number ?? ""}
                        onChange={(e) => patchDraft({ invoice_number: e.target.value })}
                      />
                      <div className="mt-1 text-[11px] text-slate-400">Printed: {invoice.raw?.invoice_number ?? "—"}</div>
                    </div>

                    <div>
                      <label className="flex items-center gap-1.5 text-xs font-medium text-slate-600 mb-1">
                        Issue Date
                        {lowConf.has("issue_date") && <span className="h-2 w-2 rounded-full bg-amber-500" title="Low AI confidence" />}
                      </label>
                      <Input
                        disabled={isClosed}
                        type="date"
                        className="mono-num"
                        value={draft.issue_date ?? ""}
                        onChange={(e) => patchDraft({ issue_date: e.target.value })}
                      />
                      <div className="mt-1 text-[11px] text-slate-400">Printed: {invoice.printed?.issue_date ?? "—"}</div>
                    </div>

                    <div>
                      <label className="flex items-center gap-1.5 text-xs font-medium text-slate-600 mb-1">
                        Due Date
                        {lowConf.has("due_date") && <span className="h-2 w-2 rounded-full bg-amber-500" title="Low AI confidence" />}
                      </label>
                      <Input
                        disabled={isClosed}
                        type="date"
                        className="mono-num"
                        value={draft.due_date ?? ""}
                        onChange={(e) => patchDraft({ due_date: e.target.value })}
                      />
                      <div className="mt-1 text-[11px] text-slate-400">Printed: {invoice.printed?.due_date ?? "—"}</div>
                    </div>
                  </div>
                </Card>

                <Card className="overflow-hidden">
                  <div className="flex items-center justify-between border-b border-[#eef0f4] px-4 py-3">
                    <span className="text-xs font-semibold text-slate-800">Line Items ({draft.lines.length})</span>
                    {!isClosed && (
                      <Button size="sm" variant="ghost" onClick={addLine}>
                        <Plus className="h-3.5 w-3.5" /> Add line
                      </Button>
                    )}
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse text-xs">
                      <thead>
                        <tr className="border-b border-[#eef0f4] bg-slate-50/70 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                          <th className="py-2 pl-3 pr-1 text-left">Description</th>
                          <th className="px-1.5 py-2 text-right w-16">Qty</th>
                          <th className="px-1.5 py-2 text-left w-16">Unit</th>
                          <th className="px-1.5 py-2 text-right w-24">Unit Price</th>
                          <th className="px-1.5 py-2 text-left w-20">Tax</th>
                          <th className="px-1.5 py-2 text-right w-28">Amount</th>
                          <th className="py-2 pl-1 pr-2 w-10" />
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#eef0f4]">
                        {draft.lines.map((line, i) => {
                          const ok = lineMathOk(line);
                          return (
                            <tr key={i} className="hover:bg-slate-50/60">
                              <td className="py-1.5 pl-3 pr-1">
                                <input
                                  disabled={isClosed}
                                  value={line.description}
                                  onChange={(e) => patchLine(i, { description: e.target.value })}
                                  className="w-full rounded border border-transparent bg-transparent px-1.5 py-1 text-stone-900 focus:border-teal-500 focus:bg-white focus:outline-none"
                                />
                              </td>
                              <td className="px-1 py-1.5">
                                <input
                                  disabled={isClosed}
                                  value={line.quantity ?? ""}
                                  placeholder="—"
                                  onChange={(e) => patchLine(i, { quantity: parseInteger(e.target.value) })}
                                  className="mono-num w-full rounded border border-transparent bg-transparent px-1.5 py-1 text-right text-stone-700 focus:border-teal-500 focus:bg-white focus:outline-none"
                                />
                              </td>
                              <td className="px-1 py-1.5">
                                <input
                                  disabled={isClosed}
                                  value={line.unit}
                                  onChange={(e) => patchLine(i, { unit: e.target.value })}
                                  className="w-full rounded border border-transparent bg-transparent px-1.5 py-1 text-stone-700 focus:border-teal-500 focus:bg-white focus:outline-none"
                                />
                              </td>
                              <td className="px-1 py-1.5">
                                <input
                                  disabled={isClosed}
                                  value={line.unit_price ?? ""}
                                  placeholder="—"
                                  onChange={(e) => patchLine(i, { unit_price: parseInteger(e.target.value) })}
                                  className="mono-num w-full rounded border border-transparent bg-transparent px-1.5 py-1 text-right text-stone-700 focus:border-teal-500 focus:bg-white focus:outline-none"
                                />
                              </td>
                              <td className="px-1 py-1.5">
                                <select
                                  disabled={isClosed}
                                  value={line.tax_code}
                                  onChange={(e) => patchLine(i, { tax_code: e.target.value })}
                                  className="mono-num w-full rounded border border-slate-200 bg-white px-1 py-1 text-xs"
                                >
                                  {(taxCodes ?? [{ tax_code: "T10", rate: 0.1, label: "10%" }, { tax_code: "T08", rate: 0.08, label: "8%" }]).map((tc) => (
                                    <option key={tc.tax_code} value={tc.tax_code}>{tc.tax_code}</option>
                                  ))}
                                </select>
                              </td>
                              <td className="px-1 py-1.5">
                                <input
                                  disabled={isClosed}
                                  value={line.amount}
                                  onChange={(e) => {
                                    const n = parseInteger(e.target.value);
                                    if (n !== null) patchLine(i, { amount: n });
                                  }}
                                  className={cn(
                                    "mono-num w-full rounded border border-transparent bg-transparent px-1.5 py-1 text-right font-medium focus:border-teal-500 focus:bg-white focus:outline-none",
                                    line.amount < 0 ? "text-rose-600" : "text-slate-900",
                                  )}
                                />
                              </td>
                              <td className="py-1.5 pl-1 pr-2 text-right">
                                <div className="flex items-center justify-end gap-1">
                                  {ok === true && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />}
                                  {ok === false && <span title="Qty × Unit price ≠ Amount"><AlertCircle className="h-3.5 w-3.5 text-rose-500" /></span>}
                                  {!isClosed && draft.lines.length > 1 && (
                                    <button onClick={() => removeLine(i)} className="text-slate-300 hover:text-rose-600 cursor-pointer">
                                      <Trash2 className="h-3.5 w-3.5" />
                                    </button>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </Card>

                <Card className="p-4">
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs font-semibold text-slate-800">Printed vs Recomputed Totals</span>
                    {!isClosed && deltaTotal !== 0 && (
                      <Button size="sm" variant="ghost" onClick={syncTotalsFromLines}>
                        Sync to computed
                      </Button>
                    )}
                  </div>
                  <div className="grid grid-cols-3 gap-2 border-b border-[#eef0f4] pb-2 text-[11px] font-medium text-slate-400">
                    <span>Field</span>
                    <span className="text-right">Invoice Draft</span>
                    <span className="text-right">Computed from Lines</span>
                  </div>
                  <div className="divide-y divide-[#eef0f4] text-xs">
                    <div className="grid grid-cols-3 items-center py-2">
                      <span className="text-slate-600">Subtotal</span>
                      <span className="mono-num text-right text-slate-900">{formatYen(draft.subtotal)}</span>
                      <span className="mono-num text-right text-slate-700">{formatYen(computed.subtotal)}</span>
                    </div>
                    {computed.brackets.map((b) => (
                      <div key={b.code} className="grid grid-cols-3 items-center py-1.5 text-[11px] text-slate-500">
                        <span>Tax {b.code} (base {formatYen(b.base)})</span>
                        <span className="mono-num text-right">{formatYen(invoice.printed?.tax_by_code?.[b.code])}</span>
                        <span className="mono-num text-right">{formatYen(b.tax)}</span>
                      </div>
                    ))}
                    <div className="grid grid-cols-3 items-center py-2">
                      <span className="text-slate-600">Tax Total</span>
                      <span className="mono-num text-right text-slate-900">{formatYen(draft.tax_amount)}</span>
                      <span className="mono-num text-right text-slate-700">{formatYen(computed.tax)}</span>
                    </div>
                    <div className="grid grid-cols-3 items-center pt-2.5 text-sm font-semibold">
                      <span className="text-slate-900">Grand Total</span>
                      <span className={cn("mono-num text-right", deltaTotal !== 0 ? "text-rose-600" : "text-slate-900")}>
                        {formatYen(draft.total_amount)}
                      </span>
                      <span className="mono-num text-right text-slate-900">{formatYen(computed.total)}</span>
                    </div>
                  </div>
                  {deltaTotal !== 0 && (
                    <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                      Difference of <strong className="mono-num">{formatSigned(deltaTotal)} JPY</strong> between invoice total and line-item calculation.
                      If the supplier's document itself has a math error, place it on <strong>Hold</strong> rather than altering their total.
                    </div>
                  )}
                </Card>
              </>
            )}

            {tab === "checks" && (
              <div className="space-y-2.5">
                {invoice.checks.map((c) => {
                  const style = CHECK_ICON[c.level];
                  const Icon = style.icon;
                  return (
                    <div key={c.id} className={cn("flex items-start gap-3 rounded-xl border p-3.5 text-xs", style.bg)}>
                      <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", style.cls)} />
                      <div className="min-w-0 flex-1">
                        <div className="font-semibold text-slate-900">{c.label}</div>
                        <p className="mt-0.5 text-slate-700">{c.message}</p>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {tab === "history" && (
              <Card className="divide-y divide-[#eef0f4]">
                {activity.length === 0 ? (
                  <div className="p-6 text-center text-xs text-slate-500">No activity recorded yet.</div>
                ) : (
                  activity.map((a) => (
                    <div key={a.id} className="flex items-start gap-3 px-4 py-3 text-xs">
                      <Clock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <div className="min-w-0 flex-1">
                        <div className="font-medium text-slate-900">
                          {humanize(a.action)} <span className="font-normal text-slate-500">by {a.actor}</span>
                        </div>
                        {a.detail && (
                          <pre className="mono-num mt-1 overflow-x-auto rounded bg-slate-50 p-2 text-[11px] text-slate-600">
                            {JSON.stringify(a.detail, null, 2)}
                          </pre>
                        )}
                      </div>
                      <span className="mono-num shrink-0 text-[11px] text-slate-400">{formatDateTime(a.at)}</span>
                    </div>
                  ))
                )}
              </Card>
            )}
          </div>

          <div className="flex h-[68px] shrink-0 items-center justify-between gap-2 border-t border-[#e7e5e4] bg-white px-4">
            <div className="flex items-center gap-2">
              {!isClosed && (
                <>
                  <Button size="sm" variant="secondary" onClick={() => setHoldOpen(true)}>
                    <PauseCircle className="h-3.5 w-3.5" /> Hold
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setRejectOpen(true)}>
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => reextractMut.mutate()} disabled={reextractMut.isPending}>
                    <RefreshCw className={cn("h-3.5 w-3.5", reextractMut.isPending && "animate-spin")} /> Re-extract
                  </Button>
                </>
              )}
            </div>

            <div className="flex items-center gap-2">
              {!isClosed && (
                <Button size="sm" variant="secondary" disabled={!dirty || saveMut.isPending} onClick={() => draft && saveMut.mutate(draft)}>
                  <Save className="h-3.5 w-3.5" /> {saveMut.isPending ? "Saving…" : "Save"}
                </Button>
              )}
              <Button
                variant="primary"
                disabled={!canRegister || registerMut.isPending}
                title={
                  isClosed
                    ? "Already finalized"
                    : blockingChecks.length
                      ? `Blocked by: ${blockingChecks.map((c) => c.label).join(", ")}`
                      : "Preview payload and register to accounting API"
                }
                onClick={openPayloadPreview}
              >
                <Send className="h-3.5 w-3.5" />
                {invoice.status === "registered" ? "Approved" : "Approve →"}
              </Button>
            </div>
          </div>
        </div>
      </div>

      <Dialog
        open={holdOpen}
        onClose={() => setHoldOpen(false)}
        title="Place invoice on hold"
        description="Pause processing while waiting for a supplier correction or internal confirmation."
        footer={
          <>
            <Button variant="secondary" onClick={() => setHoldOpen(false)}>Cancel</Button>
            <Button variant="primary" onClick={() => holdMut.mutate(holdReason)} disabled={!holdReason.trim() || holdMut.isPending}>
              Confirm Hold
            </Button>
          </>
        }
      >
        <label className="block text-xs font-medium text-slate-600 mb-1.5">Reason</label>
        <Input value={holdReason} onChange={(e) => setHoldReason(e.target.value)} />
      </Dialog>

      <Dialog
        open={rejectOpen}
        onClose={() => setRejectOpen(false)}
        title="Reject invoice"
        description="Rejected invoices are excluded from duplicate matching and will never be posted."
        footer={
          <>
            <Button variant="secondary" onClick={() => setRejectOpen(false)}>Cancel</Button>
            <Button variant="danger" onClick={() => rejectMut.mutate(rejectReason)} disabled={!rejectReason.trim() || rejectMut.isPending}>
              Reject Invoice
            </Button>
          </>
        }
      >
        <label className="block text-xs font-medium text-slate-600 mb-1.5">Reason</label>
        <Input value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} />
      </Dialog>

      <Dialog
        open={payloadOpen}
        onClose={() => setPayloadOpen(false)}
        title="Confirm Structured Document Approval"
        description="Verified JSON payload to finalize and store in the system"
        maxWidth="max-w-2xl"
        footer={
          <>
            <Button variant="secondary" onClick={() => setPayloadOpen(false)}>Cancel</Button>
            <Button variant="primary" onClick={() => registerMut.mutate()} disabled={registerMut.isPending}>
              <Send className="h-3.5 w-3.5" />
              {registerMut.isPending ? "Approving…" : "Approve Document"}
            </Button>
          </>
        }
      >
        <pre className="mono-num overflow-x-auto rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-800">
          {JSON.stringify(payloadJson, null, 2)}
        </pre>
      </Dialog>
    </div>
  );
}
