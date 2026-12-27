import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from './api';
import { MatrixGrid } from './components/MatrixGrid';
import {
  AddColumnModal,
  CompareModal,
  NewProjectModal,
  RulesModal,
  SettingsModal,
  TemplatePackModal,
} from './components/Modals';
import { PdfViewer } from './components/PdfViewer';
import { TopBar } from './components/TopBar';
import type {
  AppSettings,
  CellItem,
  MatrixPayload,
  ProjectSummary,
  RunProgress,
  TemplateItem,
} from './types';

export const App: React.FC = () => {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<number | null>(null);
  const [matrix, setMatrix] = useState<MatrixPayload | null>(null);

  const [selectedDocId, setSelectedDocId] = useState<number | null>(null);
  const [selectedColId, setSelectedColId] = useState<number | null>(null);
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  const [showNewProject, setShowNewProject] = useState(false);
  const [showAddColumn, setShowAddColumn] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showRules, setShowRules] = useState(false);
  const [showCompare, setShowCompare] = useState(false);
  const [showTemplates, setShowTemplates] = useState(false);

  const [progress, setProgress] = useState<RunProgress>({
    active: false,
    completed: 0,
    total: 0,
    currentKey: null,
    model: '',
  });
  const esRef = useRef<EventSource | null>(null);

  const notify = useCallback((kind: 'ok' | 'err', text: string) => {
    setToast({ kind, text });
    setTimeout(() => setToast((cur) => (cur?.text === text ? null : cur)), 3800);
  }, []);

  const refreshProjects = useCallback(async () => {
    const res = await api.listProjects();
    setProjects(res.projects);
    return res.projects;
  }, []);

  const loadMatrix = useCallback(async (projectId: number) => {
    const m = await api.getMatrix(projectId);
    setMatrix(m);
    const preferredCell =
      m.cells.find((c) => c.validation_flag === 'mismatch') ??
      m.cells.find((c) => c.page_no !== null && c.bboxes.length > 0) ??
      null;
    const defaultDocId = preferredCell?.doc_id ?? m.documents[0]?.id ?? null;
    const defaultColId = preferredCell?.col_id ?? m.columns[0]?.id ?? null;
    setSelectedDocId((prev) =>
      prev && m.documents.some((d) => d.id === prev) ? prev : defaultDocId
    );
    setSelectedColId((prev) =>
      prev && m.columns.some((c) => c.id === prev) ? prev : defaultColId
    );
  }, []);

  // Bootstrap on mount
  useEffect(() => {
    (async () => {
      try {
        const [s, t, list] = await Promise.all([
          api.getSettings(),
          api.getTemplates(),
          refreshProjects(),
        ]);
        setSettings(s);
        setTemplates(t.templates);
        if (list.length > 0) {
          setActiveProjectId(list[0].id);
          await loadMatrix(list[0].id);
        } else {
          // Auto-create a clean starter workspace on very first launch
          const created = await api.createProject('Workspace 1', 'invoices');
          await refreshProjects();
          setActiveProjectId(created.id);
          await loadMatrix(created.id);
        }
      } catch (err) {
        notify('err', err instanceof Error ? err.message : 'Failed to connect to local backend');
      }
    })();
    return () => {
      esRef.current?.close();
    };
  }, [loadMatrix, notify, refreshProjects]);

  const handleSelectProject = async (id: number) => {
    esRef.current?.close();
    setProgress((p) => ({ ...p, active: false, currentKey: null }));
    setActiveProjectId(id);
    await loadMatrix(id);
  };

  const handleCreateProject = async (name: string, templateId: string) => {
    try {
      const created = await api.createProject(name, templateId);
      setShowNewProject(false);
      await refreshProjects();
      setActiveProjectId(created.id);
      await loadMatrix(created.id);
      notify('ok', `Created project "${name}"`);
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Failed to create project');
    }
  };

  const handleLoadDemo = async (pack: 'contracts' | 'invoices') => {
    try {
      let pid = activeProjectId;
      if (!pid || (matrix && matrix.documents.length > 0 && matrix.project.template_id !== pack)) {
        const label = pack === 'invoices' ? 'Demo · Vendor Invoices' : 'Demo · Commercial Contracts';
        const created = await api.createProject(label, pack);
        pid = created.id;
        setActiveProjectId(pid);
      }
      await api.loadDemo(pid, pack);
      await refreshProjects();
      await loadMatrix(pid);
      notify(
        'ok',
        pack === 'invoices'
          ? 'Loaded 5 demo invoices (INV-2026-004 contains a deliberate €45 mismatch). Click Run Extraction!'
          : 'Loaded 5 demo contracts. Click Run Extraction!'
      );
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Failed to load demo pack');
    }
  };

  const handleUploadFiles = async (files: File[]) => {
    if (!activeProjectId) return;
    try {
      await api.uploadDocuments(activeProjectId, files);
      await refreshProjects();
      await loadMatrix(activeProjectId);
      notify('ok', `Indexed ${files.length} PDF${files.length > 1 ? 's' : ''} locally`);
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Upload failed');
    }
  };

  const handleDeleteDocument = async (docId: number) => {
    if (!activeProjectId) return;
    await api.deleteDocument(docId);
    await refreshProjects();
    await loadMatrix(activeProjectId);
  };

  const handleAddColumn = async (col: { name: string; prompt: string; data_type: string }) => {
    if (!activeProjectId) return;
    try {
      await api.addColumn(activeProjectId, col);
      setShowAddColumn(false);
      await refreshProjects();
      await loadMatrix(activeProjectId);
      notify('ok', `Added column "${col.name}"`);
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Failed to add column');
    }
  };

  const handleDeleteColumn = async (colId: number) => {
    if (!activeProjectId) return;
    await api.deleteColumn(colId);
    await refreshProjects();
    await loadMatrix(activeProjectId);
  };

  const handleUpdateCellValue = async (cellId: number, value: string) => {
    if (!activeProjectId) return;
    try {
      await api.patchCell(cellId, { value });
      await loadMatrix(activeProjectId);
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Update failed');
    }
  };

  const handleToggleVerify = async (cell: CellItem) => {
    try {
      const updated = await api.patchCell(cell.id, { verified: !cell.verified });
      setMatrix((prev) =>
        prev
          ? {
              ...prev,
              cells: prev.cells.map((c) => (c.id === updated.id ? updated : c)),
            }
          : prev
      );
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Failed to update cell');
    }
  };

  const handleAddRule = async (name: string, formula_expr: string) => {
    if (!activeProjectId) return;
    const res = await api.addRule(activeProjectId, { name, formula_expr });
    setMatrix((prev) =>
      prev
        ? {
            ...prev,
            validation_rules: [...prev.validation_rules, res.rule],
            cells: res.cells,
          }
        : prev
    );
    notify('ok', `Added rule "${name}"`);
  };

  const handleToggleRule = async (ruleId: number, active: boolean) => {
    const res = await api.updateRule(ruleId, { active });
    setMatrix((prev) =>
      prev
        ? {
            ...prev,
            validation_rules: prev.validation_rules.map((r) =>
              r.id === ruleId ? res.rule : r
            ),
            cells: res.cells,
          }
        : prev
    );
  };

  const handleDeleteRule = async (ruleId: number) => {
    const res = await api.deleteRule(ruleId);
    setMatrix((prev) =>
      prev
        ? {
            ...prev,
            validation_rules: prev.validation_rules.filter((r) => r.id !== ruleId),
            cells: res.cells,
          }
        : prev
    );
    notify('ok', 'Rule removed');
  };

  const handleRunExtraction = (force: boolean, target?: { docId: number; colId: number }) => {
    if (!activeProjectId || !matrix) return;
    esRef.current?.close();

    const params = new URLSearchParams({ force: force ? 'true' : 'false' });
    if (target) {
      params.set('doc_id', String(target.docId));
      params.set('col_id', String(target.colId));
    }
    const url = `/api/projects/${activeProjectId}/run?${params.toString()}`;
    const es = new EventSource(url);
    esRef.current = es;

    es.addEventListener('run_started', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      setProgress({
        active: true,
        completed: 0,
        total: data.total,
        currentKey: null,
        model: data.model || '',
      });
      if (data.total === 0) {
        notify('ok', 'All cells are already extracted. Use Re-run All to force refresh.');
      }
    });

    es.addEventListener('cell_started', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      setProgress((p) => ({
        ...p,
        active: true,
        completed: data.completed,
        total: data.total,
        currentKey: `${data.doc_id}:${data.col_id}`,
      }));
    });

    es.addEventListener('cell_updated', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      const cell: CellItem = data.cell;
      setMatrix((prev) => {
        if (!prev) return prev;
        const exists = prev.cells.some(
          (c) => c.doc_id === cell.doc_id && c.col_id === cell.col_id
        );
        const nextCells = exists
          ? prev.cells.map((c) =>
              c.doc_id === cell.doc_id && c.col_id === cell.col_id ? cell : c
            )
          : [...prev.cells, cell];
        return { ...prev, cells: nextCells };
      });
      setProgress((p) => ({ ...p, completed: data.completed, total: data.total }));
    });

    es.addEventListener('validation_done', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      setMatrix((prev) => (prev ? { ...prev, cells: data.cells } : prev));
    });

    es.addEventListener('run_complete', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      setProgress((p) => ({ ...p, active: false, currentKey: null }));
      es.close();
      esRef.current = null;
      if (data.total > 0) {
        notify('ok', `Extracted ${data.completed} cells locally`);
      }
    });

    es.onerror = () => {
      setProgress((p) => ({ ...p, active: false, currentKey: null }));
      es.close();
      esRef.current = null;
    };
  };

  const handleCancelExtraction = () => {
    esRef.current?.close();
    esRef.current = null;
    setProgress((p) => ({ ...p, active: false, currentKey: null }));
    notify('ok', 'Extraction stopped');
  };

  const selectedDoc = useMemo(
    () => matrix?.documents.find((d) => d.id === selectedDocId) ?? null,
    [matrix, selectedDocId]
  );
  const selectedCol = useMemo(
    () => matrix?.columns.find((c) => c.id === selectedColId) ?? null,
    [matrix, selectedColId]
  );
  const selectedCell = useMemo(
    () =>
      matrix?.cells.find((c) => c.doc_id === selectedDocId && c.col_id === selectedColId) ?? null,
    [matrix, selectedDocId, selectedColId]
  );

  return (
    <div className="h-full w-full flex flex-col bg-slate-950 text-slate-100 overflow-hidden">
      <TopBar
        projects={projects}
        activeProjectId={activeProjectId}
        settings={settings}
        progress={progress}
        canRun={Boolean(matrix && matrix.documents.length > 0 && matrix.columns.length > 0)}
        onSelectProject={handleSelectProject}
        onOpenNewProject={() => setShowNewProject(true)}
        onLoadDemo={handleLoadDemo}
        onRunExtraction={handleRunExtraction}
        onCancelExtraction={handleCancelExtraction}
        onOpenSettings={() => setShowSettings(true)}
      />

      {/* Split Workspace: Matrix ↔ PDF Citation Viewer */}
      <main className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[minmax(0,1.25fr)_minmax(380px,0.95fr)] overflow-hidden">
        <MatrixGrid
          documents={matrix?.documents ?? []}
          columns={matrix?.columns ?? []}
          cells={matrix?.cells ?? []}
          rules={matrix?.validation_rules ?? []}
          selectedDocId={selectedDocId}
          selectedColId={selectedColId}
          progress={progress}
          onSelectCell={(docId, colId) => {
            setSelectedDocId(docId);
            setSelectedColId(colId);
          }}
          onUploadFiles={handleUploadFiles}
          onDeleteDocument={handleDeleteDocument}
          onOpenAddColumn={() => setShowAddColumn(true)}
          onDeleteColumn={handleDeleteColumn}
          onUpdateCellValue={handleUpdateCellValue}
          onOpenRules={() => setShowRules(true)}
          onOpenCompare={() => setShowCompare(true)}
          onOpenTemplates={() => setShowTemplates(true)}
          onRerunAll={() => handleRunExtraction(true)}
          onLoadDemo={handleLoadDemo}
        />

        <PdfViewer
          document={selectedDoc}
          column={selectedCol}
          cell={selectedCell}
          isExtracting={Boolean(
            progress.active &&
              selectedDocId &&
              selectedColId &&
              progress.currentKey === `${selectedDocId}:${selectedColId}`
          )}
          onToggleVerify={handleToggleVerify}
          onRerunCell={(docId, colId) => handleRunExtraction(true, { docId, colId })}
        />
      </main>

      {/* Modals */}
      {showNewProject && (
        <NewProjectModal
          templates={templates}
          onClose={() => setShowNewProject(false)}
          onCreate={handleCreateProject}
        />
      )}
      {showAddColumn && (
        <AddColumnModal onClose={() => setShowAddColumn(false)} onAdd={handleAddColumn} />
      )}
      {showRules && (
        <RulesModal
          rules={matrix?.validation_rules ?? []}
          columns={matrix?.columns ?? []}
          onClose={() => setShowRules(false)}
          onAddRule={handleAddRule}
          onToggleRule={handleToggleRule}
          onDeleteRule={handleDeleteRule}
        />
      )}
      {showCompare && activeProjectId && matrix && (
        <CompareModal
          projectId={activeProjectId}
          documents={matrix.documents}
          onClose={() => setShowCompare(false)}
          onJumpToCell={(docId, colId) => {
            setSelectedDocId(docId);
            setSelectedColId(colId);
          }}
        />
      )}
      {showTemplates && activeProjectId && matrix && (
        <TemplatePackModal
          projectId={activeProjectId}
          projectName={matrix.project.name}
          onClose={() => setShowTemplates(false)}
          onImported={async () => {
            await refreshProjects();
            await loadMatrix(activeProjectId);
            notify('ok', 'Template pack imported');
          }}
        />
      )}
      {showSettings && settings && (
        <SettingsModal
          settings={settings}
          onClose={() => setShowSettings(false)}
          onSave={async (payload) => {
            const updated = await api.updateSettings(payload);
            setSettings(updated);
            notify('ok', updated.air_gap_mode ? 'Settings saved (Air-Gap ON)' : 'Settings saved');
          }}
        />
      )}

      {/* Toast */}
      {toast && (
        <div
          className={`fixed bottom-4 left-1/2 -translate-x-1/2 z-50 px-4 py-2 rounded-lg border text-xs font-medium shadow-xl ${
            toast.kind === 'ok'
              ? 'bg-slate-900 border-emerald-500/40 text-emerald-200'
              : 'bg-slate-900 border-rose-500/40 text-rose-200'
          }`}
        >
          {toast.text}
        </div>
      )}
    </div>
  );
};

export default App;
