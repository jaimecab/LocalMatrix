import type {
  AppSettings,
  BlockItem,
  CellItem,
  ColumnItem,
  CompareResponse,
  DocumentItem,
  MatrixPayload,
  ProjectSummary,
  TemplateItem,
  TemplatePackPayload,
} from './types';

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  getSettings: () => jsonFetch<AppSettings>('/api/settings'),
  updateSettings: (payload: Partial<AppSettings> & { llm_api_key?: string }) =>
    jsonFetch<AppSettings>('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getTemplates: () => jsonFetch<{ templates: TemplateItem[] }>('/api/templates'),
  listProjects: () => jsonFetch<{ projects: ProjectSummary[] }>('/api/projects'),
  createProject: (name: string, template_id: string) =>
    jsonFetch<{ id: number; name: string; template_id: string }>('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, template_id }),
    }),
  deleteProject: (id: number) =>
    jsonFetch<{ deleted: number }>(`/api/projects/${id}`, { method: 'DELETE' }),
  getMatrix: (id: number) => jsonFetch<MatrixPayload>(`/api/projects/${id}/matrix`),
  loadDemo: (projectId: number, pack: 'contracts' | 'invoices') =>
    jsonFetch<{ pack: string; ingested: unknown[] }>(`/api/projects/${projectId}/demo/${pack}`, {
      method: 'POST',
    }),
  uploadDocuments: async (projectId: number, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    return jsonFetch<{ documents: unknown[] }>(`/api/projects/${projectId}/documents`, {
      method: 'POST',
      body: fd,
    });
  },
  deleteDocument: (docId: number) =>
    jsonFetch<{ deleted: number }>(`/api/documents/${docId}`, { method: 'DELETE' }),
  addColumn: (projectId: number, col: { name: string; prompt: string; data_type: string }) =>
    jsonFetch<ColumnItem>(`/api/projects/${projectId}/columns`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(col),
    }),
  deleteColumn: (colId: number) =>
    jsonFetch<{ deleted: number }>(`/api/columns/${colId}`, { method: 'DELETE' }),
  patchCell: (cellId: number, payload: { value?: string; verified?: boolean }) =>
    jsonFetch<CellItem>(`/api/cells/${cellId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  validateProject: (projectId: number) =>
    jsonFetch<{ results: unknown[]; cells: CellItem[] }>(`/api/projects/${projectId}/validate`, {
      method: 'POST',
    }),
  addRule: (projectId: number, payload: { name: string; formula_expr: string }) =>
    jsonFetch<{ rule: { id: number; project_id: number; name: string; formula_expr: string; active: number }; results: unknown[]; cells: CellItem[] }>(
      `/api/projects/${projectId}/rules`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    ),
  updateRule: (
    ruleId: number,
    payload: { name?: string; formula_expr?: string; active?: boolean }
  ) =>
    jsonFetch<{ rule: { id: number; project_id: number; name: string; formula_expr: string; active: number }; results: unknown[]; cells: CellItem[] }>(
      `/api/rules/${ruleId}`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    ),
  deleteRule: (ruleId: number) =>
    jsonFetch<{ deleted: number; results: unknown[]; cells: CellItem[] }>(
      `/api/rules/${ruleId}`,
      { method: 'DELETE' }
    ),
  getDocumentBlocks: (docId: number) =>
    jsonFetch<{ document: DocumentItem; blocks: BlockItem[] }>(`/api/documents/${docId}/blocks`),
  compareDocuments: (projectId: number, docIds: number[]) =>
    jsonFetch<CompareResponse>(
      `/api/projects/${projectId}/compare?doc_ids=${docIds.join(',')}`
    ),
  exportTemplateUrl: (projectId: number) => `/api/projects/${projectId}/template-pack`,
  importTemplatePack: (projectId: number, payload: TemplatePackPayload) =>
    jsonFetch<{ imported: string; columns: ColumnItem[]; validation_rules: unknown[] }>(
      `/api/projects/${projectId}/template-pack`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    ),
  exportXlsxUrl: (projectId: number) => `/api/projects/${projectId}/export/xlsx`,
  exportCsvUrl: (projectId: number) => `/api/projects/${projectId}/export/csv`,
  pdfUrl: (docId: number) => `/api/documents/${docId}/pdf`,
};
