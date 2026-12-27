import React, { useState } from 'react';
import {
  ChevronDown,
  Download,
  FileSpreadsheet,
  FolderPlus,
  Grid2x2,
  Play,
  ShieldCheck,
  ShieldAlert,
  Sparkles,
  Square,
  SlidersHorizontal,
} from 'lucide-react';
import type { AppSettings, ProjectSummary, RunProgress } from '../types';

interface TopBarProps {
  projects: ProjectSummary[];
  activeProjectId: number | null;
  settings: AppSettings | null;
  progress: RunProgress;
  canRun: boolean;
  onSelectProject: (id: number) => void;
  onOpenNewProject: () => void;
  onLoadDemo: (pack: 'contracts' | 'invoices') => void;
  onRunExtraction: (force: boolean) => void;
  onCancelExtraction: () => void;
  onOpenSettings: () => void;
}

export const TopBar: React.FC<TopBarProps> = ({
  projects,
  activeProjectId,
  settings,
  progress,
  canRun,
  onSelectProject,
  onOpenNewProject,
  onLoadDemo,
  onRunExtraction,
  onCancelExtraction,
  onOpenSettings,
}) => {
  const [demoOpen, setDemoOpen] = useState(false);

  const airGap = settings?.air_gap_mode ?? true;
  const modelName = settings?.llm_model || 'gemma3:4b';
  const ollamaOk = settings?.ollama_reachable ?? false;

  return (
    <header className="h-14 shrink-0 border-b border-slate-800/90 bg-slate-950/95 px-4 flex items-center justify-between gap-3 z-20">
      {/* Left: Brand + Project Picker */}
      <div className="flex items-center gap-3 min-w-0">
        <div className="flex items-center gap-2 pr-3 border-r border-slate-800">
          <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-amber-400 to-orange-500 flex items-center justify-center shadow-lg shadow-amber-500/20">
            <Grid2x2 className="w-4 h-4 text-slate-950 stroke-[2.5]" />
          </div>
          <div className="flex flex-col leading-none">
            <span className="font-semibold text-sm tracking-tight text-white">LocalMatrix</span>
            <span className="text-[10px] text-slate-400 font-medium tracking-wide">v0.4 · APACHE-2.0</span>
          </div>
        </div>

        {/* Project selector */}
        <div className="flex items-center gap-1.5 min-w-0">
          <select
            value={activeProjectId ?? ''}
            onChange={(e) => {
              const id = Number(e.target.value);
              if (id) onSelectProject(id);
            }}
            className="bg-slate-900 border border-slate-700/80 text-slate-100 text-xs font-medium rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-amber-400/50 max-w-[220px] truncate"
          >
            {projects.length === 0 && <option value="">No projects yet</option>}
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.doc_count} PDFs)
              </option>
            ))}
          </select>
          <button
            onClick={onOpenNewProject}
            title="Create new project"
            className="inline-flex items-center gap-1 px-2 py-1.5 rounded-md border border-slate-700/80 bg-slate-900 hover:bg-slate-800 text-xs text-slate-300 hover:text-white transition"
          >
            <FolderPlus className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">New</span>
          </button>
        </div>

        {/* Demo Pack Dropdown */}
        <div className="relative">
          <button
            onClick={() => setDemoOpen((o) => !o)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-indigo-500/40 bg-indigo-500/10 hover:bg-indigo-500/20 text-xs font-medium text-indigo-200 transition"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>Load Demo</span>
            <ChevronDown className="w-3 h-3 opacity-80" />
          </button>
          {demoOpen && (
            <>
              <div className="fixed inset-0 z-10" onClick={() => setDemoOpen(false)} />
              <div className="absolute left-0 mt-1.5 w-64 rounded-lg border border-slate-700 bg-slate-900 shadow-2xl shadow-black/60 z-20 p-1">
                <button
                  onClick={() => {
                    setDemoOpen(false);
                    onLoadDemo('invoices');
                  }}
                  className="w-full text-left px-3 py-2 rounded-md hover:bg-slate-800 transition"
                >
                  <div className="text-xs font-semibold text-white">5 Vendor Invoices (Math Audit)</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    Includes 1 intentional €45.00 overcharge caught automatically
                  </div>
                </button>
                <button
                  onClick={() => {
                    setDemoOpen(false);
                    onLoadDemo('contracts');
                  }}
                  className="w-full text-left px-3 py-2 rounded-md hover:bg-slate-800 transition"
                >
                  <div className="text-xs font-semibold text-white">5 Commercial Contracts</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    MSAs, leases & SaaS auto-renewal trap clauses
                  </div>
                </button>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Right: Air-Gap Shield + Model + Run + Export */}
      <div className="flex items-center gap-2 shrink-0">
        <button
          onClick={onOpenSettings}
          title="Configure Air-Gap Mode, Local LLM model, or optional BYOK endpoint"
          className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-[11px] font-semibold border transition ${
            airGap
              ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20'
              : 'border-amber-500/40 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20'
          }`}
        >
          {airGap ? (
            <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
          ) : (
            <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
          )}
          <span className="hidden md:inline">{airGap ? 'Air-Gapped · 100% Local' : 'BYOK / External Enabled'}</span>
          <span className="text-slate-500 hidden lg:inline">•</span>
          <span className={`hidden lg:inline font-mono text-[10px] ${ollamaOk ? 'text-slate-200' : 'text-rose-300'}`}>
            {modelName}
          </span>
          <SlidersHorizontal className="w-3 h-3 opacity-70 ml-0.5" />
        </button>

        {progress.active ? (
          <button
            onClick={onCancelExtraction}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-md bg-rose-500/20 border border-rose-500/50 text-rose-200 hover:bg-rose-500/30 text-xs font-semibold transition"
          >
            <Square className="w-3 h-3 fill-current" />
            <span>
              Stop ({progress.completed}/{progress.total})
            </span>
          </button>
        ) : (
          <button
            onClick={() => onRunExtraction(false)}
            disabled={!canRun}
            title="Extract all pending cells using local LLM"
            onContextMenu={(e) => {
              e.preventDefault();
              if (canRun) onRunExtraction(true);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-amber-400 hover:bg-amber-300 disabled:opacity-40 disabled:cursor-not-allowed text-slate-950 text-xs font-semibold shadow-sm shadow-amber-500/30 transition"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            <span>Run Extraction</span>
          </button>
        )}

        {activeProjectId && (
          <div className="flex items-center">
            <a
              href={`/api/projects/${activeProjectId}/export/xlsx`}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs font-medium text-slate-200 transition"
              title="Download styled Excel workbook with Matrix + Audit_Citations sheets"
            >
              <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" />
              <span className="hidden sm:inline">Export .xlsx</span>
            </a>
            <a
              href={`/api/projects/${activeProjectId}/export/csv`}
              className="ml-1 inline-flex items-center p-1.5 rounded-md border border-slate-800 bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition"
              title="Download CSV"
            >
              <Download className="w-3.5 h-3.5" />
            </a>
          </div>
        )}
      </div>
    </header>
  );
};
