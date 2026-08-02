import type {
  AnswerCitation,
  AnswerClaim,
  DocumentMetadata,
  RetrievalStrategy,
} from "@/types/documents";

export type ConversationStatus = "active" | "archived" | "deleted";
export type ConversationMessageStatus =
  | "processing"
  | "completed"
  | "failed"
  | "cancelled";

export interface Conversation {
  id: string;
  workspace_id: string;
  title: string;
  status: ConversationStatus;
  default_retrieval_strategy: RetrievalStrategy;
  query_rewrite_enabled: boolean;
  document_ids: string[];
  last_message_at: string | null;
  created_at: string;
  updated_at: string;
  latest_message_preview: string | null;
}

export interface ConversationList {
  items: Conversation[];
  total: number;
  limit: number;
  offset: number;
}

export interface ConversationMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system_note";
  status: ConversationMessageStatus;
  content: string;
  standalone_query: string | null;
  answer_request_id: string | null;
  sequence_number: number;
  model_name: string | null;
  prompt_version: string | null;
  error_code: string | null;
  answer_status: string | null;
  evidence_status: string | null;
  citations: AnswerCitation[];
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: ConversationMessage[];
}

export interface ConversationAskResponse {
  conversation: Conversation;
  user_message: ConversationMessage;
  assistant_message: ConversationMessage;
  original_question: string;
  standalone_query: string;
  context_used: boolean;
  answer_status: string;
  answer: string;
  claims: AnswerClaim[];
  citations: AnswerCitation[];
  evidence_status: string;
  retrieval_strategy: RetrievalStrategy;
  query_rewritten: boolean;
  context_resolution_method: string;
  referenced_message_ids: string[];
  debug?: Record<string, unknown> | null;
}

export interface ConversationSettings {
  title?: string;
  status?: ConversationStatus;
  default_retrieval_strategy?: RetrievalStrategy;
  query_rewrite_enabled?: boolean;
  document_ids?: string[];
}

export interface ConversationPanelProps {
  workspaceId: string;
  documents: DocumentMetadata[];
}
