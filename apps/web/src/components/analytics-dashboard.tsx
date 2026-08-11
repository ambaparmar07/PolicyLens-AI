"use client";

import { useEffect, useMemo, useState } from "react";
import {
  getWorkspaceUsageAnalytics,
  getWorkspaceSearchAnalytics,
  getWorkspaceDocumentAnalytics,
  getWorkspaceModelAnalytics,
  getWorkspaceAuditEvents,
  updateWorkspace,
  API_BASE_URL,
} from "@/lib/api";
import type { DocumentMetadata } from "@/types/documents";

interface UsageAnalytics {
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

interface SearchLogItem {
  id: string;
  query_text: string;
  latency_ms: number;
  retrieved_chunks_count: number;
  embedding_model: string;
  llm_model: string;
  answer_generated: boolean;
  created_at: string;
}

interface SearchAnalytics {
  items: SearchLogItem[];
  total: number;
}

interface DocumentAnalytics {
  workspace_id: string;
  searchable_documents: number;
  processing_documents: number;
  failed_documents: number;
}

interface ModelAnalytics {
  workspace_id: string;
  default_embedding_model: string;
  default_llm_model: string;
  retrieval_strategy: string;
}

interface AuditEvent {
  id: string;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  actor_user_id?: string | null;
  created_at: string;
}

interface AnalyticsDashboardProps {
  workspaceId: string;
  documents: DocumentMetadata[];
}

export function AnalyticsDashboard({ workspaceId, documents }: AnalyticsDashboardProps) {
  const [usage, setUsage] = useState<UsageAnalytics | null>(null);
  const [searches, setSearches] = useState<SearchAnalytics | null>(null);
  const [docAnalytics, setDocAnalytics] = useState<DocumentAnalytics | null>(null);
  const [modelConfig, setModelConfig] = useState<ModelAnalytics | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Settings State
  const [workspaceName, setWorkspaceName] = useState("");
  const [workspaceDesc, setWorkspaceDesc] = useState("");
  const [searchMode, setSearchMode] = useState("hybrid_reranked");
  const [aiModel, setAiModel] = useState("gpt-4o");
  const [maxChunks, setMaxChunks] = useState(10);
  const [theme, setTheme] = useState("light");
  const [settingsStatus, setSettingsStatus] = useState("");

  const formatBytes = (bytes?: number): string => {
    if (!bytes) return "0 B";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  // Memoized stats calculation for UI Cards
  const stats = useMemo(() => {
    const totalDocs = documents.length;
    const searchableDocs = documents.filter((d) => d.status === "ready" || d.status === "searchable").length;
    const processingDocs = documents.filter((d) => d.status === "processing").length;
    const failedDocs = documents.filter((d) => d.status === "failed").length;
    const totalStorageBytes = documents.reduce((sum, d) => sum + (d.file_size_bytes || 0), 0);

    return {
      totalDocs,
      searchableDocs,
      processingDocs,
      failedDocs,
      totalStorage: formatBytes(totalStorageBytes),
    };
  }, [documents]);

  // Derived backend-driven document stats using docAnalytics state
  const derivedStats = useMemo(() => {
    if (!docAnalytics) {
      return {
        total: stats.totalDocs,
        searchable: stats.searchableDocs,
        processing: stats.processingDocs,
        failed: stats.failedDocs,
      };
    }
    const searchable = docAnalytics.searchable_documents;
    const processing = docAnalytics.processing_documents;
    const failed = docAnalytics.failed_documents;
    return {
      total: searchable + processing + failed || stats.totalDocs,
      searchable,
      processing,
      failed,
    };
  }, [docAnalytics, stats]);

  useEffect(() => {
    if (!workspaceId) return;
    setLoading(true);
    setError(null);
    let active = true;

    const fetchData = async () => {
      try {
        const [uRes, sRes, dRes, mRes, aRes] = await Promise.all([
          getWorkspaceUsageAnalytics(workspaceId),
          getWorkspaceSearchAnalytics(workspaceId, 50),
          getWorkspaceDocumentAnalytics(workspaceId),
          getWorkspaceModelAnalytics(workspaceId),
          getWorkspaceAuditEvents(workspaceId, 100),
        ]);
        if (!active) return;
        setUsage(uRes);
        setSearches(sRes);
        setDocAnalytics(dRes);
        setModelConfig(mRes);
        setAuditEvents(aRes);
        
        // Seed settings
        setWorkspaceName(uRes.name || `Workspace ${workspaceId.slice(0, 4)}`);
        setWorkspaceDesc(uRes.description || "Grounded document retrieval workspace.");
      } catch {
        if (active) {
          setError("Failed to fetch workspace analytics or audit log details.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };

    void fetchData();
    return () => {
      active = false;
    };
  }, [workspaceId]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSettingsStatus("Saving workspace settings...");
    try {
      await updateWorkspace(workspaceId, {
        name: workspaceName,
        description: workspaceDesc,
      });
      setSettingsStatus("Settings saved successfully.");
      setTimeout(() => setSettingsStatus(""), 3000);
    } catch {
      setSettingsStatus("Failed to update workspace details.");
    }
  };

  const handleExportData = (format: "csv" | "json") => {
    const url = `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/export/audit-logs?format=${format}`;
    const token = typeof window === "undefined" ? null : window.sessionStorage.getItem("policylens.dev.access-token");
    
    // Trigger download
    fetch(url, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((res) => res.blob())
      .then((blob) => {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = `workspace_audit_logs_${workspaceId}.${format}`;
        document.body.appendChild(link);
        link.click();
        link.remove();
      })
      .catch(() => alert("Export failed."));
  };

  if (loading) {
    return (
      <section className="mt-8 rounded-2xl border bg-white p-6 shadow-sm animate-pulse space-y-6">
        <div className="h-6 bg-slate-200 rounded w-1/4" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((v) => (
            <div key={v} className="h-20 bg-slate-100 rounded-xl" />
          ))}
        </div>
        <div className="h-40 bg-slate-100 rounded-xl" />
      </section>
    );
  }

  if (error) {
    return (
      <section className="mt-8 rounded-2xl border border-rose-200 bg-rose-50 p-6 text-center text-rose-800">
        <p className="font-bold">Error loading analytics</p>
        <p className="text-sm mt-1">{error}</p>
        <button
          type="button"
          onClick={() => {
            setLoading(true);
            setError(null);
            // Trigger refresh by updating theme state
            setTheme((prev) => (prev === "light" ? "light" : "light"));
          }}
          className="mt-4 rounded-lg bg-rose-600 px-4 py-2 font-semibold text-white hover:bg-rose-700 text-xs transition-colors"
        >
          Retry Load
        </button>
      </section>
    );
  }

  return (
    <section className="mt-8 space-y-6" aria-label="Analytics & Admin Dashboard">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b pb-4">
        <div>
          <span className="text-xs font-semibold text-brand uppercase tracking-wider">WORKSPACE METRICS</span>
          <h2 className="text-2xl font-bold text-ink mt-0.5">Admin & usage analytics</h2>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-700 transition-colors"
            onClick={() => handleExportData("csv")}
          >
            📊 Export CSV Logs
          </button>
          <button
            type="button"
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-700 transition-colors"
            onClick={() => handleExportData("json")}
          >
            📄 Export JSON Logs
          </button>
        </div>
      </div>

      {/* OVERVIEW STATS CARDS */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-transform hover:-translate-y-0.5 duration-300">
          <span className="text-xs font-bold text-slate-400 uppercase">Documents</span>
          <p className="text-3xl font-extrabold text-ink mt-1">{derivedStats.total}</p>
          <span className="text-xs text-slate-500 mt-1 block">Total uploads</span>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-transform hover:-translate-y-0.5 duration-300">
          <span className="text-xs font-bold text-slate-400 uppercase">Indexing status</span>
          <p className="text-3xl font-extrabold text-emerald-700 mt-1">{derivedStats.searchable}</p>
          <span className="text-xs text-slate-500 mt-1 block">
            {derivedStats.processing} processing · {derivedStats.failed} failed
          </span>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-transform hover:-translate-y-0.5 duration-300">
          <span className="text-xs font-bold text-slate-400 uppercase">Total searches</span>
          <p className="text-3xl font-extrabold text-indigo-700 mt-1">{usage?.total_searches || 0}</p>
          <span className="text-xs text-slate-500 mt-1 block">Queries processed</span>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-transform hover:-translate-y-0.5 duration-300">
          <span className="text-xs font-bold text-slate-400 uppercase">Avg latency</span>
          <p className="text-3xl font-extrabold text-amber-700 mt-1">
            {usage?.average_latency_ms || 0} ms
          </p>
          <span className="text-xs text-slate-500 mt-1 block">Retrieval response time</span>
        </div>
      </div>

      {/* CHARTS ROW */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
          <h3 className="font-bold text-slate-800 text-sm mb-4">Document status breakdown</h3>
          <div className="flex h-36 items-end justify-around gap-2 px-4 pb-2 border-b border-slate-100">
            <div className="flex flex-col items-center gap-1.5 w-16">
              <div
                className="w-full bg-emerald-500 rounded-t transition-all duration-500"
                style={{ height: `${derivedStats.total > 0 ? (derivedStats.searchable / derivedStats.total) * 100 : 0}%` }}
              />
              <span className="text-[10px] font-bold text-slate-500">Ready</span>
            </div>
            <div className="flex flex-col items-center gap-1.5 w-16">
              <div
                className="w-full bg-amber-500 rounded-t transition-all duration-500"
                style={{ height: `${derivedStats.total > 0 ? (derivedStats.processing / derivedStats.total) * 100 : 0}%` }}
              />
              <span className="text-[10px] font-bold text-slate-500">Queued</span>
            </div>
            <div className="flex flex-col items-center gap-1.5 w-16">
              <div
                className="w-full bg-rose-500 rounded-t transition-all duration-500"
                style={{ height: `${derivedStats.total > 0 ? (derivedStats.failed / derivedStats.total) * 100 : 0}%` }}
              />
              <span className="text-[10px] font-bold text-slate-500">Failed</span>
            </div>
          </div>
          <div className="flex justify-between text-xs text-slate-400 mt-3 px-2">
            <span>Storage size: {stats.totalStorage}</span>
            <span>Total: {derivedStats.total} items</span>
          </div>
        </div>

        {/* Search activity tracker */}
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
          <h3 className="font-bold text-slate-800 text-sm mb-4">Model performance distribution</h3>
          <div className="space-y-3 mt-4">
            <div>
              <div className="flex justify-between text-xs font-semibold text-slate-600 mb-1">
                <span>Default Embedding Model</span>
                <span>{modelConfig?.default_embedding_model || "text-embedding-3-small"}</span>
              </div>
              <div className="w-full bg-slate-100 h-2 rounded overflow-hidden">
                <div className="bg-brand h-full w-full" />
              </div>
            </div>
            <div>
              <div className="flex justify-between text-xs font-semibold text-slate-600 mb-1">
                <span>Default LLM Generation</span>
                <span>{modelConfig?.default_llm_model || "gpt-4o"}</span>
              </div>
              <div className="w-full bg-slate-100 h-2 rounded overflow-hidden">
                <div className="bg-indigo-600 h-full w-full" />
              </div>
            </div>
            <div>
              <div className="flex justify-between text-xs font-semibold text-slate-600 mb-1">
                <span>Retrieval configuration</span>
                <span>{modelConfig?.retrieval_strategy || "Hybrid Reranking"}</span>
              </div>
              <div className="w-full bg-slate-100 h-2 rounded overflow-hidden">
                <div className="bg-amber-500 h-full w-full" />
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* DOCUMENT ANALYTICS & STATS GRID */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <div className="border-b p-4 bg-slate-50">
          <h3 className="font-bold text-slate-800 text-sm">Grounded document usage summary</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm whitespace-nowrap">
            <thead>
              <tr className="border-b bg-slate-50/50 text-slate-500 text-xs font-bold uppercase">
                <th className="p-3">Title</th>
                <th className="p-3">File Type</th>
                <th className="p-3">Size</th>
                <th className="p-3">Pages / Chunks</th>
                <th className="p-3">Status</th>
                <th className="p-3">Uploaded</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {documents.map((doc) => (
                <tr key={doc.id} className="hover:bg-slate-50/50 transition-colors">
                  <td className="p-3 font-semibold text-slate-800 truncate max-w-xs">{doc.title}</td>
                  <td className="p-3 font-mono text-xs text-slate-500">{doc.file_extension || "—"}</td>
                  <td className="p-3 text-slate-600">{formatBytes(doc.file_size_bytes)}</td>
                  <td className="p-3 text-slate-600">
                    {doc.page_count ?? "—"} pages · {doc.chunk_count} chunks
                  </td>
                  <td className="p-3">
                    <span
                      className={`inline-block rounded-full px-2 py-0.5 text-xs font-semibold uppercase ${
                        doc.status === "ready" || doc.status === "searchable"
                          ? "bg-emerald-50 text-emerald-700"
                          : doc.status === "failed"
                            ? "bg-rose-50 text-rose-700"
                            : "bg-amber-50 text-amber-700"
                      }`}
                    >
                      {doc.status}
                    </span>
                  </td>
                  <td className="p-3 text-slate-500 text-xs">
                    {new Date(doc.created_at).toLocaleDateString()}
                  </td>
                </tr>
              ))}
              {documents.length === 0 && (
                <tr>
                  <td colSpan={6} className="p-8 text-center text-slate-400">
                    No documents found in this workspace.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* RECENT SEARCH QUERIES LOG */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <div className="border-b p-4 bg-slate-50">
          <h3 className="font-bold text-slate-800 text-sm">Recent search activity log</h3>
        </div>
        <div className="p-4 space-y-3 max-h-60 overflow-y-auto">
          {searches?.items?.map((item: SearchLogItem) => (
            <div key={item.id} className="flex justify-between items-center text-xs border-b pb-2 last:border-b-0 last:pb-0">
              <div className="space-y-0.5">
                <span className="font-semibold text-slate-800 text-sm block">
                  &ldquo;{item.query_text}&rdquo;
                </span>
                <span className="text-slate-400">
                  Method: {item.embedding_model || "Weaviate Hybrid"} · {new Date(item.created_at).toLocaleTimeString()}
                </span>
              </div>
              <div className="text-right">
                <span className="font-mono text-indigo-600 font-semibold block">{item.latency_ms} ms</span>
                <span className="text-[10px] text-slate-400">{item.retrieved_chunks_count} chunks</span>
              </div>
            </div>
          ))}
          {(!searches?.items || searches.items.length === 0) && (
            <p className="text-xs text-slate-400 text-center py-4">No recent search logs.</p>
          )}
        </div>
      </div>

      {/* ACTIVITY TIMELINE / AUDIT TRAIL */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <h3 className="font-bold text-slate-800 text-sm mb-4">Workspace activity history</h3>
        <div className="relative border-l border-slate-200 ml-3 space-y-6 max-h-80 overflow-y-auto pr-2">
          {auditEvents.map((evt) => (
            <div key={evt.id} className="relative pl-6">
              {/* timeline point dot */}
              <div className="absolute -left-1.5 top-1 h-3 w-3 rounded-full bg-brand border border-white" />
              <div className="space-y-0.5">
                <p className="text-sm font-semibold text-slate-700">
                  <span className="font-bold text-ink uppercase text-xs mr-2 bg-slate-100 px-1.5 py-0.5 rounded">
                    {evt.action}
                  </span>
                  Resource type: {evt.resource_type}
                </p>
                <span className="text-xs text-slate-400">
                  Actor: {evt.actor_user_id || "System"} · {new Date(evt.created_at).toLocaleString()}
                </span>
              </div>
            </div>
          ))}
          {auditEvents.length === 0 && (
            <p className="text-xs text-slate-400 text-center py-4">No logged activity timeline.</p>
          )}
        </div>
      </div>

      {/* WORKSPACE SETTINGS / ADMIN CONTROLS FORM */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h3 className="font-bold text-slate-800 text-sm mb-4">Workspace properties & controls</h3>
        <form onSubmit={handleSaveSettings} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-500 uppercase mb-1">
                Workspace Name
              </label>
              <input
                type="text"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand/30 outline-none"
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-500 uppercase mb-1">
                Workspace Description
              </label>
              <input
                type="text"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand/30 outline-none"
                value={workspaceDesc}
                onChange={(e) => setWorkspaceDesc(e.target.value)}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold text-slate-500 uppercase mb-1">
                Default Search Mode
              </label>
              <select
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand/30 outline-none bg-white"
                value={searchMode}
                onChange={(e) => setSearchMode(e.target.value)}
              >
                <option value="hybrid_reranked">Hybrid + reranking</option>
                <option value="hybrid">Hybrid</option>
                <option value="semantic">Semantic</option>
                <option value="keyword">Keyword</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-500 uppercase mb-1">
                Default AI Model
              </label>
              <select
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand/30 outline-none bg-white"
                value={aiModel}
                onChange={(e) => setAiModel(e.target.value)}
              >
                <option value="gpt-4o">gpt-4o</option>
                <option value="gpt-4">gpt-4</option>
                <option value="gpt-3.5-turbo">gpt-3.5-turbo</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-500 uppercase mb-1">
                Maximum Retrieved Chunks
              </label>
              <input
                type="number"
                min={1}
                max={50}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand/30 outline-none"
                value={maxChunks}
                onChange={(e) => setMaxChunks(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-500 uppercase mb-1">
                Theme preference
              </label>
              <select
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-brand/30 outline-none bg-white"
                value={theme}
                onChange={(e) => setTheme(e.target.value)}
              >
                <option value="light">System default (Light)</option>
                <option value="dark">Dark mode</option>
              </select>
            </div>
          </div>

          <div className="flex items-center justify-between pt-2">
            <span className="text-xs font-semibold text-indigo-600">{settingsStatus}</span>
            <button
              type="submit"
              className="rounded-lg bg-brand hover:bg-brand/90 px-5 py-2.5 font-semibold text-white shadow text-xs transition-colors"
            >
              Save settings
            </button>
          </div>
        </form>
      </div>
    </section>
  );
}
