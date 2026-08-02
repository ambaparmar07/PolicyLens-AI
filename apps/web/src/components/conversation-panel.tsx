"use client";

import { KeyboardEvent, useCallback, useEffect, useMemo, useState } from "react";

import {
  askConversation,
  createConversation,
  deleteConversation,
  getConversation,
  getConversations,
  updateConversation,
} from "@/lib/api";
import type {
  Conversation,
  ConversationMessage,
  ConversationPanelProps,
} from "@/types/conversations";
import type { AnswerCitation, RetrievalStrategy } from "@/types/documents";

function CitationText({
  text,
  citations,
  onCitation,
}: {
  text: string;
  citations: AnswerCitation[];
  onCitation: (citation: AnswerCitation) => void;
}) {
  const sources = useMemo(
    () => new Map(citations.map((citation) => [citation.citation_id, citation])),
    [citations],
  );
  return (
    <p className="whitespace-pre-wrap leading-7 text-slate-800">
      {text.split(/(\[C\d+\])/g).map((part, index) => {
        const match = part.match(/^\[(C\d+)\]$/);
        const source = match ? sources.get(match[1]) : undefined;
        return source ? (
          <button
            key={`${part}-${index}`}
            type="button"
            className="mx-0.5 rounded bg-blue-100 px-1.5 py-0.5 font-semibold text-brand"
            onClick={() => onCitation(source)}
          >
            {part}
          </button>
        ) : (
          <span key={`${part}-${index}`}>{part}</span>
        );
      })}
    </p>
  );
}

export function ConversationPanel({
  workspaceId,
  documents,
}: ConversationPanelProps) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [active, setActive] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedSource, setSelectedSource] = useState<AnswerCitation | null>(null);
  const [debug, setDebug] = useState(false);
  const activeId = active?.id;

  const refreshList = useCallback(async () => {
    if (!workspaceId) return;
    const response = await getConversations(workspaceId);
    setConversations(response.items);
    setActive((current) =>
      current
        ? response.items.find((item) => item.id === current.id) ?? null
        : response.items[0] ?? null,
    );
  }, [workspaceId]);

  useEffect(() => {
    if (!workspaceId) return;
    void getConversations(workspaceId)
      .then((response) => {
        setConversations(response.items);
        setActive(response.items[0] ?? null);
      })
      .catch((exception: unknown) =>
        setError(
          exception instanceof Error
            ? exception.message
            : "Unable to load conversations",
        ),
      );
  }, [workspaceId]);

  useEffect(() => {
    if (!activeId) return;
    void getConversation(workspaceId, activeId)
      .then((conversation) => setMessages(conversation.messages))
      .catch((exception: unknown) =>
        setError(exception instanceof Error ? exception.message : "Unable to load messages"),
      );
  }, [activeId, workspaceId]);

  async function createNew() {
    const conversation = await createConversation(workspaceId);
    setConversations((items) => [conversation, ...items]);
    setActive(conversation);
    setMessages([]);
  }

  async function send() {
    const content = question.trim();
    if (!active || !content || sending) return;
    setSending(true);
    setError(null);
    setQuestion("");
    const optimistic: ConversationMessage = {
      id: `local-${Date.now()}`,
      conversation_id: active.id,
      role: "user",
      status: "completed",
      content,
      standalone_query: null,
      answer_request_id: null,
      sequence_number: messages.length,
      model_name: null,
      prompt_version: null,
      error_code: null,
      answer_status: null,
      evidence_status: null,
      citations: [],
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    setMessages((items) => [...items, optimistic]);
    try {
      const response = await askConversation(workspaceId, active.id, content, debug);
      setMessages((items) => [
        ...items.filter((item) => item.id !== optimistic.id),
        response.user_message,
        response.assistant_message,
      ]);
      setActive(response.conversation);
      await refreshList();
    } catch (exception) {
      setMessages((items) => items.filter((item) => item.id !== optimistic.id));
      setQuestion(content);
      setError(exception instanceof Error ? exception.message : "Unable to answer");
    } finally {
      setSending(false);
    }
  }

  function onComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send();
    }
  }

  async function patchActive(values: Parameters<typeof updateConversation>[2]) {
    if (!active) return;
    const updated = await updateConversation(workspaceId, active.id, values);
    setActive(updated);
    await refreshList();
  }

  return (
    <section className="overflow-hidden rounded-2xl border bg-white shadow-sm">
      <div className="border-b p-5">
        <h2 className="text-2xl font-bold text-ink">Policy conversations</h2>
        <p className="mt-1 text-sm text-slate-500">
          Follow-up questions use bounded conversation context; answers still rely only on retrieved policy evidence.
        </p>
      </div>
      <div className="grid min-h-[620px] lg:grid-cols-[280px_1fr]">
        <aside className="border-b bg-slate-50 p-4 lg:border-b-0 lg:border-r">
          <button
            type="button"
            className="w-full rounded-lg bg-brand px-4 py-2.5 font-semibold text-white"
            onClick={() => void createNew()}
          >
            New conversation
          </button>
          <div className="mt-4 space-y-2">
            {conversations.map((conversation) => (
              <button
                key={conversation.id}
                type="button"
                onClick={() => setActive(conversation)}
                className={`w-full rounded-lg p-3 text-left ${
                  active?.id === conversation.id ? "bg-blue-100" : "hover:bg-slate-100"
                }`}
              >
                <span className="block truncate font-medium text-ink">{conversation.title}</span>
                <span className="mt-1 block truncate text-xs text-slate-500">
                  {conversation.latest_message_preview ?? "No messages yet"} · {conversation.status}
                </span>
              </button>
            ))}
          </div>
        </aside>
        <div className="flex min-w-0 flex-col">
          {active ? (
            <>
              <div className="flex flex-wrap items-center gap-2 border-b px-5 py-3">
                <input
                  aria-label="Conversation title"
                  className="min-w-48 flex-1 rounded-lg border border-transparent px-2 py-1 font-semibold hover:border-slate-300"
                  value={active.title}
                  maxLength={120}
                  onChange={(event) =>
                    setActive({ ...active, title: event.target.value })
                  }
                  onBlur={() => void patchActive({ title: active.title })}
                />
                <select
                  aria-label="Retrieval strategy"
                  className="rounded-lg border px-2 py-1 text-sm"
                  value={active.default_retrieval_strategy}
                  onChange={(event) =>
                    void patchActive({
                      default_retrieval_strategy: event.target.value as RetrievalStrategy,
                    })
                  }
                >
                  <option value="hybrid_reranked">Hybrid + reranking</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="semantic">Semantic</option>
                  <option value="keyword">Keyword</option>
                </select>
                <button
                  type="button"
                  className="rounded-lg border px-3 py-1 text-sm"
                  onClick={() =>
                    void patchActive({
                      status: active.status === "archived" ? "active" : "archived",
                    })
                  }
                >
                  {active.status === "archived" ? "Reopen" : "Archive"}
                </button>
                <button
                  type="button"
                  className="rounded-lg border border-rose-200 px-3 py-1 text-sm text-rose-700"
                  onClick={async () => {
                    await deleteConversation(workspaceId, active.id);
                    setActive(null);
                    await refreshList();
                  }}
                >
                  Delete
                </button>
              </div>
              <details className="border-b px-5 py-3 text-sm">
                <summary className="cursor-pointer font-medium">Conversation settings</summary>
                <div className="mt-3 flex flex-wrap gap-3">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={active.query_rewrite_enabled}
                      onChange={(event) =>
                        void patchActive({ query_rewrite_enabled: event.target.checked })
                      }
                    />
                    Rewrite queries
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={debug}
                      onChange={(event) => setDebug(event.target.checked)}
                    />
                    Safe debug
                  </label>
                </div>
                <div className="mt-3 flex flex-wrap gap-3">
                  {documents.filter((item) => item.status === "ready").map((document) => (
                    <label key={document.id} className="flex items-center gap-2 text-xs">
                      <input
                        type="checkbox"
                        checked={active.document_ids.includes(document.id)}
                        onChange={(event) => {
                          const documentIds = event.target.checked
                            ? [...active.document_ids, document.id]
                            : active.document_ids.filter((id) => id !== document.id);
                          void patchActive({ document_ids: documentIds });
                        }}
                      />
                      {document.title}
                    </label>
                  ))}
                </div>
              </details>
              <div className="flex-1 space-y-4 overflow-y-auto p-5">
                {messages.length === 0 && (
                  <p className="py-16 text-center text-sm text-slate-500">
                    Ask a policy question to begin this conversation.
                  </p>
                )}
                {messages.map((message) => (
                  <article
                    key={message.id}
                    className={`max-w-3xl rounded-2xl p-4 ${
                      message.role === "user"
                        ? "ml-auto bg-brand text-white"
                        : message.status === "failed"
                          ? "bg-rose-50 text-rose-700"
                          : "bg-slate-100"
                    }`}
                  >
                    {message.role === "assistant" ? (
                      <CitationText
                        text={message.content || (message.status === "processing" ? "Working…" : "Answer unavailable")}
                        citations={message.citations}
                        onCitation={setSelectedSource}
                      />
                    ) : (
                      <p className="whitespace-pre-wrap">{message.content}</p>
                    )}
                    <p className="mt-2 text-xs opacity-60">
                      {message.role} · {message.answer_status ?? message.status}
                      {message.evidence_status ? ` · ${message.evidence_status} evidence` : ""}
                    </p>
                  </article>
                ))}
              </div>
              {selectedSource && (
                <aside className="border-t border-blue-200 bg-blue-50 p-5">
                  <div className="flex justify-between">
                    <p className="font-bold">
                      [{selectedSource.citation_id}] {selectedSource.document_title}
                    </p>
                    <button type="button" onClick={() => setSelectedSource(null)}>Close</button>
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    {selectedSource.original_filename} · {selectedSource.section_title ?? "No section"} ·
                    Page {selectedSource.page_start ?? "—"} · Chunk {selectedSource.chunk_index + 1}
                  </p>
                  <p className="mt-3 whitespace-pre-wrap text-sm">{selectedSource.quoted_text}</p>
                </aside>
              )}
              <div className="border-t p-4">
                {error && <p className="mb-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
                <div className="flex gap-3">
                  <textarea
                    className="min-h-20 flex-1 resize-none rounded-xl border p-3"
                    value={question}
                    maxLength={2000}
                    disabled={sending || active.status !== "active"}
                    onChange={(event) => setQuestion(event.target.value)}
                    onKeyDown={onComposerKeyDown}
                    placeholder={
                      active.status === "archived"
                        ? "Reopen this conversation to continue"
                        : "Ask a follow-up question…"
                    }
                  />
                  <button
                    type="button"
                    className="self-end rounded-lg bg-brand px-5 py-3 font-semibold text-white disabled:opacity-50"
                    disabled={sending || !question.trim() || active.status !== "active"}
                    onClick={() => void send()}
                  >
                    {sending ? "Answering…" : "Send"}
                  </button>
                </div>
                <p className="mt-2 text-xs text-slate-500">Enter to send · Shift+Enter for a new line</p>
              </div>
            </>
          ) : (
            <div className="grid flex-1 place-items-center p-8 text-center text-slate-500">
              <div>
                <p className="font-medium text-ink">No active conversation</p>
                <p className="mt-1 text-sm">Create one to ask contextual follow-up questions.</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
