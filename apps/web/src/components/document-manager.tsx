"use client";

import { DragEvent, useCallback, useEffect, useRef, useState } from "react";

import { AnswerPanel } from "@/components/answer-panel";
import { ConversationPanel } from "@/components/conversation-panel";
import { EvaluationDashboard } from "@/components/evaluation-dashboard";
import { useAuth } from "@/components/auth-shell";
import { WorkspaceAccessPanel } from "@/components/workspace-access-panel";
import {
  cancelJob,
  compareRetrieval,
  getActiveJobs,
  getDocumentChunks,
  getDocuments,
  getIndexStatus,
  getWorkspaces,
  indexDocument,
  retrievalSearch,
  retryJob,
  uploadDocument,
} from "@/lib/api";
import type {
  ActiveDocumentJob,
  DocumentChunk,
  DocumentIndexStatus,
  DocumentMetadata,
  RetrievalResult,
  RetrievalStrategy,
  Workspace,
} from "@/types/documents";

const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;
const ACCEPTED = [".pdf", ".md", ".markdown", ".txt"];

function statusStyle(status: DocumentMetadata["status"]) {
  switch (status) {
    case "searchable":
    case "ready":
      return "bg-emerald-50 text-emerald-700 border-emerald-200";
    case "failed":
      return "bg-rose-50 text-rose-700 border-rose-200";
    case "queued":
    case "uploaded":
    case "processing":
      return "bg-amber-50 text-amber-700 border-amber-200";
    default:
      return "bg-slate-100 text-slate-700 border-slate-200";
  }
}

function indexStyle(status?: DocumentIndexStatus, isSearchable?: boolean) {
  if (isSearchable || status?.ready_for_search) return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (status?.failed_chunks) return "bg-rose-50 text-rose-700 border-rose-200";
  return "bg-amber-50 text-amber-700 border-amber-200";
}

export function DocumentManager() {
  const { activeMembership, can } = useAuth();
  const inputRef = useRef<HTMLInputElement>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [documents, setDocuments] = useState<DocumentMetadata[]>([]);
  const [activeJobs, setActiveJobs] = useState<Record<string, ActiveDocumentJob>>({});
  const [expanded, setExpanded] = useState<string | null>(null);
  const [chunks, setChunks] = useState<Record<string, DocumentChunk[]>>({});
  const [progress, setProgress] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [indexStatuses, setIndexStatuses] = useState<Record<string, DocumentIndexStatus>>({});
  const [query, setQuery] = useState("");
  const [searchLimit, setSearchLimit] = useState(10);
  const [selectedDocuments, setSelectedDocuments] = useState<string[]>([]);
  const [searchResults, setSearchResults] = useState<RetrievalResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [strategy, setStrategy] = useState<RetrievalStrategy>("hybrid_reranked");
  const [rewriteQuery, setRewriteQuery] = useState(false);
  const [comparisonMode, setComparisonMode] = useState(false);
  const [retrievalDetails, setRetrievalDetails] = useState<{
    classification: string;
    evidence: string;
    rewritten: boolean;
    searchQuery: string;
  } | null>(null);
  const [comparisonSummary, setComparisonSummary] = useState<string | null>(null);

  const refreshDocuments = useCallback(async (id: string) => {
    const result = await getDocuments(id);
    setDocuments(result.items);
    const statuses = await Promise.all(
      result.items.map(async (document) => {
        if (document.status !== "ready" && document.status !== "searchable") {
          return [document.id, undefined] as const;
        }
        try {
          return [document.id, await getIndexStatus(id, document.id)] as const;
        } catch {
          return [document.id, undefined] as const;
        }
      }),
    );
    setIndexStatuses(
      Object.fromEntries(
        statuses.filter((item): item is readonly [string, DocumentIndexStatus] => Boolean(item[1])),
      ),
    );
  }, []);

  const pollActiveJobs = useCallback(async (id: string) => {
    if (!id) return;
    try {
      const active = await getActiveJobs(id);
      const jobsMap = Object.fromEntries(
        active.items.map((job) => [job.document_id, job]),
      );
      setActiveJobs(jobsMap);
      if (active.items.length > 0) {
        await refreshDocuments(id);
      }
      return active.items.length;
    } catch {
      return 0;
    }
  }, [refreshDocuments]);

  // Polling Effect: Runs every 2.5s while active jobs exist
  useEffect(() => {
    if (!workspaceId) return;

    let isSubscribed = true;
    let timerId: NodeJS.Timeout | null = null;

    async function tick() {
      const activeCount = await pollActiveJobs(workspaceId);
      if (!isSubscribed) return;
      if (activeCount && activeCount > 0) {
        timerId = setTimeout(() => void tick(), 2500);
      }
    }

    void tick();

    return () => {
      isSubscribed = false;
      if (timerId) clearTimeout(timerId);
    };
  }, [workspaceId, pollActiveJobs]);

  useEffect(() => {
    getWorkspaces()
      .then((result) => {
        setWorkspaces(result.items);
        const demo =
          result.items.find(
            (workspace) => workspace.id === activeMembership?.workspace_id,
          ) ?? result.items[0];
        if (demo) {
          setWorkspaceId(demo.id);
          return refreshDocuments(demo.id);
        }
      })
      .catch((error: unknown) =>
        setMessage(error instanceof Error ? error.message : "Unable to load workspaces"),
      );
  }, [activeMembership?.workspace_id, refreshDocuments]);

  async function handleFile(file: File) {
    setMessage(null);
    const extension = `.${file.name.split(".").pop()?.toLowerCase()}`;
    if (!ACCEPTED.includes(extension)) {
      setMessage("Only PDF, Markdown, and plain-text files are supported.");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setMessage("The file exceeds the 20 MB upload limit.");
      return;
    }
    if (!workspaceId) {
      setMessage("Select a workspace before uploading.");
      return;
    }
    try {
      setProgress(0);
      const uploaded = await uploadDocument(workspaceId, file, setProgress);
      setMessage(`${uploaded.title} uploaded successfully. Processing queued.`);
      await refreshDocuments(workspaceId);
      await pollActiveJobs(workspaceId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Upload failed");
    } finally {
      setProgress(null);
    }
  }

  async function handleRetry(jobId: string) {
    try {
      setMessage("Retrying document processing...");
      await retryJob(workspaceId, jobId);
      setMessage("Processing retried successfully.");
      await refreshDocuments(workspaceId);
      await pollActiveJobs(workspaceId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Retry failed");
    }
  }

  async function handleCancel(jobId: string) {
    try {
      setMessage("Cancelling document processing...");
      await cancelJob(workspaceId, jobId);
      setMessage("Processing cancelled.");
      await refreshDocuments(workspaceId);
      await pollActiveJobs(workspaceId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Cancel failed");
    }
  }

  async function toggleChunks(document: DocumentMetadata) {
    if (expanded === document.id) {
      setExpanded(null);
      return;
    }
    setExpanded(document.id);
    if (!chunks[document.id] && (document.status === "ready" || document.status === "searchable")) {
      const result = await getDocumentChunks(workspaceId, document.id);
      setChunks((current) => ({ ...current, [document.id]: result.items }));
    }
  }

  async function runIndex(documentId: string, force: boolean) {
    try {
      setMessage(force ? "Force re-indexing document..." : "Indexing document...");
      await indexDocument(workspaceId, documentId, force);
      const current = await getIndexStatus(workspaceId, documentId);
      setIndexStatuses((statuses) => ({ ...statuses, [documentId]: current }));
      setMessage("Document is ready for semantic search.");
      await refreshDocuments(workspaceId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Indexing failed");
    }
  }

  async function runSearch() {
    if (!query.trim()) return;
    setSearching(true);
    setMessage(null);
    try {
      const response = await retrievalSearch(
        workspaceId,
        query,
        strategy,
        searchLimit,
        selectedDocuments,
        rewriteQuery,
        comparisonMode,
      );
      setSearchResults(response.results);
      setRetrievalDetails({
        classification: response.query_classification,
        evidence: response.evidence_status,
        rewritten: response.query_rewritten,
        searchQuery: response.search_query,
      });
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Search failed");
    } finally {
      setSearching(false);
    }
  }

  async function runComparison() {
    if (!query.trim()) return;
    setSearching(true);
    try {
      const response = await compareRetrieval(
        workspaceId,
        query,
        searchLimit,
        selectedDocuments,
      );
      setComparisonSummary(
        response.comparisons
          .map(
            (item) =>
              `${item.strategy}: ${item.result_count} results in ${item.duration_ms} ms`,
          )
          .join(" · "),
      );
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Comparison failed");
    } finally {
      setSearching(false);
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files[0];
    if (file) void handleFile(file);
  }

  return (
    <section className="mt-14 space-y-6" aria-label="Document management">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-2xl font-bold text-ink">Policy documents</h2>
          <p className="mt-1 text-sm text-slate-500">
            Upload PDF, Markdown, or text files. Maximum size: 20 MB.
          </p>
        </div>
        <label className="text-sm font-medium text-slate-600">
          Workspace
          <select
            className="mt-1 block rounded-lg border border-slate-300 bg-white px-3 py-2"
            value={workspaceId}
            onChange={(event) => {
              setWorkspaceId(event.target.value);
              void refreshDocuments(event.target.value);
            }}
          >
            {workspaces.map((workspace) => (
              <option key={workspace.id} value={workspace.id}>
                {workspace.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      {can("document.upload") ? (
        <div
          className={`rounded-2xl border-2 border-dashed p-8 text-center transition ${
            dragging ? "border-brand bg-blue-50" : "border-slate-300 bg-white"
          }`}
          onDragEnter={() => setDragging(true)}
          onDragLeave={() => setDragging(false)}
          onDragOver={(event) => event.preventDefault()}
          onDrop={onDrop}
        >
          <p className="font-medium text-ink">Drag and drop a policy document here</p>
          <p className="mt-1 text-sm text-slate-500">.pdf, .md, .markdown, .txt</p>
          <button
            type="button"
            className="mt-5 rounded-lg bg-brand px-5 py-2.5 font-semibold text-white"
            onClick={() => inputRef.current?.click()}
          >
            Browse files
          </button>
          <input
            ref={inputRef}
            className="hidden"
            type="file"
            accept=".pdf,.md,.markdown,.txt"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void handleFile(file);
            }}
          />
          {progress !== null && (
            <div className="mx-auto mt-5 max-w-md">
              <div className="h-2 overflow-hidden rounded-full bg-slate-200">
                <div
                  className="h-full bg-brand transition-all duration-300"
                  style={{ width: `${progress}%` }}
                />
              </div>
              <p className="mt-2 text-sm text-slate-600">
                {progress < 100 ? `Uploading ${progress}%` : "Creating processing job..."}
              </p>
            </div>
          )}
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-5 text-sm text-slate-600">
          Your {activeMembership?.role} role can read and search documents but cannot upload files.
        </div>
      )}

      {message && (
        <p role="status" className="rounded-lg bg-slate-100 px-4 py-3 text-sm text-slate-700">
          {message}
        </p>
      )}

      <div className="space-y-3">
        {documents.map((document) => {
          const activeJob = activeJobs[document.id];
          const isSearchable = document.status === "searchable";
          const isFailed = document.status === "failed" || activeJob?.status === "failed";
          const currentProgress = activeJob?.progress_percent ?? (isSearchable ? 100 : 0);

          return (
            <article key={document.id} className="rounded-xl border bg-white p-5 shadow-sm">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <button
                  className="flex-1 text-left"
                  onClick={() => void toggleChunks(document)}
                  type="button"
                >
                  <h3 className="font-semibold text-ink">{document.title}</h3>
                  <p className="mt-1 text-sm text-slate-500">
                    {document.original_filename} · {document.page_count ?? "—"} pages ·{" "}
                    {document.chunk_count} chunks ·{" "}
                    {new Date(document.created_at).toLocaleDateString()}
                  </p>
                </button>

                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full border px-3 py-1 text-xs font-semibold ${statusStyle(
                      document.status,
                    )}`}
                  >
                    Processing: {activeJob ? activeJob.status : document.status}
                  </span>
                  <span
                    className={`rounded-full border px-3 py-1 text-xs font-semibold ${indexStyle(
                      indexStatuses[document.id],
                      isSearchable,
                    )}`}
                  >
                    Search index:{" "}
                    {isSearchable || indexStatuses[document.id]?.ready_for_search
                      ? "Searchable"
                      : isFailed
                        ? "Failed"
                        : activeJob
                          ? "Processing"
                          : "Not Indexed"}
                  </span>

                  {activeJob && can("document.process") && (
                    <button
                      type="button"
                      className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                      onClick={() => void handleCancel(activeJob.job_id)}
                    >
                      Cancel Job
                    </button>
                  )}

                  {isFailed && can("document.process") && (
                    <button
                      type="button"
                      className="rounded-lg bg-brand px-3 py-1 text-xs font-semibold text-white hover:bg-brand/90"
                      onClick={() => void handleRetry(activeJob?.job_id || document.id)}
                    >
                      Retry Job
                    </button>
                  )}
                </div>
              </div>

              {/* Progress Bar for Active Processing Jobs */}
              {activeJob && (
                <div className="mt-4 space-y-1.5">
                  <div className="flex justify-between text-xs font-medium text-slate-600">
                    <span>Stage: {activeJob.current_stage}</span>
                    <span>{activeJob.progress_percent}%</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full bg-brand transition-all duration-500 ease-out"
                      style={{ width: `${currentProgress}%` }}
                    />
                  </div>
                </div>
              )}

              {/* Safe Error Display */}
              {document.error_message && (
                <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                  {document.error_message}
                </div>
              )}

              {expanded === document.id && (
                <div className="mt-5 space-y-3 border-t pt-5">
                  <div className="flex flex-wrap items-center gap-2">
                    {can("document.index") && (
                      <button
                        type="button"
                        className="rounded-lg bg-brand px-3 py-2 text-sm font-semibold text-white"
                        onClick={() => void runIndex(document.id, false)}
                      >
                        Index document
                      </button>
                    )}
                    {can("document.index") && (
                      <button
                        type="button"
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold"
                        onClick={() => void runIndex(document.id, true)}
                      >
                        Force re-index
                      </button>
                    )}
                    <button
                      type="button"
                      className="text-sm text-brand underline"
                      onClick={async () => {
                        const current = await getIndexStatus(workspaceId, document.id);
                        setIndexStatuses((statuses) => ({
                          ...statuses,
                          [document.id]: current,
                        }));
                      }}
                    >
                      Refresh index status
                    </button>
                    {(isSearchable || indexStatuses[document.id]) && (
                      <span className="text-sm text-slate-600">
                        {isSearchable || indexStatuses[document.id]?.ready_for_search
                          ? "Indexed · ready for search"
                          : `${indexStatuses[document.id]?.indexed_chunks ?? 0}/${
                              indexStatuses[document.id]?.total_chunks ?? 0
                            } indexed`}
                      </span>
                    )}
                  </div>
                  {(chunks[document.id] ?? []).map((chunk) => (
                    <div key={chunk.id} className="rounded-lg bg-canvas p-4">
                      <div className="flex flex-wrap gap-3 text-xs font-medium text-slate-500">
                        <span>Chunk {chunk.chunk_index + 1}</span>
                        <span>{chunk.section_title ?? "No section"}</span>
                        <span>
                          Page {chunk.page_start ?? "—"}
                          {chunk.page_end && chunk.page_end !== chunk.page_start
                            ? `–${chunk.page_end}`
                            : ""}
                        </span>
                        <span>{chunk.token_count} tokens</span>
                      </div>
                      <p className="mt-3 line-clamp-5 whitespace-pre-wrap text-sm text-slate-700">
                        {chunk.text}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </article>
          );
        })}
      </div>

      <section className="rounded-2xl border bg-white p-6 shadow-sm">
        <h2 className="text-2xl font-bold text-ink">Policy retrieval</h2>
        <p className="mt-1 text-sm text-slate-500">
          Compare semantic, exact keyword, hybrid, and reranked retrieval.
        </p>
        <div className="mt-5 flex flex-col gap-3 sm:flex-row">
          <input
            className="min-w-0 flex-1 rounded-lg border border-slate-300 px-4 py-3"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="How many annual leave days do employees receive?"
            onKeyDown={(event) => {
              if (event.key === "Enter") void runSearch();
            }}
          />
          <select
            className="rounded-lg border border-slate-300 px-3"
            value={searchLimit}
            onChange={(event) => setSearchLimit(Number(event.target.value))}
          >
            {[5, 10, 20].map((value) => (
              <option key={value} value={value}>
                Top {value}
              </option>
            ))}
          </select>
          <select
            className="rounded-lg border border-slate-300 px-3"
            value={strategy}
            onChange={(event) => setStrategy(event.target.value as RetrievalStrategy)}
          >
            <option value="semantic">Semantic</option>
            <option value="keyword">Keyword (BM25)</option>
            <option value="hybrid">Hybrid</option>
            <option value="hybrid_reranked">Hybrid + reranking</option>
          </select>
          <button
            type="button"
            className="rounded-lg bg-brand px-5 py-3 font-semibold text-white disabled:opacity-50"
            disabled={searching || !query.trim()}
            onClick={() => void runSearch()}
          >
            {searching ? "Searching..." : "Search"}
          </button>
        </div>
        <div className="mt-3 flex flex-wrap gap-5 text-sm text-slate-600">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={rewriteQuery}
              onChange={(event) => setRewriteQuery(event.target.checked)}
            />
            Rewrite verbose query
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={comparisonMode}
              onChange={(event) => setComparisonMode(event.target.checked)}
            />
            Developer debug details
          </label>
          <button
            type="button"
            className="text-brand underline disabled:opacity-50"
            disabled={searching || !query.trim()}
            onClick={() => void runComparison()}
          >
            Compare all strategies
          </button>
        </div>
        {comparisonSummary && (
          <p className="mt-3 rounded-lg bg-blue-50 p-3 text-sm text-blue-800">
            {comparisonSummary}
          </p>
        )}
        <div className="mt-4 flex flex-wrap gap-3">
          {documents
            .filter((document) => document.status === "ready" || document.status === "searchable")
            .map((document) => (
              <label key={document.id} className="flex items-center gap-2 text-sm text-slate-600">
                <input
                  type="checkbox"
                  checked={selectedDocuments.includes(document.id)}
                  onChange={(event) =>
                    setSelectedDocuments((current) =>
                      event.target.checked
                        ? [...current, document.id]
                        : current.filter((id) => id !== document.id),
                    )
                  }
                />
                {document.title}
              </label>
            ))}
        </div>
        <div className="mt-6 space-y-3">
          {retrievalDetails && (
            <details className="rounded-lg bg-slate-50 p-4 text-sm text-slate-600">
              <summary className="cursor-pointer font-semibold">Retrieval details</summary>
              <div className="mt-2 grid gap-1 sm:grid-cols-2">
                <span>Classification: {retrievalDetails.classification}</span>
                <span>Evidence: {retrievalDetails.evidence}</span>
                <span>Strategy: {strategy}</span>
                <span>Rewritten: {retrievalDetails.rewritten ? "yes" : "no"}</span>
                {retrievalDetails.rewritten && (
                  <span className="sm:col-span-2">Search query: {retrievalDetails.searchQuery}</span>
                )}
              </div>
            </details>
          )}
          {!searching && query && searchResults.length === 0 && (
            <p className="text-sm text-slate-500">No matching indexed chunks.</p>
          )}
          {searchResults.map((result) => (
            <article key={result.chunk_id} className="rounded-xl border border-slate-200 p-5">
              <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-slate-500">
                <span>#{result.final_rank}</span>
                {result.initial_rank !== result.final_rank && (
                  <span>Initial #{result.initial_rank}</span>
                )}
                <span>{result.document_title}</span>
                <span>{result.original_filename}</span>
                <span>{result.section_title ?? "No section"}</span>
                <span>
                  Page {result.page_start ?? "—"}
                  {result.page_end && result.page_end !== result.page_start
                    ? `–${result.page_end}`
                    : ""}
                </span>
                <span>Chunk {result.chunk_index + 1}</span>
                <span>{result.retrieval_method}</span>
                {result.relevance_score !== null && (
                  <span>{(result.relevance_score * 100).toFixed(1)} relevance</span>
                )}
                {result.reranker_score !== null && (
                  <span>Reranker {result.reranker_score.toFixed(3)}</span>
                )}
              </div>
              {result.exact_term_matches.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2">
                  {result.exact_term_matches.map((match) => (
                    <span
                      key={match}
                      className="rounded-full bg-amber-50 px-2 py-1 text-xs font-medium text-amber-700"
                    >
                      {match.replaceAll("_", " ")}
                    </span>
                  ))}
                </div>
              )}
              <p className="mt-3 whitespace-pre-wrap text-sm text-slate-700">{result.text}</p>
              <details className="mt-3 text-xs text-slate-500">
                <summary className="cursor-pointer">Scores</summary>
                <p className="mt-1">
                  Distance: {result.semantic_distance ?? "n/a"} · BM25: {result.keyword_score ?? "n/a"}{" "}
                  · Hybrid: {result.hybrid_score ?? "n/a"} · Reranker: {result.reranker_score ?? "n/a"}
                </p>
              </details>
            </article>
          ))}
        </div>
      </section>

      {can("answer.create") && (
        <AnswerPanel workspaceId={workspaceId} documents={documents} />
      )}
      {can("conversation.create") && (
        <ConversationPanel workspaceId={workspaceId} documents={documents} />
      )}
      {can("evaluation.read") && <EvaluationDashboard workspaceId={workspaceId} />}
      <WorkspaceAccessPanel workspaceId={workspaceId} />
    </section>
  );
}
