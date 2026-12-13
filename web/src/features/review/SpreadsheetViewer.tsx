import { useState } from "react";
import { ExternalLink, FileSpreadsheet } from "lucide-react";
import { fileUrl } from "../../lib/api";
import { cn } from "../../lib/cn";
import type { SheetData } from "../../lib/types";

export function SpreadsheetViewer({ invoiceId, filename, sheets }: { invoiceId: string; filename: string; sheets: SheetData[] }) {
  const [sheetIdx, setSheetIdx] = useState(0);
  const active = sheets[sheetIdx];

  return (
    <div className="flex h-full flex-col bg-[#f7f8fa]">
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-[#e7e5e4] bg-white px-4">
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
          <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
          <span>{filename}</span>
          <span className="text-slate-400">· {sheets.length} {sheets.length === 1 ? "sheet" : "sheets"}</span>
        </div>
        <a
          href={fileUrl(invoiceId)}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900"
        >
          Download <ExternalLink className="h-3 w-3" />
        </a>
      </div>

      {sheets.length > 1 && (
        <div className="flex shrink-0 items-center gap-1 border-b border-[#e7e5e4] bg-white px-3 py-1.5 overflow-x-auto">
          {sheets.map((s, i) => (
            <button
              key={s.name}
              onClick={() => setSheetIdx(i)}
              className={cn(
                "rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer transition-colors",
                i === sheetIdx ? "bg-teal-50 text-teal-800" : "text-stone-600 hover:bg-stone-100",
              )}
            >
              {s.name} ({s.row_count})
            </button>
          ))}
        </div>
      )}

      <div className="flex-1 overflow-auto p-4">
        {!active ? (
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            No readable rows in this spreadsheet.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-600">
                  <th className="w-10 border-r border-slate-100 py-2 px-2.5 text-center text-slate-400">#</th>
                  {active.columns.map((col) => (
                    <th key={col} className="border-r border-slate-100 py-2 px-3 whitespace-nowrap">{col}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {active.rows.map((row, idx) => (
                  <tr key={idx} className="hover:bg-slate-50/70">
                    <td className="mono-num border-r border-slate-100 py-1.5 px-2.5 text-center text-slate-400">{idx + 1}</td>
                    {active.columns.map((col) => (
                      <td key={col} className="border-r border-slate-100 py-1.5 px-3 text-slate-800 whitespace-nowrap">
                        {row[col] ?? <span className="text-slate-300">—</span>}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
