import type { HealthResponse } from "@/types/health";
import type {
  ActiveDocumentJobList,

  ApiErrorBody,
  DocumentChunkList,
  DocumentList,
  DocumentMetadata,
  DocumentProcessingJob,
  DocumentUploadResponse,
  DocumentIndexStatus,
  SemanticSearchResponse,
  RetrievalResponse,
  RetrievalComparisonResponse,
  RetrievalStrategy,
  Workspace,
  WorkspaceList,
  AnswerHistoryList,
  GroundedAnswer,
  UsageAnalytics,
  SearchAnalytics,
  DocumentAnalytics,
  ModelAnalytics,
  AuditEvent,
} from "@/types/documents";

import type {
  Conversation,
  ConversationAskResponse,
  ConversationDetail,
  ConversationList,
  ConversationSettings,
} from "@/types/conversations";
import type { EvaluationRun, EvaluationRunList } from "@/types/evaluations";
import type {
  CurrentUser,
  InvitationList,
  MembershipList,
  WorkspaceInvitation,
  WorkspaceMember,
  WorkspaceRole,
} from "@/types/identity";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

const AUTH_TOKEN_KEY = "policylens.dev.access-token";

export function getAuthToken(): string | null {
  return typeof window === "undefined" ? null : window.sessionStorage.getItem(AUTH_TOKEN_KEY);
}

export function setAuthToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.sessionStorage.setItem(AUTH_TOKEN_KEY, token);
    document.cookie = "policylens_session=1; Path=/; SameSite=Lax";
  } else {
    window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
    document.cookie = "policylens_session=; Path=/; Max-Age=0; SameSite=Lax";
  }
}

async function fetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
): Promise<Response> {
  const token = getAuthToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return globalThis.fetch(input, { ...init, headers });
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/health`, {
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(`Health request failed with status ${response.status}`);
  }

  return response.json() as Promise<HealthResponse>;
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as ApiErrorBody;
    throw new Error(body.error?.message ?? `Request failed with status ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export async function getCurrentUser(): Promise<CurrentUser> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/users/me`, { cache: "no-store" }),
  );
}

export async function getWorkspaceMembers(workspaceId: string): Promise<MembershipList> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/members?limit=100`, {
      cache: "no-store",
    }),
  );
}

export async function updateWorkspaceMember(
  workspaceId: string,
  membershipId: string,
  update: { role?: WorkspaceRole; status?: string },
): Promise<WorkspaceMember> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/members/${membershipId}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(update),
      },
    ),
  );
}

export async function removeWorkspaceMember(
  workspaceId: string,
  membershipId: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/members/${membershipId}`,
    { method: "DELETE" },
  );
  if (!response.ok) await parseResponse(response);
}

export async function getWorkspaceInvitations(workspaceId: string): Promise<InvitationList> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/invitations`, {
      cache: "no-store",
    }),
  );
}

export async function createWorkspaceInvitation(
  workspaceId: string,
  email: string,
  role: WorkspaceRole,
): Promise<WorkspaceInvitation> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/invitations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, role }),
    }),
  );
}

export async function revokeWorkspaceInvitation(
  workspaceId: string,
  invitationId: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/invitations/${invitationId}`,
    { method: "DELETE" },
  );
  if (!response.ok) await parseResponse(response);
}

export async function acceptWorkspaceInvitation(token: string): Promise<{ workspace_id: string }> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/invitations/accept`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    }),
  );
}

export async function getWorkspaces(): Promise<WorkspaceList> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces?limit=100`, { cache: "no-store" }),
  );
}

export async function createWorkspace(name: string, slug: string): Promise<{ id: string }> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, slug }),
    }),
  );
}

export async function getDocuments(
  workspaceId: string,
  options: {
    status?: string;
    search?: string;
    sortBy?: string;
    order?: string;
    limit?: number;
    offset?: number;
  } = {},
): Promise<DocumentList> {
  const params = new URLSearchParams();
  if (options.limit !== undefined) params.set("limit", options.limit.toString());
  if (options.offset !== undefined) params.set("offset", options.offset.toString());
  if (options.status) params.set("status", options.status);
  if (options.search) params.set("search", options.search);
  if (options.sortBy) params.set("sort_by", options.sortBy);
  if (options.order) params.set("order", options.order);

  const queryString = params.toString() ? `?${params.toString()}` : "";
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents${queryString}`, {
      cache: "no-store",
    }),
  );
}

export async function renameDocument(
  workspaceId: string,
  documentId: string,
  title: string,
): Promise<DocumentMetadata> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents/${documentId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }),
  );
}

export async function deleteDocument(
  workspaceId: string,
  documentId: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents/${documentId}`,
    { method: "DELETE" },
  );
  if (!response.ok) await parseResponse(response);
}

export function getDocumentDownloadUrl(
  workspaceId: string,
  documentId: string,
): string {
  return `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents/${documentId}/download`;
}

export async function getDocumentChunks(
  workspaceId: string,
  documentId: string,
): Promise<DocumentChunkList> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents/${documentId}/chunks?limit=100`,
      { cache: "no-store" },
    ),
  );
}

export function uploadDocument(
  workspaceId: string,
  file: File,
  onProgress: (percentage: number) => void,
): Promise<DocumentUploadResponse> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open(
      "POST",
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents/upload`,
    );
    const token = getAuthToken();
    if (token) request.setRequestHeader("Authorization", `Bearer ${token}`);
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };
    request.onload = () => {
      const body = JSON.parse(request.responseText || "{}") as
        | DocumentUploadResponse
        | ApiErrorBody;
      if (request.status >= 200 && request.status < 300) {
        resolve(body as DocumentUploadResponse);
      } else {
        reject(
          new Error(
            (body as ApiErrorBody).error?.message ??
              `Upload failed with status ${request.status}`,
          ),
        );
      }
    };
    request.onerror = () => reject(new Error("Unable to connect to the upload API"));
    const form = new FormData();
    form.append("file", file);
    request.send(form);
  });
}

export async function getActiveJobs(
  workspaceId: string,
): Promise<ActiveDocumentJobList> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/document-jobs/active`,
      { cache: "no-store" },
    ),
  );
}

export async function getJob(
  workspaceId: string,
  jobId: string,
): Promise<DocumentProcessingJob> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/document-jobs/${jobId}`,
      { cache: "no-store" },
    ),
  );
}

export async function retryJob(
  workspaceId: string,
  jobId: string,
): Promise<DocumentProcessingJob> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/document-jobs/${jobId}/retry`,
      { method: "POST" },
    ),
  );
}

export async function cancelJob(
  workspaceId: string,
  jobId: string,
): Promise<DocumentProcessingJob> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/document-jobs/${jobId}/cancel`,
      { method: "POST" },
    ),
  );
}


export async function getIndexStatus(
  workspaceId: string,
  documentId: string,
): Promise<DocumentIndexStatus> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents/${documentId}/index-status`,
      { cache: "no-store" },
    ),
  );
}

export async function indexDocument(
  workspaceId: string,
  documentId: string,
  force = false,
): Promise<void> {
  await parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents/${documentId}/${force ? "reindex" : "index"}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: force ? undefined : JSON.stringify({ force: false }),
      },
    ),
  );
}

export async function semanticSearch(
  workspaceId: string,
  query: string,
  limit: number,
  documentIds: string[],
): Promise<SemanticSearchResponse> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/search/semantic`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        limit,
        document_ids: documentIds,
      }),
    }),
  );
}

export async function retrievalSearch(
  workspaceId: string,
  query: string,
  strategy: RetrievalStrategy,
  limit: number,
  documentIds: string[],
  rewriteQuery: boolean,
  debug = false,
  signal?: AbortSignal,
): Promise<RetrievalResponse> {
  const endpoint = debug ? "/debug" : "";
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/search${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        strategy,
        limit,
        document_ids: documentIds,
        rewrite_query: rewriteQuery,
      }),
      signal,
    }),
  );
}

export async function compareRetrieval(
  workspaceId: string,
  query: string,
  limit: number,
  documentIds: string[],
  signal?: AbortSignal,
): Promise<RetrievalComparisonResponse> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/search/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, limit, document_ids: documentIds }),
      signal,
    }),
  );
}

export async function askDocuments(
  workspaceId: string,
  question: string,
  strategy: RetrievalStrategy,
  documentIds: string[],
  rewriteQuery: boolean,
  includeDebug: boolean,
): Promise<GroundedAnswer> {
  const endpoint = includeDebug ? "/debug" : "";
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/answers${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        retrieval_strategy: strategy,
        document_ids: documentIds,
        rewrite_query: rewriteQuery,
        result_limit: 5,
        include_debug: includeDebug,
      }),
    }),
  );
}

export async function getAnswerHistory(
  workspaceId: string,
): Promise<AnswerHistoryList> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/answers?limit=20`, {
      cache: "no-store",
    }),
  );
}

export async function getSavedAnswer(
  workspaceId: string,
  answerId: string,
): Promise<GroundedAnswer> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/answers/${answerId}`,
      { cache: "no-store" },
    ),
  );
}

export async function getConversations(
  workspaceId: string,
): Promise<ConversationList> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/conversations?limit=100`,
      { cache: "no-store" },
    ),
  );
}

export async function createConversation(
  workspaceId: string,
  settings: ConversationSettings = {},
): Promise<Conversation> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/conversations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings),
    }),
  );
}

export async function getConversation(
  workspaceId: string,
  conversationId: string,
): Promise<ConversationDetail> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/conversations/${conversationId}`,
      { cache: "no-store" },
    ),
  );
}

export async function updateConversation(
  workspaceId: string,
  conversationId: string,
  settings: ConversationSettings,
): Promise<Conversation> {
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/conversations/${conversationId}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(settings),
      },
    ),
  );
}

export async function deleteConversation(
  workspaceId: string,
  conversationId: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/conversations/${conversationId}`,
    { method: "DELETE" },
  );
  if (!response.ok) await parseResponse(response);
}

export async function askConversation(
  workspaceId: string,
  conversationId: string,
  question: string,
  includeDebug: boolean,
  signal?: AbortSignal,
): Promise<ConversationAskResponse> {
  const endpoint = includeDebug ? "/debug" : "";
  return parseResponse(
    await fetch(
      `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/conversations/${conversationId}/messages${endpoint}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          include_debug: includeDebug,
          idempotency_key: crypto.randomUUID(),
        }),
        signal,
      },
    ),
  );
}

export async function getEvaluationRuns(): Promise<EvaluationRunList> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/evaluations/runs?limit=20`, {
      cache: "no-store",
    }),
  );
}

export async function runEvaluation(
  workspaceId: string,
  suite = "full",
): Promise<EvaluationRun> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/evaluations/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        workspace_id: workspaceId,
        suite,
        fail_on_threshold: true,
        deterministic_only: true,
      }),
    }),
  );
}

export async function setEvaluationBaseline(runId: string): Promise<EvaluationRun> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/evaluations/runs/${runId}/set-baseline`, {
      method: "POST",
    }),
  );
}

// Workspace Settings & Analytics APIs
export async function updateWorkspace(
  workspaceId: string,
  update: { name?: string; description?: string },
): Promise<Workspace> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(update),
    }),
  );
}

export async function getWorkspaceUsageAnalytics(workspaceId: string): Promise<UsageAnalytics> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/analytics/usage`, {
      cache: "no-store",
    }),
  );
}

export async function getWorkspaceSearchAnalytics(
  workspaceId: string,
  limit = 50,
): Promise<SearchAnalytics> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/analytics/searches?limit=${limit}`, {
      cache: "no-store",
    }),
  );
}

export async function getWorkspaceDocumentAnalytics(workspaceId: string): Promise<DocumentAnalytics> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/analytics/documents`, {
      cache: "no-store",
    }),
  );
}

export async function getWorkspaceModelAnalytics(workspaceId: string): Promise<ModelAnalytics> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/analytics/models`, {
      cache: "no-store",
    }),
  );
}

export async function getWorkspaceAuditEvents(
  workspaceId: string,
  limit = 100,
  offset = 0,
): Promise<AuditEvent[]> {
  return parseResponse(
    await fetch(`${API_BASE_URL}/api/v1/workspaces/${workspaceId}/audit-events?limit=${limit}&offset=${offset}`, {
      cache: "no-store",
    }),
  );
}
