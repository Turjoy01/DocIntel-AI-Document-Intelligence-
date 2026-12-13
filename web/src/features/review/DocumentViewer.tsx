import { useRef, useState } from "react";
import { ExternalLink, Maximize2, RotateCw, ZoomIn, ZoomOut } from "lucide-react";
import { fileUrl, pageUrl } from "../../lib/api";
import { cn } from "../../lib/cn";
import { Button } from "../../components/ui/primitives";

export function DocumentViewer({ invoiceId, filename, pageCount }: { invoiceId: string; filename: string; pageCount: number }) {
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const dragRef = useRef<{ x: number; y: number; px: number; py: number } | null>(null);

  const reset = () => {
    setZoom(1);
    setRotation(0);
    setPan({ x: 0, y: 0 });
  };

  return (
    <div className="flex h-full flex-col bg-[#eef0f4]">
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-[#e7e5e4] bg-white px-3">
        <div className="flex items-center gap-1">
          <Button size="sm" variant="ghost" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.2).toFixed(2)))} title="Zoom out">
            <ZoomOut className="h-3.5 w-3.5" />
          </Button>
          <span className="mono-num w-12 text-center text-xs font-medium text-slate-600">{Math.round(zoom * 100)}%</span>
          <Button size="sm" variant="ghost" onClick={() => setZoom((z) => Math.min(3, +(z + 0.2).toFixed(2)))} title="Zoom in">
            <ZoomIn className="h-3.5 w-3.5" />
          </Button>
          <Button size="sm" variant="ghost" onClick={reset} title="Fit to view">
            <Maximize2 className="h-3.5 w-3.5" />
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setRotation((r) => (r + 90) % 360)} title="Rotate 90°">
            <RotateCw className="h-3.5 w-3.5" />
          </Button>
        </div>

        <div className="flex items-center gap-2 text-xs text-slate-500">
          {pageCount > 1 && (
            <span className="mono-num">
              Page {page} / {pageCount}
            </span>
          )}
          <a
            href={fileUrl(invoiceId)}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded-md px-2 py-1 font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900"
          >
            Original <ExternalLink className="h-3 w-3" />
          </a>
        </div>
      </div>

      <div
        className={cn("relative flex-1 overflow-hidden select-none", zoom > 1 ? "cursor-grab active:cursor-grabbing" : "cursor-default")}
        onMouseDown={(e) => {
          if (zoom <= 1) return;
          dragRef.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
        }}
        onMouseMove={(e) => {
          if (!dragRef.current) return;
          setPan({ x: dragRef.current.px + (e.clientX - dragRef.current.x), y: dragRef.current.py + (e.clientY - dragRef.current.y) });
        }}
        onMouseUp={() => {
          dragRef.current = null;
        }}
        onMouseLeave={() => {
          dragRef.current = null;
        }}
      >
        <div className="flex h-full w-full items-center justify-center p-6">
          <img
            src={pageUrl(invoiceId, page)}
            alt={`${filename} page ${page}`}
            draggable={false}
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom}) rotate(${rotation}deg)`,
              transition: dragRef.current ? "none" : "transform 150ms ease-out",
            }}
            className="max-h-full max-w-full rounded-lg border border-slate-300/70 bg-white shadow-md object-contain"
          />
        </div>
      </div>

      {pageCount > 1 && (
        <div className="flex shrink-0 items-center justify-center gap-2 border-t border-[#e7e5e4] bg-white px-4 py-2">
          {Array.from({ length: pageCount }, (_, i) => i + 1).map((n) => (
            <button
              key={n}
              onClick={() => {
                setPage(n);
                reset();
              }}
              className={cn(
                "flex items-center gap-1.5 rounded-lg border px-2 py-1 text-xs font-medium transition-colors cursor-pointer",
                n === page ? "border-teal-600 bg-teal-50 text-teal-800" : "border-stone-200 bg-white text-stone-600 hover:bg-stone-50",
              )}
            >
              <img src={pageUrl(invoiceId, n)} alt={`Page ${n}`} className="h-7 w-5 rounded border border-slate-200 object-cover" />
              <span>Page {n}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
