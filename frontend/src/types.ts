export interface BBox {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface ProjectSummary {
  id: number;
  name: string;
  template_id: string;
  created_at: string;
  doc_count: number;
  col_count: number;
}

export interface DocumentItem {
  id: number;
  project_id: number;
  filename: string;
  page_count: number;
  parser_engine: string;
  status: string;
  created_at: string;
}

export interface ColumnItem {
  id: number;
  project_id: number;
  name: string;
  prompt: string;
  data_type: 'text' | 'currency' | 'number' | 'date';
  position: number;
}

export interface CellItem {
  id: number;
  doc_id: number;
  col_id: number;
  value: string;
  normalized_number: number | null;
  confidence: 'high' | 'medium' | 'low' | 'pending';
  quote: string;
  page_no: number | null;
  bboxes: BBox[];
  status: 'pending' | 'running' | 'done' | 'error';
  verified: boolean;
  validation_flag: 'none' | 'ok' | 'mismatch' | 'missing';
  validation_msg: string;
  updated_at: string;
}

export interface ValidationRule {
  id: number;
  project_id: number;
  name: string;
  formula_expr: string;
  active: number;
}

export interface MatrixPayload {
  project: {
    id: number;
    name: string;
    template_id: string;
    created_at: string;
  };
  documents: DocumentItem[];
  columns: ColumnItem[];
  cells: CellItem[];
  validation_rules: ValidationRule[];
}

export interface TemplateItem {
  id: string;
  name: string;
  description: string;
  columns: Array<{ name: string; prompt: string; data_type: string }>;
  validation_rules: Array<{ name: string; formula_expr: string }>;
}

export interface AppSettings {
  air_gap_mode: boolean;
  llm_provider: 'ollama' | 'openai_compatible';
  llm_base_url: string;
  llm_model: string;
  has_api_key: boolean;
  is_local_endpoint: boolean;
  parser_engine: 'auto' | 'pypdfium2' | 'docling';
  ollama_reachable: boolean;
  ollama_models: string[];
  docling_available: boolean;
}

export interface RunProgress {
  active: boolean;
  completed: number;
  total: number;
  currentKey: string | null;
  model: string;
}

export interface BlockItem {
  id: number;
  page_no: number;
  block_idx: number;
  text: string;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface CompareRow {
  col_id: number;
  name: string;
  data_type: string;
  differs: boolean;
  min_doc_id: number | null;
  max_doc_id: number | null;
  cells_by_doc: Record<string, CellItem | null>;
}

export interface CompareResponse {
  documents: DocumentItem[];
  rows: CompareRow[];
}

export interface TemplatePackPayload {
  schema_version?: number;
  name: string;
  description?: string;
  mode?: 'replace' | 'append';
  columns: Array<{ name: string; prompt: string; data_type: string }>;
  validation_rules?: Array<{ name: string; formula_expr: string }>;
}
