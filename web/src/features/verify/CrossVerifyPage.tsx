import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, GitCompareArrows, XCircle } from "lucide-react";
import { toast } from "sonner";
import { api } from "../../lib/api";
import { formatSigned, formatYen, humanize } from "../../lib/format";
import { useInvoices } from "../../lib/queries";
import type { CrossVerifyReport } from "../../lib/types";
import { Badge, Button, Card, EmptyState, Select } from "../../components/ui/primitives";

export function CrossVerifyPage() {
  const { data: invoices = [] } = useInvoices();
  const [sourceId, setSourceId] = useState("");
  const [targetId, setTargetId] = useState("");
  const [report, setReport] = useState<CrossVerifyReport | null>(null);

  const run = useMutation({
    mutationFn: () => api.crossVerify(sourceId, targetId),
    onSuccess: (res) => {
      setReport(res);
      toast.success("Cross-verification complete");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  return (
    <div className="mx-auto max-w-[1440px] space-y-6 p-6 lg:p-8">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-900">Cross-Document Verification</h2>
        <p className="mt-0.5 text-sm text-slate-500">
          Reconcile PDF ↔ PDF invoices or PDF ↔ Excel/CSV financial ledgers to catch amount, tax, and line-item discrepancies
        </p>
      </div>

      <Card className="p-5">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_1fr_auto] items-end">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1.5">Source Document (PDF / Image / Excel)</label>
            <Select value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
              <option value="">— Select source document —</option>
              {invoices.map((i) => (
                <option key={i.id} value={i.id}>
                  [{i.doc_kind.toUpperCase()}] {i.filename} {i.invoice_number ? `· ${i.invoice_number}` : ""}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1.5">Target Document (PDF / Excel / CSV)</label>
            <Select value={targetId} onChange={(e) => setTargetId(e.target.value)}>
              <option value="">— Select target document —</option>
              {invoices.map((i) => (
                <option key={i.id} value={i.id}>
                  [{i.doc_kind.toUpperCase()}] {i.filename} {i.invoice_number ? `· ${i.invoice_number}` : ""}
                </option>
              ))}
            </Select>
          </div>

          <Button
            variant="primary"
            disabled={!sourceId || !targetId || sourceId === targetId || run.isPending}
            onClick={() => run.mutate()}
          >
            <GitCompareArrows className="h-4 w-4" />
            {run.isPending ? "Comparing…" : "Run Cross-Check"}
          </Button>
        </div>
      </Card>

      {!report ? (
        <EmptyState
          icon={<GitCompareArrows className="h-5 w-5" />}
          title="Select two documents to reconcile"
          description="Pick any two PDFs (PDF–PDF) or a PDF and an Excel/CSV ledger (PDF–Excel) to verify headers, totals, and line items."
        />
      ) : (
        <div className="space-y-5">
          <Card className={`p-5 border ${report.overall_status === "matched" ? "border-emerald-200 bg-emerald-50/40" : "border-amber-200 bg-amber-50/40"}`}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                {report.overall_status === "matched" ? (
                  <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                ) : (
                  <AlertTriangle className="h-5 w-5 text-amber-600" />
                )}
                <div>
                  <div className="text-sm font-semibold text-slate-900">{report.summary}</div>
                  <div className="text-xs text-slate-500">
                    {report.source_filename} ↔ {report.target_filename}
                  </div>
                </div>
              </div>
              <Badge tone={report.overall_status === "matched" ? "success" : "warning"}>
                {humanize(report.mode)}
              </Badge>
            </div>
          </Card>

          {report.field_diffs.length > 0 && (
            <Card className="overflow-hidden">
              <div className="border-b border-[#eef0f4] px-5 py-3.5 text-sm font-semibold text-slate-900">Header Field Comparison</div>
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[#eef0f4] bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-2.5 pl-5 pr-3">Field</th>
                    <th className="px-3 py-2.5">{report.source_filename}</th>
                    <th className="px-3 py-2.5">{report.target_filename}</th>
                    <th className="py-2.5 pl-3 pr-5 text-right">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#eef0f4] text-xs">
                  {report.field_diffs.map((d) => (
                    <tr key={d.field}>
                      <td className="py-2.5 pl-5 pr-3 font-medium text-slate-700">{humanize(d.field)}</td>
                      <td className="mono-num px-3 py-2.5 text-slate-800">{typeof d.source_value === "number" ? formatYen(d.source_value) : d.source_value ?? "—"}</td>
                      <td className="mono-num px-3 py-2.5 text-slate-800">{typeof d.target_value === "number" ? formatYen(d.target_value) : d.target_value ?? "—"}</td>
                      <td className="py-2.5 pl-3 pr-5 text-right">
                        {d.status === "match" ? (
                          <Badge tone="success">Match</Badge>
                        ) : d.status === "mismatch" ? (
                          <Badge tone="danger">{d.delta != null ? `Δ ${formatSigned(d.delta)}` : "Mismatch"}</Badge>
                        ) : (
                          <Badge tone="warning">Missing</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}

          {report.row_results.length > 0 && (
            <Card className="overflow-hidden">
              <div className="border-b border-[#eef0f4] px-5 py-3.5 text-sm font-semibold text-slate-900">Line-Item / Ledger Row Reconciliation</div>
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[#eef0f4] bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-2.5 pl-5 pr-3">Item / Invoice Key</th>
                    <th className="px-3 py-2.5 text-right">Source</th>
                    <th className="px-3 py-2.5 text-right">Target</th>
                    <th className="px-3 py-2.5">Detail</th>
                    <th className="py-2.5 pl-3 pr-5 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#eef0f4] text-xs">
                  {report.row_results.map((r, i) => (
                    <tr key={i}>
                      <td className="py-2.5 pl-5 pr-3 font-medium text-slate-800">{r.key}</td>
                      <td className="mono-num px-3 py-2.5 text-right">{formatYen(r.source_amount)}</td>
                      <td className="mono-num px-3 py-2.5 text-right">{formatYen(r.target_amount)}</td>
                      <td className="px-3 py-2.5 text-slate-600">{r.detail}</td>
                      <td className="py-2.5 pl-3 pr-5 text-right">
                        {r.status === "matched" ? (
                          <Badge tone="success"><CheckCircle2 className="h-3 w-3" /> Matched</Badge>
                        ) : (
                          <Badge tone="danger"><XCircle className="h-3 w-3" /> {humanize(r.status)}</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
