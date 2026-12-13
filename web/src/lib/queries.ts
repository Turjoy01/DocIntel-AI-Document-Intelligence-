import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { InvoiceSummary, LiveEvent } from "./types";

export const qk = {
  health: ["health"] as const,
  stats: ["stats"] as const,
  invoices: ["invoices"] as const,
  invoice: (id: string) => ["invoice", id] as const,
  invoiceActivity: (id: string) => ["invoice-activity", id] as const,
  activity: (limit: number) => ["activity", limit] as const,
  partners: ["partners"] as const,
  ledger: ["ledger"] as const,
  taxCodes: ["tax-codes"] as const,
};

export function useHealth() {
  return useQuery({ queryKey: qk.health, queryFn: api.health, refetchInterval: 15_000 });
}

export function useStats() {
  return useQuery({ queryKey: qk.stats, queryFn: api.stats });
}

export function useInvoices() {
  return useQuery({ queryKey: qk.invoices, queryFn: api.invoices });
}

export function useInvoice(id: string | undefined) {
  return useQuery({ queryKey: qk.invoice(id ?? ""), queryFn: () => api.invoice(id!), enabled: Boolean(id) });
}

export function usePartners() {
  return useQuery({ queryKey: qk.partners, queryFn: api.partners });
}

export function useLedger() {
  return useQuery({ queryKey: qk.ledger, queryFn: api.ledger });
}

export function useTaxCodes() {
  return useQuery({ queryKey: qk.taxCodes, queryFn: api.taxCodes, staleTime: 5 * 60_000 });
}

export function useLiveEvents() {
  const qc = useQueryClient();
  useEffect(() => {
    const source = new EventSource("/api/events");
    source.onmessage = (msg) => {
      try {
        const event = JSON.parse(msg.data) as LiveEvent;
        if (event.type === "reset") {
          qc.invalidateQueries();
          return;
        }
        if (event.type === "invoice") {
          qc.setQueryData<InvoiceSummary[]>(qk.invoices, (prev) => {
            if (!prev) return [event.invoice];
            const idx = prev.findIndex((item) => item.id === event.invoice.id);
            if (idx === -1) return [event.invoice, ...prev];
            const next = [...prev];
            next[idx] = event.invoice;
            return next;
          });
          qc.invalidateQueries({ queryKey: qk.invoice(event.invoice.id) });
          qc.invalidateQueries({ queryKey: qk.stats });
          qc.invalidateQueries({ queryKey: qk.partners });
          qc.invalidateQueries({ queryKey: qk.ledger });
          qc.invalidateQueries({ queryKey: ["activity"] });
        }
      } catch {
        // ignore heartbeat/malformed chunks
      }
    };
    return () => source.close();
  }, [qc]);
}
