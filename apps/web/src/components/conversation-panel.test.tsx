import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ConversationPanel } from "@/components/conversation-panel";
import * as api from "@/lib/api";
import type { Conversation, ConversationDetail } from "@/types/conversations";

vi.mock("@/lib/api", () => ({
  askConversation: vi.fn(),
  createConversation: vi.fn(),
  deleteConversation: vi.fn(),
  getConversation: vi.fn(),
  getConversations: vi.fn(),
  updateConversation: vi.fn(),
}));

const conversation: Conversation = {
  id: "conversation-1",
  workspace_id: "workspace-1",
  title: "Annual Leave Allowance",
  status: "active",
  default_retrieval_strategy: "hybrid_reranked",
  query_rewrite_enabled: false,
  document_ids: [],
  last_message_at: "2026-07-28T12:00:00Z",
  created_at: "2026-07-28T12:00:00Z",
  updated_at: "2026-07-28T12:00:00Z",
  latest_message_preview: "Employees receive 20 days.",
};

const detail: ConversationDetail = {
  ...conversation,
  messages: [
    {
      id: "message-1",
      conversation_id: conversation.id,
      role: "assistant",
      status: "completed",
      content: "Employees receive 20 days. [C1]",
      standalone_query: "How many annual leave days do employees receive?",
      answer_request_id: "answer-1",
      sequence_number: 1,
      model_name: "deterministic",
      prompt_version: "v1",
      error_code: null,
      answer_status: "answered",
      evidence_status: "sufficient",
      citations: [
        {
          citation_id: "C1",
          chunk_id: "chunk-1",
          document_id: "document-1",
          document_title: "Leave Policy",
          original_filename: "leave.txt",
          section_title: "Entitlement",
          page_start: 1,
          page_end: 1,
          chunk_index: 0,
          quoted_text: "Employees receive 20 days of annual leave.",
          relevance_score: 0.95,
          reranker_score: 0.98,
          retrieval_method: "hybrid_reranked",
        },
      ],
      created_at: "2026-07-28T12:00:00Z",
      updated_at: "2026-07-28T12:00:00Z",
    },
  ],
};

describe("ConversationPanel", () => {
  beforeEach(() => {
    vi.mocked(api.getConversations).mockResolvedValue({
      items: [conversation],
      total: 1,
      limit: 100,
      offset: 0,
    });
    vi.mocked(api.getConversation).mockResolvedValue(detail);
  });

  it("loads persisted messages and opens a citation source", async () => {
    const user = userEvent.setup();
    render(<ConversationPanel workspaceId="workspace-1" documents={[]} />);

    expect(await screen.findByText("Employees receive 20 days.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "[C1]" }));

    expect(screen.getByText("[C1] Leave Policy")).toBeInTheDocument();
    expect(
      screen.getByText("Employees receive 20 days of annual leave."),
    ).toBeInTheDocument();
    await waitFor(() => expect(api.getConversation).toHaveBeenCalledTimes(1));
  });
});
