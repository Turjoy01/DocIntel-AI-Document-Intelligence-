import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Command } from "cmdk";
import {
  Activity,
  CheckCircle2,
  FileSearch2,
  GitCompareArrows,
  Inbox,
  LayoutDashboard,
  Search,
  Settings,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "../lib/api";
import { cn } from "../lib/cn";
import { formatYen } from "../lib/format";
import { qk, useHealth, useInvoices, useLiveEvents } from "../lib/queries";
import { ATTENTION, STATUS_META } from "../lib/status";
import { Button, Kbd } from "../components/ui/primitives";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/invoices", label: "Documents", icon: Inbox },
  { to: "/search", label: "Search", icon: Search },
  { to: "/cross-verify", label: "Cross-Verify", icon: GitCompareArrows },
  { to: "/activity", label: "Audit Log", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout() {
  useLiveEvents();
  const [cmdOpen, setCmdOpen] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const location = useLocation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: health } = useHealth();
  const { data: invoices = [] } = useInvoices();

  const attentionCount = invoices.filter((i) => ATTENTION.has(i.status)).length;

  const upload = useMutation({
    mutationFn: (files: File[]) => api.upload(files),
    onSuccess: (created) => {
      toast.success(`Uploaded ${created.length} document${created.length === 1 ? "" : "s"} — processing now`);
      qc.invalidateQueries({ queryKey: qk.invoices });
      qc.invalidateQueries({ queryKey: qk.stats });
      if (location.pathname !== "/invoices") navigate("/invoices");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="flex h-screen w-full flex-col overflow-hidden bg-[#faf9f6]">
      <input
        ref={fileRef}
        type="file"
        multiple
        accept=".pdf,.jpg,.jpeg,.png,.webp,.tif,.tiff,.xlsx,.xls,.csv"
        className="hidden"
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          if (files.length) upload.mutate(files);
          e.target.value = "";
        }}
      />

      <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between gap-4 border-b border-[#e7e5e4] bg-white/90 px-5 backdrop-blur-md lg:px-8">
        <Link to="/" className="flex items-center gap-2.5 shrink-0">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-700 text-white shadow-xs">
            <FileSearch2 className="h-4.5 w-4.5" />
          </div>
          <div className="leading-tight">
            <div className="text-sm font-bold tracking-tight text-stone-900">DocIntel AI</div>
            <div className="text-[11px] text-stone-500">Document Intelligence</div>
          </div>
        </Link>

        <nav className="hidden md:flex items-center gap-1 rounded-full border border-[#e7e5e4] bg-stone-100/80 p-1">
          {NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-all whitespace-nowrap",
                    isActive
                      ? "bg-white text-teal-800 shadow-xs"
                      : "text-stone-600 hover:text-stone-900",
                  )
                }
              >
                <Icon className="h-3.5 w-3.5 shrink-0" />
                <span>{item.label}</span>
                {item.to === "/invoices" && attentionCount > 0 && (
                  <span className="rounded-full bg-amber-100 px-1.5 py-0.2 text-[10px] font-semibold text-amber-800">
                    {attentionCount}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5 shrink-0">
          <Link
            to="/settings"
            className="hidden xl:flex items-center gap-2 rounded-full border border-[#e7e5e4] bg-stone-50 px-3 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100 transition-colors"
            title="AI Engine Status"
          >
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                health?.live_ai ? "bg-emerald-500 shadow-[0_0_0_3px_rgba(16,185,129,0.18)]" : "bg-amber-500",
              )}
            />
            <span>{health?.live_ai ? `${health.extractor} · ${health.model}` : "Local OCR Mode"}</span>
          </Link>

          <button
            onClick={() => setCmdOpen(true)}
            className="flex h-9 items-center gap-2 rounded-xl border border-stone-200 bg-stone-50/70 px-3 text-xs text-stone-500 hover:bg-stone-100 hover:text-stone-800 transition-colors cursor-pointer"
          >
            <Search className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Quick jump</span>
            <Kbd>⌘K</Kbd>
          </button>

          <Button variant="primary" onClick={() => fileRef.current?.click()} disabled={upload.isPending}>
            <Upload className="h-4 w-4" />
            Upload
          </Button>
        </div>
      </header>

      <nav className="flex md:hidden items-center gap-1 overflow-x-auto border-b border-[#e7e5e4] bg-white px-4 py-2">
        {NAV.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium whitespace-nowrap",
                  isActive ? "bg-teal-50 text-teal-800" : "text-stone-600",
                )
              }
            >
              <Icon className="h-3.5 w-3.5" />
              {item.label}
            </NavLink>
          );
        })}
      </nav>

      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>

      {cmdOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-stone-950/35 pt-24 p-4 backdrop-blur-[2px]"
          onMouseDown={() => setCmdOpen(false)}
        >
          <div
            className="w-full max-w-xl overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-2xl"
            onMouseDown={(e) => e.stopPropagation()}
          >
            <Command className="w-full">
              <div className="flex items-center border-b border-stone-100 px-4">
                <Search className="mr-2.5 h-4 w-4 text-stone-400" />
                <Command.Input
                  autoFocus
                  placeholder="Jump to a document, supplier, or workspace tool…"
                  className="h-12 w-full bg-transparent text-sm text-stone-900 placeholder:text-stone-400 focus:outline-none"
                />
              </div>
              <Command.List className="max-h-80 overflow-y-auto p-2">
                <Command.Empty className="py-8 text-center text-sm text-stone-500">No matches found.</Command.Empty>
                <Command.Group heading="Workspace" className="px-2 py-1 text-[11px] font-medium text-stone-400">
                  {NAV.map((item) => (
                    <Command.Item
                      key={item.to}
                      value={item.label}
                      onSelect={() => {
                        navigate(item.to);
                        setCmdOpen(false);
                      }}
                      className="flex cursor-pointer items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm text-stone-700 aria-selected:bg-teal-50 aria-selected:text-teal-800"
                    >
                      <item.icon className="h-4 w-4" />
                      {item.label}
                    </Command.Item>
                  ))}
                </Command.Group>
                {invoices.length > 0 && (
                  <Command.Group heading="Documents" className="mt-1 px-2 py-1 text-[11px] font-medium text-stone-400">
                    {invoices.map((inv) => (
                      <Command.Item
                        key={inv.id}
                        value={`${inv.filename} ${inv.supplier_name ?? ""} ${inv.invoice_number ?? ""}`}
                        onSelect={() => {
                          navigate(`/invoices/${inv.id}`);
                          setCmdOpen(false);
                        }}
                        className="flex cursor-pointer items-center justify-between gap-3 rounded-xl px-2.5 py-2 text-sm text-stone-700 aria-selected:bg-teal-50 aria-selected:text-teal-800"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium text-stone-900">
                            {inv.supplier_name ?? inv.filename}
                          </div>
                          <div className="truncate text-xs text-stone-500">
                            {inv.invoice_number ?? inv.filename} · {STATUS_META[inv.status].label}
                          </div>
                        </div>
                        <span className="mono-num shrink-0 text-xs font-medium text-stone-700">
                          {formatYen(inv.total_amount)}
                        </span>
                      </Command.Item>
                    ))}
                  </Command.Group>
                )}
              </Command.List>
              <div className="flex items-center justify-between border-t border-stone-100 bg-stone-50 px-4 py-2 text-[11px] text-stone-500">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                  Use arrow keys and Enter to navigate
                </span>
                <Kbd>ESC</Kbd>
              </div>
            </Command>
          </div>
        </div>
      )}
    </div>
  );
}
