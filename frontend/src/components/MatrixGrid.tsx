import React, { useMemo, useRef, useState } from 'react';
import {
  useReactTable,
  getCoreRowModel,
  flexRender,
  createColumnHelper,
} from '@tanstack/react-table';
import {
  AlertTriangle,
  CheckCircle2,
  FileJson,
  FileText,
  GitCompareArrows,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  Calculator,
} from 'lucide-react';
import type {
  CellItem,
  ColumnItem,
  DocumentItem,
  RunProgress,
  ValidationRule,
} from '../types';

interface MatrixGridProps {
  documents: DocumentItem[];
  columns: ColumnItem[];
  cells: CellItem[];
  rules: ValidationRule[];
  selectedDocId: number | null;
  selectedColId: number | null;
  progress: RunProgress;
  onSelectCell: (docId: number, colId: number) => void;
  onUploadFiles: (files: File[]) => void;
  onDeleteDocument: (docId: number) => void;
  onOpenAddColumn: () => void;
  onDeleteColumn: (colId: number) => void;
  onUpdateCellValue: (cellId: number, value: string) => void;
  onOpenRules: () => void;
  onOpenCompare: () => void;
  onOpenTemplates: () => void;
  onRerunAll: () => void;
  onLoadDemo: (pack: 'contracts' | 'invoices') => void;
}

type FilterMode = 'all' | 'mismatch' | 'low' | 'unverified';

const colHelper = createColumnHelper<DocumentItem>();

function confidenceDot(conf: CellItem['confidence']): string {
  switch (conf) {
    case 'high':
      return 'bg-emerald-400';
    case 'medium':
      return 'bg-amber-400';
    case 'low':
      return 'bg-rose-400';
    default:
      return 'bg-slate-600';
  }
}

export const MatrixGrid: React.FC<MatrixGridProps> = ({
  documents,
  columns,
  cells,
  rules,
  selectedDocId,
  selectedColId,
  progress,
  onSelectCell,
  onUploadFiles,
  onDeleteDocument,
  onOpenAddColumn,
  onDeleteColumn,
  onUpdateCellValue,
  onOpenRules,
  onOpenCompare,
  onOpenTemplates,
  onRerunAll,
  onLoadDemo,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const tableScrollRef = useRef<HTMLDivElement | null>(null);
  const selectedCellRef = useRef<HTMLDivElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [draftVal, setDraftVal] = useState('');
  const [filterMode, setFilterMode] = useState<FilterMode>('all');
  const [searchQuery, setSearchQuery] = useState('');

  const activeProjId = documents[0]?.project_id ?? null;
  React.useEffect(() => {
    setFilterMode('all');
    setSearchQuery('');
  }, [activeProjId]);

  React.useEffect(() => {
    const scroller = tableScrollRef.current;
    const el = selectedCellRef.current;
    if (!scroller || !el) return;
    const sRect = scroller.getBoundingClientRect();
    const eRect = el.getBoundingClientRect();
    const stickyLeftWidth = 210;
    if (eRect.right > sRect.right - 8) {
      scroller.scrollLeft += eRect.right - sRect.right + 24;
    } else if (eRect.left < sRect.left + stickyLeftWidth) {
      scroller.scrollLeft = Math.max(0, scroller.scrollLeft - (sRect.left + stickyLeftWidth - eRect.left) - 12);
    }
  }, [selectedDocId, selectedColId]);

  const cellMap = useMemo(() => {
    const m = new Map<string, CellItem>();
    for (const c of cells) m.set(`${c.doc_id}:${c.col_id}`, c);
    return m;
  }, [cells]);

  const mismatchCount = useMemo(
    () => cells.filter((c) => c.validation_flag === 'mismatch').length,
    [cells]
  );

  const filteredDocs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return documents.filter((doc) => {
      const rowCells = columns
        .map((col) => cellMap.get(`${doc.id}:${col.id}`))
        .filter((c): c is CellItem => Boolean(c));
      if (filterMode === 'mismatch' && !rowCells.some((c) => c.validation_flag === 'mismatch')) {
        return false;
      }
      if (filterMode === 'low' && !rowCells.some((c) => c.confidence === 'low' && c.status === 'done')) {
        return false;
      }
      if (filterMode === 'unverified' && rowCells.length > 0 && rowCells.every((c) => c.verified)) {
        return false;
      }
      if (q) {
        const hitName = doc.filename.toLowerCase().includes(q);
        const hitCell = rowCells.some((c) => c.value.toLowerCase().includes(q));
        return hitName || hitCell;
      }
      return true;
    });
  }, [documents, columns, cellMap, filterMode, searchQuery]);

  const columnSums = useMemo(() => {
    const sums = new Map<number, { total: number; count: number }>();
    for (const col of columns) {
      if (col.data_type !== 'currency' && col.data_type !== 'number') continue;
      let total = 0;
      let count = 0;
      for (const doc of filteredDocs) {
        const cell = cellMap.get(`${doc.id}:${col.id}`);
        if (cell && cell.normalized_number !== null && Number.isFinite(cell.normalized_number)) {
          total += cell.normalized_number;
          count += 1;
        }
      }
      sums.set(col.id, { total, count });
    }
    return sums;
  }, [columns, filteredDocs, cellMap]);

  const tableCols = useMemo(() => {
    const docCol = colHelper.display({
      id: '__document__',
      header: () => (
        <div className="flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          <span>Document ({documents.length})</span>
        </div>
      ),
      cell: (info) => {
        const doc = info.row.original;
        const isActiveRow = doc.id === selectedDocId;
        const hasRowMismatch = columns.some(
          (c) => cellMap.get(`${doc.id}:${c.id}`)?.validation_flag === 'mismatch'
        );
        return (
          <div
            onClick={() => {
              const firstCol = columns[0]?.id;
              if (firstCol) onSelectCell(doc.id, firstCol);
            }}
            className={`group flex items-center justify-between gap-2 px-3 py-2.5 cursor-pointer h-full border-r border-slate-800 ${
              isActiveRow ? 'bg-slate-800' : 'bg-slate-950 hover:bg-slate-900'
            }`}
          >
            <div className="flex items-center gap-2 min-w-0">
              <FileText
                className={`w-3.5 h-3.5 shrink-0 ${
                  hasRowMismatch ? 'text-rose-400' : 'text-slate-400'
                }`}
              />
              <div className="min-w-0">
                <div
                  className="text-xs font-medium text-slate-100 truncate max-w-[180px]"
                  title={doc.filename}
                >
                  {doc.filename}
                </div>
                <div className="text-[10px] text-slate-500 flex items-center gap-1.5">
                  <span>{doc.page_count}p</span>
                  <span>·</span>
                  <span className="uppercase">{doc.parser_engine}</span>
                  {hasRowMismatch && (
                    <span className="text-rose-400 font-semibold">· AUDIT FAIL</span>
                  )}
                </div>
              </div>
            </div>
            <button
              onClick={(e) => {
                e.stopPropagation();
                onDeleteDocument(doc.id);
              }}
              title="Remove document"
              className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-rose-500/20 text-slate-500 hover:text-rose-300 transition"
            >
              <Trash2 className="w-3 h-3" />
            </button>
          </div>
        );
      },
    });

    const dataCols = columns.map((col) =>
      colHelper.display({
        id: `col_${col.id}`,
        header: () => (
          <div className="group flex items-start justify-between gap-1.5 min-w-[155px] max-w-[230px]">
            <div className="min-w-0">
              <div className="text-[11px] font-semibold text-slate-200 truncate" title={col.prompt}>
                {col.name}
              </div>
              <div className="text-[10px] text-slate-500 truncate max-w-[175px]" title={col.prompt}>
                {col.data_type} · {col.prompt}
              </div>
            </div>
            <button
              onClick={() => onDeleteColumn(col.id)}
              title={`Delete column "${col.name}"`}
              className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-rose-500/20 text-slate-500 hover:text-rose-300 transition shrink-0"
            >
              <Trash2 className="w-3 h-3" />
            </button>
          </div>
        ),
        cell: (info) => {
          const doc = info.row.original;
          const key = `${doc.id}:${col.id}`;
          const cell = cellMap.get(key);
          const isSelected = selectedDocId === doc.id && selectedColId === col.id;
          const isRunning = progress.active && progress.currentKey === key;
          const isEditing = editingKey === key;

          if (isEditing && cell) {
            return (
              <div className="p-1 h-full bg-slate-900">
                <input
                  autoFocus
                  value={draftVal}
                  onChange={(e) => setDraftVal(e.target.value)}
                  onBlur={() => {
                    if (draftVal !== cell.value) onUpdateCellValue(cell.id, draftVal);
                    setEditingKey(null);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      if (draftVal !== cell.value) onUpdateCellValue(cell.id, draftVal);
                      setEditingKey(null);
                    } else if (e.key === 'Escape') {
                      setEditingKey(null);
                    }
                  }}
                  className="w-full h-full px-2 py-1 text-xs bg-slate-950 border border-amber-400 rounded text-white focus:outline-none"
                />
              </div>
            );
          }

          let bg = 'hover:bg-slate-800/50';
          if (cell?.validation_flag === 'mismatch') {
            bg = 'bg-rose-950/50 hover:bg-rose-900/50 border-rose-500/40';
          } else if (cell?.validation_flag === 'ok') {
            bg = 'bg-emerald-950/25 hover:bg-emerald-950/40';
          }
          if (isSelected) {
            bg = 'bg-amber-400/15 ring-1 ring-inset ring-amber-400';
          }

          return (
            <div
              ref={isSelected ? selectedCellRef : undefined}
              onClick={() => onSelectCell(doc.id, col.id)}
              onDoubleClick={() => {
                if (!cell) return;
                setDraftVal(cell.value);
                setEditingKey(key);
              }}
              title={
                cell?.validation_msg
                  ? cell.validation_msg
                  : cell?.quote
                  ? `Page ${cell.page_no ?? '?'}: "${cell.quote}"`
                  : 'Click to inspect · Double-click to edit'
              }
              className={`px-3 py-2 h-full min-h-[46px] cursor-pointer transition flex flex-col justify-center gap-0.5 ${bg}`}
            >
              {isRunning ? (
                <div className="flex items-center gap-1.5 text-[11px] text-amber-300">
                  <Loader2 className="w-3 h-3 animate-spin" />
                  <span>Extracting…</span>
                </div>
              ) : !cell || cell.status === 'pending' ? (
                <span className="text-[11px] text-slate-600 italic">—</span>
              ) : (
                <>
                  <div className="flex items-center justify-between gap-1.5">
                    <span
                      className={`text-xs truncate max-w-[180px] ${
                        col.data_type === 'currency' || col.data_type === 'number'
                          ? 'font-mono tabular-nums font-medium'
                          : ''
                      } ${
                        cell.validation_flag === 'mismatch'
                          ? 'text-rose-200 font-semibold'
                          : cell.value.toLowerCase() === 'not found'
                          ? 'text-slate-500 italic'
                          : 'text-slate-100'
                      }`}
                    >
                      {cell.value}
                    </span>
                    <div className="flex items-center gap-1 shrink-0">
                      {cell.verified && (
                        <CheckCircle2 className="w-3 h-3 text-emerald-400" />
                      )}
                      {cell.validation_flag === 'mismatch' && (
                        <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
                      )}
                      <span
                        className={`w-1.5 h-1.5 rounded-full ${confidenceDot(cell.confidence)}`}
                        title={`Confidence: ${cell.confidence}`}
                      />
                    </div>
                  </div>
                  {cell.validation_flag === 'mismatch' ? (
                    <span className="text-[10px] font-medium text-rose-300 truncate max-w-[190px]">
                      {cell.validation_msg}
                    </span>
                  ) : cell.page_no ? (
                    <span className="text-[10px] text-slate-500">
                      p.{cell.page_no} · {cell.bboxes.length > 0 ? 'cited' : 'no box'}
                    </span>
                  ) : null}
                </>
              )}
            </div>
          );
        },
      })
    );

    return [docCol, ...dataCols];
  }, [
    documents.length,
    columns,
    cellMap,
    selectedDocId,
    selectedColId,
    progress,
    editingKey,
    draftVal,
    onSelectCell,
    onDeleteDocument,
    onDeleteColumn,
    onUpdateCellValue,
  ]);

  const table = useReactTable({
    data: filteredDocs,
    columns: tableCols,
    getCoreRowModel: getCoreRowModel(),
  });

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const allowed = ['.pdf', '.docx', '.txt', '.md'];
    const files = Array.from(e.dataTransfer.files).filter((f) =>
      allowed.some((ext) => f.name.toLowerCase().endsWith(ext))
    );
    if (files.length > 0) onUploadFiles(files);
  };

  return (
    <section
      className={`flex flex-col h-full min-w-0 bg-slate-950 relative ${
        dragging ? 'ring-2 ring-inset ring-amber-400 bg-amber-500/5' : ''
      }`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
    >
      {/* Matrix Sub-toolbar */}
      <div className="h-11 shrink-0 px-3 border-b border-slate-800/80 bg-slate-900/60 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.txt,.md,application/pdf"
            multiple
            hidden
            onChange={(e) => {
              const files = Array.from(e.target.files ?? []);
              if (files.length > 0) onUploadFiles(files);
              e.target.value = '';
            }}
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            title="Upload PDF, DOCX, TXT, or Markdown files"
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
          >
            <Upload className="w-3.5 h-3.5 text-amber-400" />
            <span>Upload</span>
          </button>
          <button
            onClick={onOpenAddColumn}
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
          >
            <Plus className="w-3.5 h-3.5" />
            <span className="hidden xl:inline">Column</span>
          </button>
          <button
            onClick={onOpenCompare}
            disabled={documents.length < 2}
            title="Compare 2–4 documents side-by-side"
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 disabled:opacity-40 transition"
          >
            <GitCompareArrows className="w-3.5 h-3.5 text-indigo-300" />
            <span className="hidden sm:inline">Compare</span>
          </button>
          <button
            onClick={onOpenTemplates}
            title="Import / export shareable .localmatrix.json templates"
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
          >
            <FileJson className="w-3.5 h-3.5 text-emerald-300" />
            <span className="hidden 2xl:inline">Templates</span>
          </button>
          <button
            onClick={onOpenRules}
            title={
              rules.length > 0
                ? rules.map((r) => `${r.name}: ${r.formula_expr}`).join('\n')
                : 'Configure deterministic cross-column math audit rules'
            }
            className={`inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-medium border transition ${
              mismatchCount > 0
                ? 'border-rose-500/50 bg-rose-500/15 text-rose-200 hover:bg-rose-500/25'
                : rules.length > 0
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20'
                : 'border-slate-700 bg-slate-800/70 text-slate-300 hover:bg-slate-700'
            }`}
          >
            <Calculator className="w-3 h-3" />
            <span>
              {mismatchCount > 0
                ? `${mismatchCount} Math Mismatch${mismatchCount > 1 ? 'es' : ''}`
                : rules.length > 0
                ? 'Audit Rules'
                : 'Add Rule'}
            </span>
          </button>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {progress.active && (
            <div className="flex items-center gap-2 text-[11px] text-amber-300">
              <div className="w-24 h-1.5 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-amber-400 transition-all duration-300"
                  style={{
                    width: `${progress.total ? Math.round((progress.completed / progress.total) * 100) : 0}%`,
                  }}
                />
              </div>
              <span className="font-mono">
                {progress.completed}/{progress.total}
              </span>
            </div>
          )}
          <button
            onClick={onRerunAll}
            disabled={progress.active || documents.length === 0 || columns.length === 0}
            title="Re-extract every cell from scratch"
            className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] text-slate-400 hover:text-slate-100 hover:bg-slate-800 disabled:opacity-30 transition"
          >
            <RefreshCw className="w-3 h-3" />
            <span className="hidden sm:inline">Re-run All</span>
          </button>
        </div>
      </div>

      {/* Compact Filter & Search Strip */}
      {documents.length > 0 && (
        <div className="h-9 shrink-0 px-3 border-b border-slate-800/70 bg-slate-950/90 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            {(
              [
                ['all', `All (${documents.length})`],
                ['mismatch', `Mismatches (${mismatchCount})`],
                ['low', 'Low Conf'],
                ['unverified', 'Unverified'],
              ] as Array<[FilterMode, string]>
            ).map(([mode, label]) => (
              <button
                key={mode}
                onClick={() => setFilterMode(mode)}
                className={`px-2 py-0.5 rounded text-[10px] font-medium transition ${
                  filterMode === mode
                    ? mode === 'mismatch'
                      ? 'bg-rose-500/25 text-rose-200 border border-rose-500/40'
                      : 'bg-amber-400/20 text-amber-200 border border-amber-400/40'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/70 border border-transparent'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="relative flex items-center">
            <Search className="w-3 h-3 text-slate-500 absolute left-2 pointer-events-none" />
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter rows…"
              className="w-36 sm:w-44 pl-6 pr-2 py-0.5 rounded bg-slate-900 border border-slate-800 text-[11px] text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-amber-400/50"
            />
          </div>
        </div>
      )}

      {/* Empty state */}
      {documents.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
          <div className="w-12 h-12 rounded-2xl bg-slate-900 border border-slate-800 flex items-center justify-center mb-4">
            <Upload className="w-6 h-6 text-amber-400" />
          </div>
          <h2 className="text-base font-semibold text-white">Drop PDFs here to build your matrix</h2>
          <p className="text-xs text-slate-400 max-w-sm mt-1.5 leading-relaxed">
            Every file is parsed and extracted 100% locally on your machine with verifiable page coordinates. Zero cloud uploads.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-2.5 mt-5">
            <button
              onClick={() => onLoadDemo('invoices')}
              className="px-3.5 py-2 rounded-lg bg-amber-400 hover:bg-amber-300 text-slate-950 text-xs font-semibold transition"
            >
              Try Demo: 5 Invoices (Math Audit)
            </button>
            <button
              onClick={() => onLoadDemo('contracts')}
              className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-100 text-xs font-medium transition"
            >
              Try Demo: 5 Contracts
            </button>
            <button
              onClick={() => fileInputRef.current?.click()}
              className="px-3.5 py-2 rounded-lg border border-slate-700 hover:bg-slate-900 text-slate-300 text-xs font-medium transition"
            >
              Browse Local PDFs
            </button>
          </div>
        </div>
      ) : (
        <div ref={tableScrollRef} className="flex-1 overflow-auto">
          <table className="w-full border-collapse text-left">
            <thead className="sticky top-0 z-10 bg-slate-900 border-b border-slate-800">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((header, i) => (
                    <th
                      key={header.id}
                      className={`px-3 py-2 border-r border-slate-800/80 align-top ${
                        i === 0 ? 'sticky left-0 z-20 bg-slate-900 min-w-[205px]' : ''
                      }`}
                    >
                      {header.isPlaceholder
                        ? null
                        : flexRender(header.column.columnDef.header, header.getContext())}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {table.getRowModel().rows.map((row) => (
                <tr key={row.id} className="align-stretch">
                  {row.getVisibleCells().map((cell, i) => (
                    <td
                      key={cell.id}
                      className={`p-0 border-r border-slate-800/70 align-stretch ${
                        i === 0 ? 'sticky left-0 z-10 bg-slate-950 min-w-[205px]' : 'min-w-[145px]'
                      }`}
                    >
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
            {filteredDocs.length > 0 && columnSums.size > 0 && (
              <tfoot className="sticky bottom-0 z-10 bg-slate-900/95 border-t border-slate-700/80 backdrop-blur-xs">
                <tr>
                  <td className="sticky left-0 z-20 bg-slate-900 px-3 py-2 border-r border-slate-800 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    SUM · {filteredDocs.length} doc{filteredDocs.length > 1 ? 's' : ''}
                  </td>
                  {columns.map((col) => {
                    const entry = columnSums.get(col.id);
                    return (
                      <td
                        key={`sum_${col.id}`}
                        className="px-3 py-2 border-r border-slate-800/70 text-[11px] font-mono tabular-nums text-amber-300 font-semibold"
                      >
                        {entry && entry.count > 0
                          ? entry.total.toLocaleString(undefined, {
                              minimumFractionDigits: col.data_type === 'currency' ? 2 : 0,
                              maximumFractionDigits: 2,
                            })
                          : ''}
                      </td>
                    );
                  })}
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}

      {/* Drag overlay */}
      {dragging && (
        <div className="absolute inset-0 bg-slate-950/75 backdrop-blur-sm flex items-center justify-center pointer-events-none z-30">
          <div className="px-6 py-4 rounded-xl border-2 border-dashed border-amber-400 bg-slate-900 text-amber-200 text-sm font-semibold">
            Release to ingest PDFs locally
          </div>
        </div>
      )}
    </section>
  );
};
