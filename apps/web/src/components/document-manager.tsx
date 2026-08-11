"use client";

import { DragEvent, useCallback, useEffect, useRef, useState } from "react";

import { AnswerPanel } from "@/components/answer-panel";
import { ConversationPanel } from "@/components/conversation-panel";
import { EvaluationDashboard } from "@/components/evaluation-dashboard";
import { useAuth } from "@/components/auth-shell";
import { WorkspaceAccessPanel } from "@/components/workspace-access-panel";
import { AnalyticsDashboard } from "@/components/analytics-dashboard";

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
  deleteDocument,
  getDocumentDownloadUrl,
  renameDocument,
} from "@/lib/api";

import type {
  ActiveDocumentJob,
  DocumentChunk,
  DocumentIndexStatus,
  DocumentMetadata,
  DocumentSortBy,
  RetrievalResult,
  RetrievalStrategy,
  SortOrder,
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

function formatBytes(bytes?: number): string {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function Highlight({ text, query }: { text: string; query: string }) {
  if (!text) return null;
  if (!query || !query.trim()) return <>{text}</>;

  const terms = query
    .toLowerCase()
    .split(/\s+/)
    .filter((t) => t.length > 2);

  if (terms.length === 0) return <>{text}</>;

  const escapedTerms = terms.map((t) =>
    t.replace(/[-\/\\^$*+?.()|[\]{}]/g, "\\$&")
  );
  const regex = new RegExp(`(${escapedTerms.join("|")})`, "gi");
  const parts = text.split(regex);

  return (
    <>
      {parts.map((part, index) => {
        const isMatch = terms.some((term) => part.toLowerCase() === term);
        return isMatch ? (
          <mark
            key={index}
            className="bg-amber-100 text-amber-900 font-medium rounded px-0.5"
          >
            {part}
          </mark>
        ) : (
          part
        );
      })}
    </>
  );
}

export function DocumentManager() {
  const { activeMembership, can } = useAuth();
  const inputRef = useRef<HTMLInputElement>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [documents, setDocuments] = useState<DocumentMetadata[]>([]);
  const [totalDocuments, setTotalDocuments] = useState(0);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [activeJobs, setActiveJobs] = useState<Record<string, ActiveDocumentJob>>({});
  const [expanded, setExpanded] = useState<string | null>(null);
  const [chunks, setChunks] = useState<Record<string, DocumentChunk[]>>({});
  const [progress, setProgress] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [indexStatuses, setIndexStatuses] = useState<Record<string, DocumentIndexStatus>>({});

  // Search, Filter, Sort, Pagination State
  const [docSearch, setDocSearch] = useState("");
  const [docStatusFilter, setDocStatusFilter] = useState("all");
  const [docSortBy, setDocSortBy] = useState<DocumentSortBy>("created_at");
  const [docOrder, setDocOrder] = useState<SortOrder>("desc");
  const [docPage, setDocPage] = useState(1);
  const docLimit = 10;

  // Modal States
  const [renamingDoc, setRenamingDoc] = useState<DocumentMetadata | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [deletingDoc, setDeletingDoc] = useState<DocumentMetadata | null>(null);
  const [viewingMetadataDoc, setViewingMetadataDoc] = useState<DocumentMetadata | null>(null);

  // Recent Searches, Suggestions, Pagination and Abort Controller State
  const [recentSearches, setRecentSearches] = useState<string[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [activeSuggestionIndex, setActiveSuggestionIndex] = useState(-1);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searchPage, setSearchPage] = useState(1);
  const [lastQueried, setLastQueried] = useState("");
  const searchPageLimit = 5;

  const abortControllerRef = useRef<AbortController | null>(null);

  // Search section state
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

  const filteredSuggestions = recentSearches.filter((item) =>
    item.toLowerCase().includes(query.toLowerCase())
  );

  const totalSearchPages = Math.ceil(searchResults.length / searchPageLimit);

  const refreshDocuments = useCallback(
    async (
      id: string,
      overrideParams?: {
        search?: string;
        status?: string;
        sortBy?: DocumentSortBy;
        order?: SortOrder;
        page?: number;
        limit?: number;
      },
    ) => {
      if (!id) return;
      setLoadingDocs(true);
      try {
        const search = overrideParams?.search ?? docSearch;
        const status = overrideParams?.status ?? docStatusFilter;
        const sortBy = overrideParams?.sortBy ?? docSortBy;
        const order = overrideParams?.order ?? docOrder;
        const page = overrideParams?.page ?? docPage;
        const limit = overrideParams?.limit ?? docLimit;
        const offset = (page - 1) * limit;

        const result = await getDocuments(id, {
          search: search.trim() || undefined,
          status: status !== "all" ? status : undefined,
          sortBy,
          order,
          limit,
          offset,
        });

        setDocuments(result.items);
        setTotalDocuments(result.total);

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
            statuses.filter(
              (item): item is readonly [string, DocumentIndexStatus] => Boolean(item[1]),
            ),
          ),
        );
      } catch (err) {
        setMessage(err instanceof Error ? err.message : "Unable to load documents");
      } finally {
        setLoadingDocs(false);
      }
    },
    [docSearch, docStatusFilter, docSortBy, docOrder, docPage],
  );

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
          return refreshDocuments(demo.id, { page: 1 });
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
      await refreshDocuments(workspaceId, { page: 1 });
      setDocPage(1);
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

  async function handleRenameSubmit() {
    if (!renamingDoc || !renameTitle.trim() || !workspaceId) return;
    try {
      setMessage(`Renaming document...`);
      await renameDocument(workspaceId, renamingDoc.id, renameTitle.trim());
      setMessage(`Document renamed to "${renameTitle.trim()}" successfully.`);
      setRenamingDoc(null);
      setRenameTitle("");
      await refreshDocuments(workspaceId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Rename failed");
    }
  }

  async function handleDeleteConfirm() {
    if (!deletingDoc || !workspaceId) return;
    try {
      setMessage(`Deleting "${deletingDoc.title}"...`);
      await deleteDocument(workspaceId, deletingDoc.id);
      setMessage(`Document "${deletingDoc.title}" deleted.`);
      setDeletingDoc(null);
      await refreshDocuments(workspaceId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Delete failed");
    }
  }

  async function handleDownload(doc: DocumentMetadata) {
    if (!workspaceId) return;
    try {
      const url = getDocumentDownloadUrl(workspaceId, doc.id);
      const token = typeof window === "undefined" ? null : window.sessionStorage.getItem("policylens.dev.access-token");
      const response = await globalThis.fetch(url, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!response.ok) {
        throw new Error(`Download failed with status ${response.status}`);
      }
      const blob = await response.blob();
      const blobUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = doc.original_filename || `${doc.title}.txt`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(blobUrl);
      setMessage(`Downloaded "${doc.original_filename}".`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Download failed");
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

  // Load recent searches on mount
  useEffect(() => {
    if (typeof window !== "undefined") {
      const saved = localStorage.getItem("policylens.recent-searches");
      if (saved) {
        try {
          setRecentSearches(JSON.parse(saved));
        } catch {
          // ignore
        }
      }
    }
  }, []);

  const saveRecentSearch = useCallback((q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setRecentSearches((prev) => {
      const filtered = prev.filter((item) => item.toLowerCase() !== trimmed.toLowerCase());
      const next = [trimmed, ...filtered].slice(0, 10);
      localStorage.setItem("policylens.recent-searches", JSON.stringify(next));
      return next;
    });
  }, []);

  const clearRecentSearches = useCallback(() => {
    setRecentSearches([]);
    localStorage.removeItem("policylens.recent-searches");
  }, []);

  const runSearch = useCallback(async (overrideQuery?: string) => {
    const q = (overrideQuery !== undefined ? overrideQuery : query).trim();
    if (!q) return;

    setSearching(true);
    setSearchError(null);
    setSearchResults([]);
    setComparisonSummary(null);
    setSearchPage(1);

    // Cancel previous request to avoid race conditions
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const response = await retrievalSearch(
        workspaceId,
        q,
        strategy,
        searchLimit,
        selectedDocuments,
        rewriteQuery,
        comparisonMode,
        controller.signal,
      );
      setSearchResults(response.results);
      setRetrievalDetails({
        classification: response.query_classification,
        evidence: response.evidence_status,
        rewritten: response.query_rewritten,
        searchQuery: response.search_query,
      });
      setLastQueried(q);
      saveRecentSearch(q);
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        return;
      }
      setSearchError(error instanceof Error ? error.message : "Search failed");
    } finally {
      if (abortControllerRef.current === controller) {
        setSearching(false);
      }
    }
  }, [workspaceId, query, strategy, searchLimit, selectedDocuments, rewriteQuery, comparisonMode, saveRecentSearch]);

  const runComparison = useCallback(async () => {
    const q = query.trim();
    if (!q) return;

    setSearching(true);
    setSearchError(null);
    setSearchResults([]);
    setComparisonSummary(null);
    setSearchPage(1);

    // Cancel previous request to avoid race conditions
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const response = await compareRetrieval(
        workspaceId,
        q,
        searchLimit,
        selectedDocuments,
        controller.signal,
      );
      setComparisonSummary(
        response.comparisons
          .map(
            (item) =>
              `${item.strategy}: ${item.result_count} results in ${item.duration_ms} ms`,
          )
          .join(" · "),
      );
      setLastQueried(q);
      saveRecentSearch(q);
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        return;
      }
      setSearchError(error instanceof Error ? error.message : "Comparison failed");
    } finally {
      if (abortControllerRef.current === controller) {
        setSearching(false);
      }
    }
  }, [workspaceId, query, searchLimit, selectedDocuments, saveRecentSearch]);

  // typing debounce effect
  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed || trimmed === lastQueried) return;

    const timer = setTimeout(() => {
      void runSearch(query);
    }, 300);

    return () => clearTimeout(timer);
  }, [query, lastQueried, runSearch]);

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files[0];
    if (file) void handleFile(file);
  }

  const totalPages = Math.max(1, Math.ceil(totalDocuments / docLimit));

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
              setDocPage(1);
              void refreshDocuments(event.target.value, { page: 1 });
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

      {/* Filter, Search, Sort & Controls Bar */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
          <input
            type="text"
            className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            placeholder="Filter by title or filename..."
            value={docSearch}
            onChange={(event) => {
              const val = event.target.value;
              setDocSearch(val);
              setDocPage(1);
              void refreshDocuments(workspaceId, { search: val, page: 1 });
            }}
          />
          <select
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            aria-label="Filter documents by status"
            value={docStatusFilter}
            onChange={(event) => {
              const val = event.target.value;
              setDocStatusFilter(val);
              setDocPage(1);
              void refreshDocuments(workspaceId, { status: val, page: 1 });
            }}
          >
            <option value="all">All Statuses</option>
            <option value="ready">Ready</option>
            <option value="searchable">Searchable</option>
            <option value="processing">Processing</option>
            <option value="queued">Queued</option>
            <option value="failed">Failed</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
            Sort by:
            <select
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
              value={docSortBy}
              onChange={(event) => {
                const val = event.target.value as DocumentSortBy;
                setDocSortBy(val);
                void refreshDocuments(workspaceId, { sortBy: val });
              }}
            >
              <option value="created_at">Date Created</option>
              <option value="title">Title</option>
              <option value="file_size_bytes">File Size</option>
              <option value="status">Status</option>
            </select>
          </label>

          <button
            type="button"
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            onClick={() => {
              const newOrder = docOrder === "asc" ? "desc" : "asc";
              setDocOrder(newOrder);
              void refreshDocuments(workspaceId, { order: newOrder });
            }}
          >
            {docOrder === "asc" ? "↑ Ascending" : "↓ Descending"}
          </button>

          {(docSearch || docStatusFilter !== "all") && (
            <button
              type="button"
              className="text-xs font-semibold text-brand underline"
              onClick={() => {
                setDocSearch("");
                setDocStatusFilter("all");
                setDocPage(1);
                void refreshDocuments(workspaceId, { search: "", status: "all", page: 1 });
              }}
            >
              Reset filters
            </button>
          )}
        </div>
      </div>

      {/* Document Cards List */}
      <div className="space-y-3">
        {loadingDocs ? (
          <div className="rounded-xl border bg-white p-8 text-center text-slate-500">
            Loading documents...
          </div>
        ) : documents.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center">
            <h3 className="text-lg font-semibold text-ink">No policy documents found</h3>
            <p className="mt-1 text-sm text-slate-500">
              {docSearch || docStatusFilter !== "all"
                ? "Try clearing your search or status filters."
                : "Upload a document to get started."}
            </p>
          </div>
        ) : (
          documents.map((document) => {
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
                      {formatBytes(document.file_size_bytes)} ·{" "}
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

                    {/* Action buttons */}
                    <button
                      type="button"
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      onClick={() => setViewingMetadataDoc(document)}
                    >
                      View Metadata
                    </button>

                    <button
                      type="button"
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      onClick={() => void handleDownload(document)}
                    >
                      Download
                    </button>

                    {can("document.update") && (
                      <button
                        type="button"
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                        onClick={() => {
                          setRenamingDoc(document);
                          setRenameTitle(document.title);
                        }}
                      >
                        Rename
                      </button>
                    )}

                    {can("document.delete") && (
                      <button
                        type="button"
                        className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                        onClick={() => setDeletingDoc(document)}
                      >
                        Delete
                      </button>
                    )}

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
          })
        )}
      </div>

      {/* Pagination Bar */}
      {totalDocuments > 0 && (
        <div className="flex flex-col items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row">
          <p className="text-sm text-slate-600">
            Showing {(docPage - 1) * docLimit + 1} to{" "}
            {Math.min(docPage * docLimit, totalDocuments)} of {totalDocuments} documents
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={docPage <= 1 || loadingDocs}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 disabled:opacity-50"
              onClick={() => {
                const nextP = docPage - 1;
                setDocPage(nextP);
                void refreshDocuments(workspaceId, { page: nextP });
              }}
            >
              Previous
            </button>
            <span className="text-sm font-semibold text-ink">
              Page {docPage} of {totalPages}
            </span>
            <button
              type="button"
              disabled={docPage >= totalPages || loadingDocs}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 disabled:opacity-50"
              onClick={() => {
                const nextP = docPage + 1;
                setDocPage(nextP);
                void refreshDocuments(workspaceId, { page: nextP });
              }}
            >
              Next
            </button>
          </div>
        </div>
      )}

      {/* Rename Document Modal */}
      {renamingDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-bold text-ink">Rename document</h3>
            <p className="mt-1 text-sm text-slate-500">
              Enter a new title for <span className="font-semibold">{renamingDoc.original_filename}</span>.
            </p>
            <input
              type="text"
              className="mt-4 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              value={renameTitle}
              onChange={(e) => setRenameTitle(e.target.value)}
              placeholder="Document title"
              autoFocus
            />
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                onClick={() => setRenamingDoc(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand/90 disabled:opacity-50"
                disabled={!renameTitle.trim()}
                onClick={() => void handleRenameSubmit()}
              >
                Save title
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete Document Modal */}
      {deletingDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-bold text-rose-700">Delete document</h3>
            <p className="mt-2 text-sm text-slate-600">
              Are you sure you want to delete <span className="font-semibold text-ink">{deletingDoc.title}</span>? This action will soft-delete the document and remove its chunks from search indexing.
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                onClick={() => setDeletingDoc(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-700"
                onClick={() => void handleDeleteConfirm()}
              >
                Confirm delete
              </button>
            </div>
          </div>
        </div>
      )}

      {/* View Metadata Modal */}
      {viewingMetadataDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="text-lg font-bold text-ink">Document metadata</h3>
              <button
                type="button"
                className="text-slate-400 hover:text-slate-600"
                onClick={() => setViewingMetadataDoc(null)}
              >
                ✕
              </button>
            </div>
            <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-xs sm:text-sm">
              <div>
                <dt className="font-semibold text-slate-500">Document ID</dt>
                <dd className="font-mono text-slate-700 break-all">{viewingMetadataDoc.id}</dd>
              </div>
              <div>
                <dt className="font-semibold text-slate-500">Title</dt>
                <dd className="text-slate-700">{viewingMetadataDoc.title}</dd>
              </div>
              <div>
                <dt className="font-semibold text-slate-500">Original Filename</dt>
                <dd className="text-slate-700">{viewingMetadataDoc.original_filename}</dd>
              </div>
              <div>
                <dt className="font-semibold text-slate-500">Status</dt>
                <dd className="text-slate-700 uppercase font-semibold">{viewingMetadataDoc.status}</dd>
              </div>
              <div>
                <dt className="font-semibold text-slate-500">File Extension / MIME</dt>
                <dd className="text-slate-700">{viewingMetadataDoc.file_extension ?? "—"} ({viewingMetadataDoc.mime_type ?? "unknown"})</dd>
              </div>
              <div>
                <dt className="font-semibold text-slate-500">File Size</dt>
                <dd className="text-slate-700">{formatBytes(viewingMetadataDoc.file_size_bytes)}</dd>
              </div>
              <div>
                <dt className="font-semibold text-slate-500">Page / Chunk Count</dt>
                <dd className="text-slate-700">{viewingMetadataDoc.page_count ?? "—"} pages · {viewingMetadataDoc.chunk_count} chunks</dd>
              </div>
              <div>
                <dt className="font-semibold text-slate-500">Uploaded Date</dt>
                <dd className="text-slate-700">{new Date(viewingMetadataDoc.created_at).toLocaleString()}</dd>
              </div>
              <div className="col-span-2">
                <dt className="font-semibold text-slate-500">Checksum (SHA256)</dt>
                <dd className="font-mono text-slate-700 break-all">{viewingMetadataDoc.checksum ?? "—"}</dd>
              </div>
              <div className="col-span-2">
                <dt className="font-semibold text-slate-500">Storage Path</dt>
                <dd className="font-mono text-slate-700 break-all">{viewingMetadataDoc.storage_path ?? "—"}</dd>
              </div>
              {viewingMetadataDoc.error_message && (
                <div className="col-span-2 rounded-lg bg-rose-50 p-2.5 text-rose-800">
                  <dt className="font-semibold">Processing Error</dt>
                  <dd className="mt-1">{viewingMetadataDoc.error_message}</dd>
                </div>
              )}
            </dl>
            <div className="mt-6 flex justify-end">
              <button
                type="button"
                className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white"
                onClick={() => setViewingMetadataDoc(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      <section className="rounded-2xl border bg-white p-6 shadow-sm">
        <h2 className="text-2xl font-bold text-ink">Policy retrieval</h2>
        <p className="mt-1 text-sm text-slate-500">
          Compare semantic, exact keyword, hybrid, and reranked retrieval.
        </p>

        {/* Query Input with Autocomplete Suggestions Dropdown */}
        <div className="mt-5 flex flex-col gap-3 sm:flex-row relative">
          <div className="relative flex-1">
            <input
              type="text"
              role="combobox"
              className="w-full rounded-lg border border-slate-300 px-4 py-3 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20 transition-all"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setShowSuggestions(true);
                setActiveSuggestionIndex(-1);
              }}
              onFocus={() => setShowSuggestions(true)}
              onBlur={() => {
                // Delay to allow clicking on option list
                setTimeout(() => setShowSuggestions(false), 250);
              }}
              onKeyDown={(event) => {
                if (event.key === "ArrowDown") {
                  event.preventDefault();
                  setShowSuggestions(true);
                  setActiveSuggestionIndex((prev) =>
                    prev < filteredSuggestions.length - 1 ? prev + 1 : prev
                  );
                } else if (event.key === "ArrowUp") {
                  event.preventDefault();
                  setActiveSuggestionIndex((prev) => (prev > 0 ? prev - 1 : -1));
                } else if (event.key === "Enter") {
                  event.preventDefault();
                  if (activeSuggestionIndex >= 0 && activeSuggestionIndex < filteredSuggestions.length) {
                    const selected = filteredSuggestions[activeSuggestionIndex];
                    setQuery(selected);
                    setShowSuggestions(false);
                    void runSearch(selected);
                  } else {
                    setShowSuggestions(false);
                    void runSearch();
                  }
                } else if (event.key === "Escape") {
                  setShowSuggestions(false);
                  setActiveSuggestionIndex(-1);
                }
              }}
              placeholder="How many annual leave days do employees receive?"
              aria-autocomplete="list"
              aria-controls="recent-searches-dropdown"
              aria-expanded={showSuggestions && filteredSuggestions.length > 0}
            />

            {/* Suggestions Dropdown */}
            {showSuggestions && filteredSuggestions.length > 0 && (
              <ul
                id="recent-searches-dropdown"
                role="listbox"
                aria-label="Recent searches history list"
                className="absolute left-0 right-0 top-full z-20 mt-1 max-h-60 overflow-y-auto rounded-lg border border-slate-200 bg-white p-2 shadow-lg"
              >
                <li className="px-3 py-1.5 text-xs font-semibold text-slate-400">
                  Recent Searches
                </li>
                {filteredSuggestions.map((item, index) => (
                  <li
                    key={item}
                    role="option"
                    id={`suggestion-option-${index}`}
                    aria-selected={index === activeSuggestionIndex}
                    className={`cursor-pointer rounded-md px-3 py-2 text-sm transition-colors ${
                      index === activeSuggestionIndex
                        ? "bg-brand text-white"
                        : "text-slate-700 hover:bg-slate-50"
                    }`}
                    onMouseDown={() => {
                      setQuery(item);
                      setShowSuggestions(false);
                      void runSearch(item);
                    }}
                  >
                    {item}
                  </li>
                ))}
                <li className="border-t mt-1 pt-1.5 flex justify-end">
                  <button
                    type="button"
                    className="px-3 py-1 text-xs font-semibold text-rose-600 hover:bg-rose-50 rounded-md transition-colors"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      clearRecentSearches();
                    }}
                  >
                    Clear history
                  </button>
                </li>
              </ul>
            )}
          </div>

          <select
            className="rounded-lg border border-slate-300 px-3 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20 transition-all bg-white"
            value={searchLimit}
            onChange={(event) => {
              setSearchLimit(Number(event.target.value));
              setSearchPage(1);
            }}
          >
            {[5, 10, 20].map((value) => (
              <option key={value} value={value}>
                Top {value}
              </option>
            ))}
          </select>

          <select
            className="rounded-lg border border-slate-300 px-3 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20 transition-all bg-white"
            value={strategy}
            onChange={(event) => {
              setStrategy(event.target.value as RetrievalStrategy);
              setSearchPage(1);
            }}
          >
            <option value="semantic">Semantic</option>
            <option value="keyword">Keyword (BM25)</option>
            <option value="hybrid">Hybrid</option>
            <option value="hybrid_reranked">Hybrid + reranking</option>
          </select>

          <button
            type="button"
            className="rounded-lg bg-brand px-5 py-3 font-semibold text-white disabled:opacity-50 hover:bg-brand/90 focus:outline-none focus:ring-2 focus:ring-brand/40 transition-all"
            disabled={searching || !query.trim()}
            onClick={() => void runSearch()}
          >
            {searching ? "Searching..." : "Search"}
          </button>
        </div>

        <div className="mt-3 flex flex-wrap gap-5 text-sm text-slate-600">
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              className="rounded text-brand focus:ring-brand"
              checked={rewriteQuery}
              onChange={(event) => setRewriteQuery(event.target.checked)}
            />
            Rewrite verbose query
          </label>
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              className="rounded text-brand focus:ring-brand"
              checked={comparisonMode}
              onChange={(event) => setComparisonMode(event.target.checked)}
            />
            Developer debug details
          </label>
          <button
            type="button"
            className="text-brand underline disabled:opacity-50 font-semibold"
            disabled={searching || !query.trim()}
            onClick={() => void runComparison()}
          >
            Compare all strategies
          </button>
          {recentSearches.length > 0 && (
            <button
              type="button"
              className="text-slate-500 hover:text-slate-700 underline text-xs ml-auto"
              onClick={clearRecentSearches}
            >
              Clear recent searches ({recentSearches.length})
            </button>
          )}
        </div>

        {/* Recent Search Pills / Chips */}
        {recentSearches.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-slate-400">Recents:</span>
            {recentSearches.map((item) => (
              <button
                key={item}
                type="button"
                className="rounded-full bg-slate-100 hover:bg-slate-200 px-3 py-1 text-xs font-medium text-slate-700 transition-colors"
                onClick={() => {
                  setQuery(item);
                  void runSearch(item);
                }}
              >
                {item}
              </button>
            ))}
          </div>
        )}

        {comparisonSummary && (
          <p className="mt-3 rounded-lg bg-blue-50 p-3 text-sm text-blue-800">
            {comparisonSummary}
          </p>
        )}

        <div className="mt-4 flex flex-wrap gap-3">
          {documents
            .filter((document) => document.status === "ready" || document.status === "searchable")
            .map((document) => (
              <label key={document.id} className="flex items-center gap-2 text-sm text-slate-600 cursor-pointer select-none">
                <input
                  type="checkbox"
                  className="rounded text-brand focus:ring-brand"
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

        {/* Error Display with Retry Button */}
        {searchError && (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800">
            <p className="font-semibold">Search failed</p>
            <p className="mt-1 text-rose-700">{searchError}</p>
            <button
              type="button"
              className="mt-3 rounded-lg bg-rose-600 px-4 py-2 font-semibold text-white hover:bg-rose-700 transition-all text-xs"
              onClick={() => void runSearch()}
            >
              Retry search
            </button>
          </div>
        )}

        <div className="mt-6 space-y-3">
          {retrievalDetails && (
            <details className="rounded-lg bg-slate-50 p-4 text-sm text-slate-600">
              <summary className="cursor-pointer font-semibold select-none">Retrieval details</summary>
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

          {/* Skeleton Loaders for Searching State */}
          {searching && (
            <div className="space-y-3" aria-live="polite" aria-busy="true">
              {[1, 2, 3].map((val) => (
                <div key={val} className="rounded-xl border border-slate-200 p-5 space-y-3 animate-pulse bg-white">
                  <div className="h-4 bg-slate-200 rounded w-1/4" />
                  <div className="h-3 bg-slate-100 rounded w-full" />
                  <div className="h-3 bg-slate-100 rounded w-5/6" />
                </div>
              ))}
            </div>
          )}

          {/* Better Empty States */}
          {!searching && query && searchResults.length === 0 && !searchError && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-8 text-center">
              <h3 className="text-lg font-bold text-ink">No matching documents found</h3>
              <p className="mt-2 text-sm text-slate-500">Suggestions:</p>
              <ul className="mt-2 inline-block text-left text-sm text-slate-600 space-y-1">
                <li>• Try different keywords</li>
                <li>• Remove filters or selected documents</li>
                <li>• Check spelling</li>
              </ul>
            </div>
          )}

          {/* Paginated Search Results */}
          {!searching && searchResults.length > 0 && (
            <>
              {searchResults
                .slice((searchPage - 1) * searchPageLimit, searchPage * searchPageLimit)
                .map((result) => (
                  <article key={result.chunk_id} className="rounded-xl border border-slate-200 p-5 bg-white shadow-sm hover:shadow-md transition-shadow">
                    <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-slate-500">
                      <span>#{result.final_rank}</span>
                      {result.initial_rank !== result.final_rank && (
                        <span>Initial #{result.initial_rank}</span>
                      )}
                      <span>
                        <Highlight text={result.document_title} query={query} />
                      </span>
                      <span>
                        (<Highlight text={result.original_filename} query={query} />)
                      </span>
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
                    <p className="mt-3 whitespace-pre-wrap text-sm text-slate-700 leading-relaxed">
                      <Highlight text={result.text} query={query} />
                    </p>
                    <details className="mt-3 text-xs text-slate-500">
                      <summary className="cursor-pointer font-semibold select-none">Scores</summary>
                      <p className="mt-1">
                        Distance: {result.semantic_distance ?? "n/a"} · BM25: {result.keyword_score ?? "n/a"}{" "}
                        · Hybrid: {result.hybrid_score ?? "n/a"} · Reranker: {result.reranker_score ?? "n/a"}
                      </p>
                    </details>
                  </article>
                ))}

              {/* Search Results Pagination Controls */}
              {searchResults.length > searchPageLimit && (
                <div className="flex flex-col items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row mt-4">
                  <p className="text-sm text-slate-600">
                    Showing {((searchPage - 1) * searchPageLimit) + 1} to{" "}
                    {Math.min(searchPage * searchPageLimit, searchResults.length)} of {searchResults.length} results
                  </p>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={searchPage <= 1}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 disabled:opacity-50 transition-colors hover:bg-slate-50"
                      onClick={() => setSearchPage((p) => p - 1)}
                    >
                      Previous
                    </button>
                    <span className="text-sm font-semibold text-ink">
                      Page {searchPage} of {totalSearchPages}
                    </span>
                    <button
                      type="button"
                      disabled={searchPage >= totalSearchPages}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 disabled:opacity-50 transition-colors hover:bg-slate-50"
                      onClick={() => setSearchPage((p) => p + 1)}
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </section>

      {can("answer.create") && (
        <AnswerPanel workspaceId={workspaceId} documents={documents} />
      )}
      {can("conversation.create") && (
        <ConversationPanel workspaceId={workspaceId} documents={documents} />
      )}
      {can("evaluation.read") && <EvaluationDashboard workspaceId={workspaceId} />}
      {can("workspace.read") && (
        <AnalyticsDashboard workspaceId={workspaceId} documents={documents} />
      )}
      <WorkspaceAccessPanel workspaceId={workspaceId} />
    </section>
  );
}
