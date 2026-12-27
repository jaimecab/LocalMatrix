import React, { useEffect, useRef, useState } from 'react';
import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  FileSearch,
  RefreshCw,
  ZoomIn,
  ZoomOut,
  Quote,
} from 'lucide-react';
import type { BlockItem, CellItem, ColumnItem, DocumentItem } from '../types';
import { api } from '../api';

// Bundle worker locally — ZERO external CDN requests (100% air-gap safe)
pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface PdfViewerProps {
  document: DocumentItem | null;
  column: ColumnItem | null;
  cell: CellItem | null;
  isExtracting?: boolean;
  onToggleVerify: (cell: CellItem) => void;
  onRerunCell?: (docId: number, colId: number) => void;
}

export const PdfViewer: React.FC<PdfViewerProps> = ({
  document: docItem,
  column,
  cell,
  isExtracting,
  onToggleVerify,
  onRerunCell,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const highlightRef = useRef<HTMLDivElement | null>(null);
  const pdfRef = useRef<pdfjsLib.PDFDocumentProxy | null>(null);

  const [numPages, setNumPages] = useState(0);
  const [pageNo, setPageNo] = useState(1);
  const [scale, setScale] = useState(0.95);
  const [canvasSize, setCanvasSize] = useState({ width: 0, height: 0 });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [textBlocks, setTextBlocks] = useState<BlockItem[]>([]);

  const isPdf = Boolean(docItem?.filename.toLowerCase().endsWith('.pdf'));

  // Load PDF or structured text/DOCX blocks when docItem changes
  useEffect(() => {
    let cancelled = false;
    if (!docItem) {
      pdfRef.current = null;
      setNumPages(0);
      setTextBlocks([]);
      return;
    }
    if (!isPdf) {
      pdfRef.current = null;
      setNumPages(1);
      setPageNo(1);
      setLoading(true);
      setError(null);
      api
        .getDocumentBlocks(docItem.id)
        .then((res) => {
          if (!cancelled) {
            setTextBlocks(res.blocks);
            setLoading(false);
          }
        })
        .catch((err) => {
          if (!cancelled) {
            setError(err instanceof Error ? err.message : 'Failed to load document blocks');
            setLoading(false);
          }
        });
      return () => {
        cancelled = true;
      };
    }

    setTextBlocks([]);
    setLoading(true);
    setError(null);
    const task = pdfjsLib.getDocument(api.pdfUrl(docItem.id));
    task.promise
      .then((pdf) => {
        if (cancelled) {
          pdf.destroy();
          return;
        }
        pdfRef.current = pdf;
        setNumPages(pdf.numPages);
        const target = cell?.page_no && cell.page_no >= 1 && cell.page_no <= pdf.numPages ? cell.page_no : 1;
        setPageNo(target);
        setLoading(false);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load PDF');
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
      task.destroy().catch(() => {});
    };
  }, [docItem?.id, isPdf]);

  // Jump automatically to the cited page when clicking a different cell
  useEffect(() => {
    if (cell?.page_no && numPages > 0 && cell.page_no >= 1 && cell.page_no <= numPages) {
      setPageNo(cell.page_no);
    }
  }, [cell?.id, cell?.page_no, numPages]);

  // Render active page onto canvas
  useEffect(() => {
    let renderTask: pdfjsLib.RenderTask | null = null;
    let cancelled = false;

    const renderPage = async () => {
      const pdf = pdfRef.current;
      const canvas = canvasRef.current;
      if (!pdf || !canvas || pageNo < 1 || pageNo > pdf.numPages) return;

      const page = await pdf.getPage(pageNo);
      if (cancelled) return;

      const dpr = window.devicePixelRatio || 1;
      const viewport = page.getViewport({ scale });
      canvas.width = Math.floor(viewport.width * dpr);
      canvas.height = Math.floor(viewport.height * dpr);
      canvas.style.width = `${viewport.width}px`;
      canvas.style.height = `${viewport.height}px`;
      setCanvasSize({ width: viewport.width, height: viewport.height });

      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      renderTask = page.render({ canvasContext: ctx, viewport });
      try {
        await renderTask.promise;
        if (!cancelled && highlightRef.current && containerRef.current) {
          const scroller = containerRef.current;
          const box = highlightRef.current;
          const sRect = scroller.getBoundingClientRect();
          const bRect = box.getBoundingClientRect();
          const isVisible = bRect.top >= sRect.top + 20 && bRect.bottom <= sRect.bottom - 20;
          if (!isVisible) {
            const targetTop =
              scroller.scrollTop + (bRect.top - sRect.top) - scroller.clientHeight * 0.45;
            scroller.scrollTo({ top: Math.max(0, targetTop), behavior: 'smooth' });
          }
        }
      } catch {
        // render cancelled
      }
    };

    renderPage();
    return () => {
      cancelled = true;
      if (renderTask) renderTask.cancel();
    };
  }, [docItem?.id, numPages, pageNo, scale, cell?.id]);

  const activeBoxes = cell && cell.page_no === pageNo ? cell.bboxes : [];

  return (
    <aside className="flex flex-col h-full bg-slate-900/70 border-l border-slate-800/90 min-w-0">
      {/* Citation Inspector Strip */}
      <div className="shrink-0 p-3 border-b border-slate-800/90 bg-slate-950/75">
        {cell && column && docItem ? (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-400">
                  {column.name} · {docItem.filename}
                </div>
                <div className="text-sm font-semibold text-white mt-0.5 break-words">
                  {cell.value || '—'}
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {onRerunCell && (
                  <button
                    onClick={() => onRerunCell(docItem.id, column.id)}
                    disabled={Boolean(isExtracting)}
                    title="Re-extract just this cell"
                    className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium border border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-300 disabled:opacity-40 transition"
                  >
                    <RefreshCw className={`w-3 h-3 ${isExtracting ? 'animate-spin text-amber-400' : ''}`} />
                    <span className="hidden xl:inline">Retry</span>
                  </button>
                )}
                <button
                  onClick={() => onToggleVerify(cell)}
                  className={`shrink-0 inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-semibold border transition ${
                    cell.verified
                      ? 'border-emerald-500/50 bg-emerald-500/20 text-emerald-200'
                      : 'border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-300'
                  }`}
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{cell.verified ? 'Verified' : 'Verify'}</span>
                </button>
              </div>
            </div>

            {cell.validation_flag === 'mismatch' && (
              <div className="flex items-start gap-1.5 rounded-md border border-rose-500/40 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
                <AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />
                <span>{cell.validation_msg}</span>
              </div>
            )}

            {cell.quote ? (
              <div className="flex items-start gap-2 rounded-md border border-amber-400/30 bg-amber-400/5 px-2.5 py-1.5 text-[11px] text-slate-300">
                <Quote className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                <div className="min-w-0">
                  <span className="italic leading-relaxed">“{cell.quote}”</span>
                  {cell.page_no && (
                    <span className="ml-1.5 text-[10px] font-mono text-amber-300/90">
                      [p.{cell.page_no}]
                    </span>
                  )}
                </div>
              </div>
            ) : (
              <div className="text-[11px] text-slate-500 italic">
                No verbatim quote attached to this cell.
              </div>
            )}
          </div>
        ) : (
          <div className="flex items-center gap-2 text-xs text-slate-400 py-1">
            <FileSearch className="w-4 h-4 text-slate-500" />
            <span>Click any cell in the matrix to jump to its exact cited source box.</span>
          </div>
        )}
      </div>

      {/* PDF Toolbar */}
      <div className="h-10 shrink-0 px-3 border-b border-slate-800/80 bg-slate-900 flex items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-1">
          <button
            onClick={() => setPageNo((p) => Math.max(1, p - 1))}
            disabled={pageNo <= 1}
            className="p-1 rounded hover:bg-slate-800 disabled:opacity-30 text-slate-300"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <span className="px-2 font-mono text-[11px] text-slate-300">
            Page {numPages > 0 ? pageNo : 0} / {numPages}
          </span>
          <button
            onClick={() => setPageNo((p) => Math.min(numPages, p + 1))}
            disabled={pageNo >= numPages}
            className="p-1 rounded hover:bg-slate-800 disabled:opacity-30 text-slate-300"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center gap-1">
          <button
            onClick={() => setScale((s) => Math.max(0.65, +(s - 0.15).toFixed(2)))}
            className="p-1 rounded hover:bg-slate-800 text-slate-300"
            title="Zoom out"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <span className="w-11 text-center font-mono text-[11px] text-slate-400">
            {Math.round(scale * 100)}%
          </span>
          <button
            onClick={() => setScale((s) => Math.min(2.2, +(s + 0.15).toFixed(2)))}
            className="p-1 rounded hover:bg-slate-800 text-slate-300"
            title="Zoom in"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* PDF or DOCX/TXT Canvas Area */}
      <div
        ref={containerRef}
        className="flex-1 overflow-auto bg-slate-950/60 p-4 flex justify-center items-start"
      >
        {!docItem ? (
          <div className="h-full flex items-center justify-center text-xs text-slate-500">
            No document selected
          </div>
        ) : error ? (
          <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg px-4 py-3">
            {error}
          </div>
        ) : !isPdf ? (
          <div className="w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-lg p-5 space-y-2.5 shadow-xl">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 pb-2 border-b border-slate-800">
              {docItem.filename} · {docItem.parser_engine.toUpperCase()} Blocks ({textBlocks.length})
            </div>
            {loading ? (
              <div className="text-xs text-slate-400">Loading blocks…</div>
            ) : (
              textBlocks.map((b) => {
                const q = (cell?.quote || '').trim().toLowerCase();
                const hit = q.length >= 4 && b.text.toLowerCase().includes(q.slice(0, Math.min(q.length, 28)));
                return (
                  <p
                    key={b.id}
                    className={`text-xs leading-relaxed rounded px-2.5 py-1.5 border ${
                      hit
                        ? 'bg-amber-400/15 border-amber-400/60 text-amber-50'
                        : 'border-transparent text-slate-300'
                    }`}
                  >
                    {b.text}
                  </p>
                );
              })
            )}
          </div>
        ) : (
          <div className="relative inline-block shadow-2xl shadow-black/70 rounded overflow-hidden bg-white">
            {loading && (
              <div className="absolute inset-0 bg-slate-900/70 flex items-center justify-center text-xs text-slate-200 z-20">
                Rendering PDF…
              </div>
            )}
            <canvas ref={canvasRef} className="block" />
            {/* Exact Visual Citation Bounding-Box Overlays */}
            {canvasSize.width > 0 &&
              activeBoxes.map((b, idx) => (
                <div
                  key={`${pageNo}-${idx}`}
                  ref={idx === 0 ? highlightRef : undefined}
                  style={{
                    position: 'absolute',
                    left: `${Math.max(0, b.x0 * canvasSize.width - 2)}px`,
                    top: `${Math.max(0, b.y0 * canvasSize.height - 2)}px`,
                    width: `${Math.max(10, (b.x1 - b.x0) * canvasSize.width + 4)}px`,
                    height: `${Math.max(10, (b.y1 - b.y0) * canvasSize.height + 4)}px`,
                  }}
                  className="pointer-events-none rounded-sm bg-amber-300/35 border border-amber-500 citation-highlight z-10"
                />
              ))}
          </div>
        )}
      </div>
    </aside>
  );
};
