import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Cpu, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { api } from "../../lib/api";
import { useHealth, useStats } from "../../lib/queries";
import { Badge, Button, Card, Dialog } from "../../components/ui/primitives";

export function SettingsPage() {
  const [confirmReset, setConfirmReset] = useState(false);
  const qc = useQueryClient();
  const { data: health, refetch } = useHealth();
  const { data: stats } = useStats();

  const resetMut = useMutation({
    mutationFn: api.reset,
    onSuccess: () => {
      setConfirmReset(false);
      toast.success("Workspace cleared");
      qc.invalidateQueries();
    },
    onError: (err: Error) => toast.error(err.message),
  });

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6 lg:p-8">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-900">System & Environment</h2>
        <p className="mt-0.5 text-sm text-slate-500">Runtime status of the AI extraction chain, local failover, and workspace storage</p>
      </div>

      <Card className="p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Cpu className="h-4 w-4 text-slate-500" />
            <h3 className="text-sm font-semibold text-slate-900">AI Extraction Engine</h3>
          </div>
          <div className="flex items-center gap-2">
            <Badge tone={health?.live_ai ? "success" : "warning"}>
              {health?.live_ai ? `${health.extractor} · ${health.model}` : "Local OCR Fallback"}
            </Badge>
            <Button size="sm" variant="secondary" onClick={() => refetch()}>Refresh</Button>
          </div>
        </div>
        <p className="text-xs text-slate-600">
          Tiered failover order: OpenAI → Gemini → Local vLLM/Ollama → Offline PDF/OCR/Cache. Responses are cached by SHA-256 to eliminate duplicate token spend.
        </p>
        <div className="grid grid-cols-3 gap-3 text-sm">
          <div className="rounded-lg bg-slate-50 p-3">
            <div className="text-xs text-slate-500">Live Calls</div>
            <div className="mono-num mt-1 font-semibold text-slate-900">{stats?.usage.calls ?? 0}</div>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <div className="text-xs text-slate-500">Tokens (in / out)</div>
            <div className="mono-num mt-1 font-semibold text-slate-900">
              {(stats?.usage.input_tokens ?? 0).toLocaleString()} / {(stats?.usage.output_tokens ?? 0).toLocaleString()}
            </div>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <div className="text-xs text-slate-500">Est. Cost</div>
            <div className="mono-num mt-1 font-semibold text-slate-900">${(stats?.usage.est_cost_usd ?? 0).toFixed(4)}</div>
          </div>
        </div>
      </Card>

      <Card className="border-rose-200 p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold text-rose-900">Reset workspace</h3>
          <p className="mt-0.5 text-xs text-slate-600">Clears all uploaded documents, extracted drafts, search vectors, and activity logs.</p>
        </div>
        <Button variant="danger" onClick={() => setConfirmReset(true)}>
          <RotateCcw className="h-4 w-4" /> Reset workspace
        </Button>
      </Card>

      <Dialog
        open={confirmReset}
        onClose={() => setConfirmReset(false)}
        title="Reset workspace?"
        description="This removes all ingested documents and activity logs so you can start fresh."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmReset(false)}>Cancel</Button>
            <Button variant="danger" onClick={() => resetMut.mutate()} disabled={resetMut.isPending}>
              {resetMut.isPending ? "Resetting…" : "Confirm Reset"}
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">All uploaded files, extracted records, and audit entries will be deleted.</p>
      </Dialog>
    </div>
  );
}
