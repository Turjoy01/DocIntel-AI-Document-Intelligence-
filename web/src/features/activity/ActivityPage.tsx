import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity, Clock } from "lucide-react";
import { api } from "../../lib/api";
import { formatDateTime, humanize } from "../../lib/format";
import { qk } from "../../lib/queries";
import { Badge, Card, EmptyState, Input, Skeleton } from "../../components/ui/primitives";

export function ActivityPage() {
  const [filter, setFilter] = useState("");
  const { data: entries = [], isLoading } = useQuery({ queryKey: qk.activity(150), queryFn: () => api.activity(150) });

  const q = filter.trim().toLowerCase();
  const visible = q
    ? entries.filter((e) => [e.action, e.actor, e.invoice_id, JSON.stringify(e.detail)].some((v) => v?.toLowerCase().includes(q)))
    : entries;

  return (
    <div className="mx-auto max-w-[1440px] space-y-5 p-6 lg:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">Audit Activity Log</h2>
          <p className="mt-0.5 text-sm text-slate-500">Every extraction, edit, annotation decision, and API registration recorded chronologically</p>
        </div>
        <div className="w-full sm:w-64">
          <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter action, actor, invoice…" />
        </div>
      </div>

      {isLoading ? (
        <Skeleton className="h-72" />
      ) : visible.length === 0 ? (
        <EmptyState icon={<Activity className="h-5 w-5" />} title="No activity recorded" description="Actions will appear here as soon as invoices are uploaded or reviewed." />
      ) : (
        <Card className="divide-y divide-[#eef0f4]">
          {visible.map((entry) => (
            <div key={entry.id} className="flex flex-wrap items-start justify-between gap-3 px-5 py-3.5 text-sm">
              <div className="flex items-start gap-3 min-w-0 flex-1">
                <Clock className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-slate-900">{humanize(entry.action)}</span>
                    <Badge tone={entry.actor === "ai" ? "info" : entry.actor === "system" ? "warning" : "neutral"}>{entry.actor}</Badge>
                    {entry.invoice_id && (
                      <Link to={`/invoices/${entry.invoice_id}`} className="mono-num text-xs text-teal-700 hover:underline">
                        {entry.invoice_id}
                      </Link>
                    )}
                  </div>
                  {entry.detail && (
                    <div className="mono-num mt-1 truncate text-xs text-slate-500">{JSON.stringify(entry.detail)}</div>
                  )}
                </div>
              </div>
              <span className="mono-num shrink-0 text-xs text-slate-400">{formatDateTime(entry.at)}</span>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
