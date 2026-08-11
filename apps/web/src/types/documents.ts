export type DocumentStatus =
  | "uploaded"
  | "queued"
  | "processing"
  | "ready"
  | "searchable"
  | "failed"
  | "deleted";

export type JobStatus =
  | "queued"
  | "validating"
  | "extracting"
  | "chunking"
  | "embedding"
  | "indexing"
  | "verifying"
  | "completed"
  | "retrying"
  | "failed"
  | "cancelled";

export type SearchIndexStatus =
  | "not_indexed"
  | "processing"
  | "indexed"
  | "searchable";

export interface Workspace {
  id: string;
  name: string;
  slug: string;
}

export interface WorkspaceList {
  items: Workspace[];
  total: number;
}

export interface DocumentMetadata {
  id: string;
  workspace_id: string;
  original_filename: string;
  title: string;
  status: DocumentStatus;
  page_count: number | null;
  chunk_count: number;
  file_extension?: string;
  mime_type?: string | null;
  file_size_bytes?: number;
  checksum?: string | null;
  storage_path?: string;
  error_message?: string | null;
  created_at: string;
}

export type DocumentSortBy = "created_at" | "title" | "file_size_bytes" | "status";
export type SortOrder = "asc" | "desc";

export interface GetDocumentsOptions {
  status?: string;
  search?: string;
  sortBy?: DocumentSortBy;
  order?: SortOrder;
  limit?: number;
  offset?: number;
}

export interface DocumentProcessingJob {
  id: string;
  workspace_id: string;
  document_id: string;
  task_id: string | null;
  job_type: string;
  status: JobStatus;
  current_stage: string;
  progress_percent: number;
  attempt_count: number;
  max_attempts: number;
  error_code: string | null;
  safe_error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  last_heartbeat_at: string | null;
  created_at: string;
  updated_at: string;
  can_retry?: boolean;
  can_cancel?: boolean;
}

export interface ActiveDocumentJob {
  job_id: string;
  document_id: string;
  document_title: string;
  status: JobStatus;
  current_stage: string;
  progress_percent: number;
  started_at: string | null;
  created_at: string;
}

export interface ActiveDocumentJobList {
  items: ActiveDocumentJob[];
  total: number;
}

export interface DocumentUploadResponse extends DocumentMetadata {
  document_id: string;
  job_id: string;
  document_status: DocumentStatus;
  job_status: JobStatus;
  polling_url: string;
}


export interface DocumentList {
  items: DocumentMetadata[];
  total: number;
}

export interface DocumentChunk {
  id: string;
  chunk_index: number;
  text: string;
  token_count: number;
  character_count: number;
  page_start: number | null;
  page_end: number | null;
  section_title: string | null;
  source_type: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface DocumentChunkList {
  items: DocumentChunk[];
  total: number;
}

export type ChunkIndexStatus = "pending" | "embedding" | "indexed" | "failed";

export interface DocumentIndexStatus {
  document_id: string;
  total_chunks: number;
  pending_chunks: number;
  embedding_chunks: number;
  indexed_chunks: number;
  failed_chunks: number;
  embedding_model: string | null;
  embedding_dimensions: number | null;
  last_indexed_at: string | null;
  ready_for_search: boolean;
}

export interface SemanticSearchResult {
  rank: number;
  chunk_id: string;
  document_id: string;
  document_title: string;
  original_filename: string;
  chunk_index: number;
  text: string;
  section_title: string | null;
  page_start: number | null;
  page_end: number | null;
  token_count: number;
  distance: number;
  relevance_score: number;
  content_hash: string;
}

export interface SemanticSearchResponse {
  query: string;
  embedding_model: string;
  result_count: number;
  search_duration_ms: number;
  results: SemanticSearchResult[];
}

export type RetrievalStrategy =
  | "semantic"
  | "keyword"
  | "hybrid"
  | "hybrid_reranked";

export interface RetrievalResult {
  initial_rank: number;
  final_rank: number;
  chunk_id: string;
  document_id: string;
  document_title: string;
  original_filename: string;
  section_title: string | null;
  page_start: number | null;
  page_end: number | null;
  chunk_index: number;
  token_count: number;
  text: string;
  retrieval_method: string;
  semantic_distance: number | null;
  keyword_score: number | null;
  hybrid_score: number | null;
  reranker_score: number | null;
  relevance_score: number | null;
  exact_term_matches: string[];
}

export interface RetrievalResponse {
  original_query: string;
  search_query: string;
  query_rewritten: boolean;
  query_classification: string;
  strategy: RetrievalStrategy;
  evidence_status: "sufficient" | "weak" | "insufficient" | "conflicting";
  conflicting_chunk_ids: string[];
  candidate_count: number;
  result_count: number;
  duration_ms: number;
  results: RetrievalResult[];
  debug?: Record<string, unknown>;
}

export interface RetrievalComparisonResponse {
  query: string;
  comparisons: Array<{
    strategy: RetrievalStrategy;
    duration_ms: number;
    result_count: number;
    top_result_ids: string[];
  }>;
  overlap: Record<string, number>;
}

export interface ApiErrorBody {
  error?: { code?: string; message?: string };
}

export interface AnswerClaim {
  claim_id: string;
  text: string;
  citation_ids: string[];
  answer_part_id?: string | null;
}

export interface AnswerCitation {
  citation_id: string;
  chunk_id: string;
  document_id: string;
  document_title: string;
  original_filename: string;
  section_title: string | null;
  page_start: number | null;
  page_end: number | null;
  chunk_index: number;
  quoted_text: string;
  relevance_score: number | null;
  reranker_score: number | null;
  retrieval_method: string;
}

export interface GroundedAnswer {
  id: string;
  status: "answered" | "insufficient_evidence" | "conflicting_evidence";
  question: string;
  answer: string;
  claims: AnswerClaim[];
  citations: AnswerCitation[];
  evidence_status: "sufficient" | "weak" | "insufficient" | "conflicting";
  conflicting_sources: string[];
  retrieval_strategy: RetrievalStrategy;
  query_rewritten: boolean;
  search_query: string;
  prompt_version: string;
  model: string;
  provider: string;
  latency: {
    total_ms: number;
    retrieval_ms: number;
    generation_ms: number;
    validation_ms: number;
  };
  created_at: string;
  debug?: Record<string, unknown> | null;
}

export interface AnswerHistoryItem {
  id: string;
  question: string;
  answer_status: "processing" | GroundedAnswer["status"] | "failed";
  answer_text: string | null;
  evidence_status: string | null;
  model_name: string | null;
  prompt_version: string | null;
  created_at: string;
}

export interface AnswerHistoryList {
  items: AnswerHistoryItem[];
  total: number;
}

export interface UsageAnalytics {
  workspace_id: string;
  total_searches: number;
  total_documents: number;
  average_latency_ms: number;
  feedback_positive: number;
  feedback_negative: number;
  hallucinations_reported: number;
  name?: string;
  description?: string;
}

export interface SearchLogItem {
  id: string;
  query_text: string;
  latency_ms: number;
  retrieved_chunks_count: number;
  embedding_model: string;
  llm_model: string;
  answer_generated: boolean;
  created_at: string;
}

export interface SearchAnalytics {
  items: SearchLogItem[];
  total: number;
}

export interface DocumentAnalytics {
  workspace_id: string;
  searchable_documents: number;
  processing_documents: number;
  failed_documents: number;
}

export interface ModelAnalytics {
  workspace_id: string;
  default_embedding_model: string;
  default_llm_model: string;
  retrieval_strategy: string;
}

export interface AuditEvent {
  id: string;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  actor_user_id?: string | null;
  created_at: string;
}
