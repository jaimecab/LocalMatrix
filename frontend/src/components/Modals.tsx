import React, { useState } from 'react';
import { Calculator, Plus, ShieldCheck, ShieldAlert, Trash2, X } from 'lucide-react';
import type { AppSettings, ColumnItem, TemplateItem, ValidationRule } from '../types';

/* ------------------- New Project Modal ------------------- */

interface NewProjectModalProps {
  templates: TemplateItem[];
  onClose: () => void;
  onCreate: (name: string, templateId: string) => void;
}

export const NewProjectModal: React.FC<NewProjectModalProps> = ({
  templates,
  onClose,
  onCreate,
}) => {
  const [name, setName] = useState('');
  const [templateId, setTemplateId] = useState(templates[0]?.id || 'contracts');

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-xl border border-slate-700 bg-slate-900 shadow-2xl p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-white">Create New Matrix Project</h3>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Project Name</label>
            <input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Q1 2026 Vendor Invoices"
              className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-amber-400/60"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Template</label>
            <div className="space-y-1.5 max-h-56 overflow-auto pr-1">
              {templates.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setTemplateId(t.id)}
                  className={`w-full text-left rounded-lg border px-3 py-2 transition ${
                    templateId === t.id
                      ? 'border-amber-400 bg-amber-400/10'
                      : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                  }`}
                >
                  <div className="text-xs font-semibold text-white">{t.name}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">{t.description}</div>
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-5">
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded-md text-xs text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            disabled={!name.trim()}
            onClick={() => onCreate(name.trim(), templateId)}
            className="px-4 py-1.5 rounded-md bg-amber-400 hover:bg-amber-300 disabled:opacity-40 text-slate-950 text-xs font-semibold"
          >
            Create Project
          </button>
        </div>
      </div>
    </div>
  );
};

/* ------------------- Add Column Modal ------------------- */

interface AddColumnModalProps {
  onClose: () => void;
  onAdd: (col: { name: string; prompt: string; data_type: string }) => void;
}

export const AddColumnModal: React.FC<AddColumnModalProps> = ({ onClose, onAdd }) => {
  const [name, setName] = useState('');
  const [prompt, setPrompt] = useState('');
  const [dataType, setDataType] = useState<'text' | 'currency' | 'number' | 'date'>('text');

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-xl border border-slate-700 bg-slate-900 shadow-2xl p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-white">Add Extraction Column</h3>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Column Name</label>
            <input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Payment Terms"
              className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-amber-400/60"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Type</label>
            <select
              value={dataType}
              onChange={(e) => setDataType(e.target.value as 'text' | 'currency' | 'number' | 'date')}
              className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white"
            >
              <option value="text">Text</option>
              <option value="currency">Currency / Amount</option>
              <option value="number">Number</option>
              <option value="date">Date (YYYY-MM-DD)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">
              Extraction Prompt
            </label>
            <textarea
              rows={3}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Describe exactly what to extract from each PDF..."
              className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-amber-400/60"
            />
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-5">
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded-md text-xs text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            disabled={!name.trim() || !prompt.trim()}
            onClick={() => onAdd({ name: name.trim(), prompt: prompt.trim(), data_type: dataType })}
            className="px-4 py-1.5 rounded-md bg-amber-400 hover:bg-amber-300 disabled:opacity-40 text-slate-950 text-xs font-semibold"
          >
            Add Column
          </button>
        </div>
      </div>
    </div>
  );
};

/* ------------------- Settings / Air-Gap Modal ------------------- */

interface SettingsModalProps {
  settings: AppSettings;
  onClose: () => void;
  onSave: (payload: Partial<AppSettings> & { llm_api_key?: string }) => Promise<void>;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({ settings, onClose, onSave }) => {
  const [airGap, setAirGap] = useState(settings.air_gap_mode);
  const [provider, setProvider] = useState<'ollama' | 'openai_compatible'>(settings.llm_provider);
  const [baseUrl, setBaseUrl] = useState(settings.llm_base_url);
  const [model, setModel] = useState(settings.llm_model);
  const [apiKey, setApiKey] = useState('');
  const [parserEngine, setParserEngine] = useState<'auto' | 'pymupdf' | 'docling'>(
    settings.parser_engine
  );
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const handleSave = async () => {
    setErr(null);
    setSaving(true);
    try {
      await onSave({
        air_gap_mode: airGap,
        llm_provider: provider,
        llm_base_url: baseUrl.trim(),
        llm_model: model.trim(),
        llm_api_key: apiKey.trim() || undefined,
        parser_engine: parserEngine,
      });
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="w-full max-w-lg rounded-xl border border-slate-700 bg-slate-900 shadow-2xl p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-white">Engine & Air-Gap Security Settings</h3>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-4">
          {/* Air-Gap Toggle */}
          <div
            className={`rounded-lg border p-3 flex items-start justify-between gap-3 ${
              airGap
                ? 'border-emerald-500/40 bg-emerald-500/10'
                : 'border-amber-500/40 bg-amber-500/10'
            }`}
          >
            <div className="flex items-start gap-2.5">
              {airGap ? (
                <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
              ) : (
                <ShieldAlert className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
              )}
              <div>
                <div className="text-xs font-semibold text-white">Strict Air-Gap Mode</div>
                <p className="text-[11px] text-slate-300 mt-0.5">
                  When ON, the backend hard-blocks every non-localhost HTTP request at runtime. Documents can never leave your machine.
                </p>
              </div>
            </div>
            <input
              type="checkbox"
              checked={airGap}
              onChange={(e) => setAirGap(e.target.checked)}
              className="w-4 h-4 accent-emerald-400 mt-1 cursor-pointer"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Provider</label>
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value as 'ollama' | 'openai_compatible')}
                className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white"
              >
                <option value="ollama">Ollama (Local Native)</option>
                <option value="openai_compatible">OpenAI-Compatible (llama.cpp / vLLM / BYOK)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">PDF Parser</label>
              <select
                value={parserEngine}
                onChange={(e) => setParserEngine(e.target.value as 'auto' | 'pymupdf' | 'docling')}
                className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white"
              >
                <option value="auto">Auto (PyMuPDF + Docling OCR fallback)</option>
                <option value="pymupdf">PyMuPDF (Fast digital PDFs)</option>
                <option value="docling" disabled={!settings.docling_available}>
                  Docling {settings.docling_available ? '(Installed)' : '(Optional extra)'}
                </option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Base URL</label>
            <input
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="http://127.0.0.1:11434"
              className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs font-mono text-white"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">
              Model {settings.ollama_reachable ? '(detected local models below)' : '(Ollama offline)'}
            </label>
            <input
              list="ollama-models-list"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs font-mono text-white"
            />
            <datalist id="ollama-models-list">
              {settings.ollama_models.map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
            {settings.ollama_models.length > 0 && (
              <div className="flex flex-wrap gap-1 mt-1.5">
                {settings.ollama_models.map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setModel(m)}
                    className={`px-2 py-0.5 rounded text-[10px] font-mono border ${
                      model === m
                        ? 'border-amber-400 bg-amber-400/20 text-amber-200'
                        : 'border-slate-700 bg-slate-950 text-slate-400 hover:text-white'
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
            )}
          </div>

          {provider === 'openai_compatible' && (
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                API Key {settings.has_api_key ? '(saved — leave blank to keep)' : '(optional for local)'}
              </label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="sk-..."
                className="w-full rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs font-mono text-white"
              />
            </div>
          )}

          {err && (
            <div className="rounded-md border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {err}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 mt-5">
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded-md text-xs text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="px-4 py-1.5 rounded-md bg-amber-400 hover:bg-amber-300 text-slate-950 text-xs font-semibold disabled:opacity-50"
          >
            {saving ? 'Saving…' : 'Save Settings'}
          </button>
        </div>
      </div>
    </div>
  );
};

/* ------------------- Audit Formula Rule Builder Modal ------------------- */

const RULE_PRESETS = [
  { name: 'Invoice Math Audit (with IRPF)', formula_expr: 'subtotal + vat - withholding == total' },
  { name: 'Simple Invoice Tax Check', formula_expr: 'subtotal + vat == total' },
  { name: 'Annual-to-Monthly Rent Check', formula_expr: 'annual_value / 12 == monthly_payment' },
];

interface RulesModalProps {
  rules: ValidationRule[];
  columns: ColumnItem[];
  onClose: () => void;
  onAddRule: (name: string, formula_expr: string) => Promise<void>;
  onToggleRule: (ruleId: number, active: boolean) => Promise<void>;
  onDeleteRule: (ruleId: number) => Promise<void>;
}

export const RulesModal: React.FC<RulesModalProps> = ({
  rules,
  columns,
  onClose,
  onAddRule,
  onToggleRule,
  onDeleteRule,
}) => {
  const [name, setName] = useState('');
  const [formula, setFormula] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const numericCols = columns
    .filter((c) => c.data_type === 'currency' || c.data_type === 'number')
    .map((c) => c.name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, ''));

  const handleSubmit = async () => {
    setErr(null);
    setBusy(true);
    try {
      await onAddRule(name.trim(), formula.trim());
      setName('');
      setFormula('');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Invalid formula');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="w-full max-w-xl rounded-xl border border-slate-700 bg-slate-900 shadow-2xl p-5">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Calculator className="w-4 h-4 text-amber-400" />
            <h3 className="text-sm font-semibold text-white">Deterministic Audit Rules (Safe AST)</h3>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Existing rules */}
        <div className="space-y-2 mb-4 max-h-48 overflow-auto pr-1">
          {rules.length === 0 ? (
            <div className="text-xs text-slate-400 bg-slate-950/60 border border-slate-800 rounded-lg px-3 py-3 italic">
              No validation rules yet. Add one below to deterministically cross-check numeric columns.
            </div>
          ) : (
            rules.map((r) => (
              <div
                key={r.id}
                className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <input
                    type="checkbox"
                    checked={Boolean(r.active)}
                    onChange={(e) => onToggleRule(r.id, e.target.checked)}
                    className="w-3.5 h-3.5 accent-emerald-400 cursor-pointer shrink-0"
                  />
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-100 truncate">{r.name}</div>
                    <div className="text-[11px] font-mono text-amber-300/90 truncate">
                      {r.formula_expr}
                    </div>
                  </div>
                </div>
                <button
                  onClick={() => onDeleteRule(r.id)}
                  title="Delete rule"
                  className="p-1 rounded hover:bg-rose-500/20 text-slate-500 hover:text-rose-300 transition shrink-0"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>

        {/* Add new rule */}
        <div className="border-t border-slate-800 pt-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-200">Add New Rule</span>
            {numericCols.length > 0 && (
              <span className="text-[10px] text-slate-400 font-mono truncate max-w-[300px]">
                Vars: {numericCols.join(', ')}
              </span>
            )}
          </div>

          <div className="flex flex-wrap gap-1.5">
            {RULE_PRESETS.map((p) => (
              <button
                key={p.formula_expr}
                type="button"
                onClick={() => {
                  setName(p.name);
                  setFormula(p.formula_expr);
                  setErr(null);
                }}
                className="px-2 py-1 rounded border border-slate-700 bg-slate-950 hover:border-amber-400/50 text-[10px] font-mono text-slate-300 hover:text-amber-200 transition"
              >
                {p.formula_expr}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Rule name (e.g., Tax Audit)"
              className="rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white focus:outline-none focus:ring-2 focus:ring-amber-400/60"
            />
            <input
              value={formula}
              onChange={(e) => setFormula(e.target.value)}
              placeholder="subtotal + vat == total"
              className="rounded-md bg-slate-950 border border-slate-700 px-3 py-2 text-xs font-mono text-white focus:outline-none focus:ring-2 focus:ring-amber-400/60"
            />
          </div>

          {err && (
            <div className="rounded-md border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {err}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 mt-5">
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded-md text-xs text-slate-300 hover:bg-slate-800"
          >
            Close
          </button>
          <button
            onClick={handleSubmit}
            disabled={busy || !name.trim() || !formula.trim()}
            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-md bg-amber-400 hover:bg-amber-300 text-slate-950 text-xs font-semibold disabled:opacity-40"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>{busy ? 'Checking…' : 'Add & Evaluate Rule'}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
