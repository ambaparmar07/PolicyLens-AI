"use client";

import { KeyboardEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  askConversation,
  createConversation,
  deleteConversation,
  getConversation,
  getConversations,
  updateConversation,
  getDocumentDownloadUrl,
} from "@/lib/api";
import type {
  Conversation,
  ConversationMessage,
  ConversationPanelProps,
} from "@/types/conversations";
import type { AnswerCitation, RetrievalStrategy, DocumentMetadata } from "@/types/documents";

// --- LIGHTWEIGHT OFF-LINE MARKDOWN RENDERER ---
interface MarkdownRendererProps {
  text: string;
  citations: AnswerCitation[];
  onCitation: (citation: AnswerCitation) => void;
}

interface CodeBlockProps {
  code: string;
  lang: string;
  blockKey: number;
}

function CodeBlockComponent({ code, lang, blockKey }: CodeBlockProps) {
  const [copied, setCopied] = useState(false);
  const handleCopy = () => {
    void navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div key={blockKey} className="my-4 overflow-hidden rounded-lg border border-slate-200 bg-slate-900 shadow-inner">
      <div className="flex items-center justify-between bg-slate-800 px-4 py-1.5 text-xs text-slate-400">
        <span className="font-mono uppercase">{lang || "code"}</span>
        <button
          type="button"
          className="flex items-center gap-1 hover:text-white transition-colors"
          onClick={handleCopy}
        >
          {copied ? "Copied!" : "Copy code"}
        </button>
      </div>
      <pre className="overflow-x-auto p-4 text-xs text-slate-100 font-mono leading-relaxed">
        <code>{code}</code>
      </pre>
    </div>
  );
}

interface MarkdownBlock {
  type: "paragraph" | "heading" | "list" | "table" | "code" | "blockquote";
  key: string;
  level?: number;
  text?: string;
  code?: string;
  lang?: string;
  items?: string[];
  isNumbered?: boolean;
  headers?: string[];
  rows?: string[][];
}

function MarkdownRenderer({ text, citations, onCitation }: MarkdownRendererProps) {
  const sources = useMemo(
    () => new Map(citations.map((c) => [c.citation_id, c])),
    [citations],
  );

  const renderInline = (inlineText: string) => {
    const parts = inlineText.split(/(\[C\d+\])/g);
    return parts.map((part, i) => {
      const match = part.match(/^\[(C\d+)\]$/);
      const source = match ? sources.get(match[1]) : undefined;
      if (source) {
        return (
          <button
            key={i}
            type="button"
            className="mx-0.5 inline-flex items-center rounded bg-blue-100 px-1.5 py-0.5 text-xs font-semibold text-brand hover:bg-blue-200 focus:outline-none focus:ring-2 focus:ring-brand/40"
            onClick={() => onCitation(source)}
          >
            {part}
          </button>
        );
      }
      return <span key={i}>{part}</span>;
    });
  };

  // Pure parsing pass to convert markdown lines to structured data blocks
  const parsedBlocks = useMemo(() => {
    const lines = text.split("\n");
    const blocksList: MarkdownBlock[] = [];

    let currentCodeLines: string[] = [];
    let inCode = false;
    let currentCodeLang = "";

    let currentListItems: string[] = [];
    let currentListNumbered = false;

    let currentTableHeaders: string[] = [];
    let currentTableRows: string[][] = [];
    let inTableState = false;

    const commitList = (idx: number) => {
      if (currentListItems.length > 0) {
        blocksList.push({
          type: "list",
          key: `list-${idx}`,
          items: [...currentListItems],
          isNumbered: currentListNumbered,
        });
        currentListItems = [];
      }
    };

    const commitTable = (idx: number) => {
      if (currentTableHeaders.length > 0 || currentTableRows.length > 0) {
        blocksList.push({
          type: "table",
          key: `table-${idx}`,
          headers: [...currentTableHeaders],
          rows: [...currentTableRows],
        });
        currentTableHeaders = [];
        currentTableRows = [];
        inTableState = false;
      }
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];

      if (line.trim().startsWith("```")) {
        if (inCode) {
          blocksList.push({
            type: "code",
            key: `code-${i}`,
            code: currentCodeLines.join("\n"),
            lang: currentCodeLang,
          });
          currentCodeLines = [];
          inCode = false;
        } else {
          commitList(i);
          commitTable(i);
          inCode = true;
          currentCodeLang = line.trim().slice(3).trim();
        }
        continue;
      }

      if (inCode) {
        currentCodeLines.push(line);
        continue;
      }

      if (line.startsWith("#")) {
        commitList(i);
        commitTable(i);
        const level = line.match(/^#+/)?.[0].length || 1;
        const headingText = line.replace(/^#+\s+/, "");
        blocksList.push({
          type: "heading",
          key: `heading-${i}`,
          level,
          text: headingText,
        });
        continue;
      }

      if (line.trim().startsWith(">")) {
        commitList(i);
        commitTable(i);
        const quoteText = line.trim().replace(/^>\s*/, "");
        blocksList.push({
          type: "blockquote",
          key: `quote-${i}`,
          text: quoteText,
        });
        continue;
      }

      if (line.trim().startsWith("|")) {
        commitList(i);
        const cells = line.split("|").map(c => c.trim()).filter((_, idx, arr) => idx > 0 && idx < arr.length - 1);
        if (line.includes("---")) {
          continue;
        }
        if (!inTableState) {
          inTableState = true;
          currentTableHeaders = cells;
        } else {
          currentTableRows.push(cells);
        }
        continue;
      } else if (inTableState) {
        commitTable(i);
      }

      const ulMatch = line.match(/^[-*]\s+(.*)/);
      if (ulMatch) {
        commitTable(i);
        if (currentListNumbered) {
          commitList(i);
        }
        currentListNumbered = false;
        currentListItems.push(ulMatch[1]);
        continue;
      }

      const olMatch = line.match(/^\d+\.\s+(.*)/);
      if (olMatch) {
        commitTable(i);
        if (!currentListNumbered) {
          commitList(i);
        }
        currentListNumbered = true;
        currentListItems.push(olMatch[1]);
        continue;
      }

      commitList(i);
      commitTable(i);
      if (line.trim()) {
        blocksList.push({
          type: "paragraph",
          key: `p-${i}`,
          text: line,
        });
      }
    }

    commitList(lines.length);
    commitTable(lines.length);

    return blocksList;
  }, [text]);

  return (
    <div className="space-y-1">
      {parsedBlocks.map((block) => {
        switch (block.type) {
          case "code":
            return (
              <CodeBlockComponent
                key={block.key}
                blockKey={0}
                code={block.code || ""}
                lang={block.lang || ""}
              />
            );
          case "heading": {
            const level = block.level || 1;
            const HeadingTag = `h${Math.min(level + 1, 6)}` as React.ElementType;
            const headingClasses = [
              "",
              "text-2xl font-bold mt-6 mb-2 text-ink",
              "text-xl font-bold mt-5 mb-2 text-ink",
              "text-lg font-bold mt-4 mb-2 text-ink",
              "text-base font-bold mt-3 mb-2 text-ink",
              "text-sm font-bold mt-2 mb-2 text-ink",
            ][Math.min(level, 5)];
            return (
              <HeadingTag key={block.key} className={headingClasses}>
                {renderInline(block.text || "")}
              </HeadingTag>
            );
          }
          case "blockquote":
            return (
              <blockquote key={block.key} className="border-l-4 border-brand/50 pl-4 py-1 my-3 italic bg-slate-50 rounded-r text-slate-700 text-sm">
                {renderInline(block.text || "")}
              </blockquote>
            );
          case "list": {
            const ListTag = block.isNumbered ? "ol" : "ul";
            const listClass = block.isNumbered ? "list-decimal pl-6 my-3 space-y-1" : "list-disc pl-6 my-3 space-y-1";
            return (
              <ListTag key={block.key} className={listClass}>
                {(block.items || []).map((item, idx) => (
                  <li key={idx} className="text-slate-800 text-sm">
                    {renderInline(item)}
                  </li>
                ))}
              </ListTag>
            );
          }
          case "table":
            return (
              <div key={block.key} className="overflow-x-auto my-4 rounded-lg border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200">
                  {block.headers && block.headers.length > 0 && (
                    <thead className="bg-slate-50">
                      <tr>
                        {block.headers.map((h, idx) => (
                          <th key={idx} className="px-4 py-2 text-left text-xs font-bold text-slate-700 uppercase tracking-wider">
                            {renderInline(h)}
                          </th>
                        ))}
                      </tr>
                    </thead>
                  )}
                  <tbody className="bg-white divide-y divide-slate-100">
                    {(block.rows || []).map((row, rIdx) => (
                      <tr key={rIdx}>
                        {row.map((cell, cIdx) => (
                          <td key={cIdx} className="px-4 py-2 text-sm text-slate-600">
                            {renderInline(cell)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case "paragraph":
            return (
              <p key={block.key} className="text-sm text-slate-800 leading-relaxed my-2">
                {renderInline(block.text || "")}
              </p>
            );
          default:
            return null;
        }
      })}
    </div>
  );
}

// --- CONVERSATION SIDEBAR ITEM ---
function ConversationItem({
  conversation,
  isActive,
  onSelect,
  onRename,
  onDelete,
}: {
  conversation: Conversation;
  isActive: boolean;
  onSelect: () => void;
  onRename: (id: string, newTitle: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}) {
  const [isEditing, setIsEditing] = useState(false);
  const [editTitle, setEditTitle] = useState(conversation.title);
  const [relativeTime, setRelativeTime] = useState("");

  const handleBlur = async () => {
    setIsEditing(false);
    if (editTitle.trim() && editTitle !== conversation.title) {
      await onRename(conversation.id, editTitle.trim());
    }
  };

  const handleKeyDown = async (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      setIsEditing(false);
      if (editTitle.trim() && editTitle !== conversation.title) {
        await onRename(conversation.id, editTitle.trim());
      }
    } else if (e.key === "Escape") {
      setIsEditing(false);
      setEditTitle(conversation.title);
    }
  };

  useEffect(() => {
    const renderRelativeTime = (isoString: string | null) => {
      if (!isoString) return "No activity";
      const date = new Date(isoString);
      const now = new Date();
      const diffMs = now.getTime() - date.getTime();
      const diffMins = Math.floor(diffMs / 60000);
      const diffHours = Math.floor(diffMins / 60);
      const diffDays = Math.floor(diffHours / 24);

      if (diffMins < 1) return "Just now";
      if (diffMins < 60) return `${diffMins}m ago`;
      if (diffHours < 24) return `${diffHours}h ago`;
      if (diffDays < 7) return `${diffDays}d ago`;
      return date.toLocaleDateString();
    };

    setRelativeTime(renderRelativeTime(conversation.last_message_at || conversation.created_at));
  }, [conversation.last_message_at, conversation.created_at]);

  return (
    <div
      className={`group relative flex items-center justify-between rounded-lg p-3 text-left transition-all ${
        isActive ? "bg-blue-100" : "hover:bg-slate-100"
      }`}
    >
      <div className="min-w-0 flex-1 cursor-pointer" onClick={() => !isEditing && onSelect()}>
        {isEditing ? (
          <input
            type="text"
            className="w-full rounded border border-slate-300 px-1 py-0.5 text-sm font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-brand/40"
            value={editTitle}
            onChange={(e) => setEditTitle(e.target.value)}
            onBlur={handleBlur}
            onKeyDown={handleKeyDown}
            autoFocus
          />
        ) : (
          <>
            <span className="block truncate font-semibold text-slate-800 text-sm">{conversation.title}</span>
            <span className="mt-1 block truncate text-xs text-slate-400">
              {relativeTime}
            </span>
          </>
        )}
      </div>

      {!isEditing && (
        <div className="ml-2 flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
          <button
            type="button"
            className="rounded p-1 hover:bg-slate-200 text-slate-500 transition-colors"
            title="Rename conversation"
            onClick={(e) => {
              e.stopPropagation();
              setIsEditing(true);
            }}
          >
            ✏️
          </button>
          <button
            type="button"
            className="rounded p-1 hover:bg-rose-100 text-rose-600 transition-colors"
            title="Delete conversation"
            onClick={(e) => {
              e.stopPropagation();
              void onDelete(conversation.id);
            }}
          >
            🗑️
          </button>
        </div>
      )}
    </div>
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
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);

  // Streaming Response Animation states
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(null);
  const [streamingText, setStreamingText] = useState("");

  const activeId = active?.id;

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const streamIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const lastAssistantMessageRef = useRef<ConversationMessage | null>(null);

  const refreshList = useCallback(async () => {
    if (!workspaceId) return;
    try {
      const response = await getConversations(workspaceId);
      setConversations(response.items);
      setActive((current) =>
        current
          ? response.items.find((item) => item.id === current.id) ?? null
          : response.items[0] ?? null,
      );
    } catch {
      // ignore
    }
  }, [workspaceId]);

  useEffect(() => {
    if (!workspaceId) return;
    setConversationsLoading(true);
    getConversations(workspaceId)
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
      )
      .finally(() => setConversationsLoading(false));
  }, [workspaceId]);

  useEffect(() => {
    if (!activeId) return;
    getConversation(workspaceId, activeId)
      .then((conversation) => setMessages(conversation.messages))
      .catch((exception: unknown) =>
        setError(exception instanceof Error ? exception.message : "Unable to load messages"),
      );
  }, [activeId, workspaceId]);

  // Auto scroll to bottom
  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, streamingText]);

  // Focus textarea when changing conversations
  useEffect(() => {
    if (active && textareaRef.current) {
      textareaRef.current.focus();
    }
  }, [active, activeId]);

  async function createNew() {
    setError(null);
    try {
      const conversation = await createConversation(workspaceId);
      setConversations((items) => [conversation, ...items]);
      setActive(conversation);
      setMessages([]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create conversation");
    }
  }

  async function send(overridePrompt?: string) {
    const content = (overridePrompt !== undefined ? overridePrompt : question).trim();
    if (!active || !content || sending) return;

    setSending(true);
    setError(null);
    if (overridePrompt === undefined) {
      setQuestion("");
    }

    const optimisticId = `local-${Date.now()}`;
    const optimistic: ConversationMessage = {
      id: optimisticId,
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

    // Setup abort controller
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const response = await askConversation(
        workspaceId,
        active.id,
        content,
        debug,
        controller.signal,
      );

      // Save references
      lastAssistantMessageRef.current = response.assistant_message;

      // Start client-side typing/streaming animation simulation
      setStreamingMessageId(response.assistant_message.id);
      setStreamingText("");

      const fullText = response.assistant_message.content || "";
      const tokens = fullText.split(/(\s+)/); // split maintaining spacing tokens
      let index = 0;

      if (streamIntervalRef.current) {
        clearInterval(streamIntervalRef.current);
      }

      streamIntervalRef.current = setInterval(() => {
        if (index < tokens.length) {
          setStreamingText((prev) => prev + tokens[index]);
          index++;
        } else {
          if (streamIntervalRef.current) {
            clearInterval(streamIntervalRef.current);
          }
          // Finalize message rendering
          setMessages((items) => [
            ...items.filter((item) => item.id !== optimisticId),
            response.user_message,
            response.assistant_message,
          ]);
          setStreamingMessageId(null);
          setStreamingText("");
          setActive(response.conversation);
          void refreshList();
        }
      }, 30); // smooth token rendering pace
    } catch (exception) {
      if (exception instanceof Error && exception.name === "AbortError") {
        return;
      }
      setMessages((items) => items.filter((item) => item.id !== optimisticId));
      if (overridePrompt === undefined) {
        setQuestion(content);
      }
      setError(exception instanceof Error ? exception.message : "Unable to generate answer");
    } finally {
      if (abortControllerRef.current === controller) {
        setSending(false);
      }
    }
  }

  const handleStopGenerating = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    if (streamIntervalRef.current) {
      clearInterval(streamIntervalRef.current);
    }

    if (streamingMessageId && lastAssistantMessageRef.current) {
      const stoppedMessage: ConversationMessage = {
        ...lastAssistantMessageRef.current,
        content: streamingText || "Generation stopped.",
        status: "completed" as const,
        updated_at: new Date().toISOString(),
      };
      setMessages((items) => [
        ...items.filter((item) => item.id !== streamingMessageId),
        stoppedMessage,
      ]);
    }

    setStreamingMessageId(null);
    setStreamingText("");
    setSending(false);
  };

  const handleCopyMessage = (msgId: string, content: string) => {
    void navigator.clipboard.writeText(content);
    setCopiedMessageId(msgId);
    setTimeout(() => setCopiedMessageId(null), 2000);
  };

  const handleRegenerate = async () => {
    if (messages.length === 0 || sending) return;

    // Find the last user message
    const userMsgs = messages.filter((m) => m.role === "user");
    if (userMsgs.length === 0) return;

    const lastUserMsg = userMsgs[userMsgs.length - 1];

    // Remove the last assistant message if any
    setMessages((items) => {
      const lastIndex = items.map((i) => i.role).lastIndexOf("assistant");
      if (lastIndex !== -1) {
        return items.filter((_, idx) => idx !== lastIndex);
      }
      return items;
    });

    void send(lastUserMsg.content);
  };

  const handleDownloadOriginal = async (docTitle: string) => {
    if (!workspaceId) return;
    const foundDoc = documents.find((d) => d.title.toLowerCase() === docTitle.toLowerCase());
    if (!foundDoc) {
      alert("Original document metadata could not be fetched.");
      return;
    }
    try {
      const url = getDocumentDownloadUrl(workspaceId, foundDoc.id);
      const token = typeof window === "undefined" ? null : window.sessionStorage.getItem("policylens.dev.access-token");
      const res = await globalThis.fetch(url, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error("Download original failed");
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = foundDoc.original_filename || `${foundDoc.title}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(blobUrl);
    } catch (e) {
      alert(e instanceof Error ? e.message : "Download failed");
    }
  };

  function onComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && event.ctrlKey) {
      event.preventDefault();
      void send();
    }
  }

  async function patchActive(values: Parameters<typeof updateConversation>[2]) {
    if (!active) return;
    try {
      const updated = await updateConversation(workspaceId, active.id, values);
      setActive(updated);
      await refreshList();
    } catch {
      // ignore
    }
  }

  async function handleDeleteConfirm(id: string) {
    if (!confirm("Are you sure you want to delete this conversation?")) return;
    try {
      await deleteConversation(workspaceId, id);
      if (active?.id === id) {
        setActive(null);
      }
      await refreshList();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to delete conversation");
    }
  }

  const SUGGESTIONS = [
    { title: "Summarize uploaded documents", text: "Please summarize the core highlights of the uploaded policy documents." },
    { title: "Find security requirements", text: "What are the core security compliance requirements specified in the documentation?" },
    { title: "List compliance obligations", text: "Can you list all the audit and regulatory compliance obligations?" },
    { title: "Compare policies", text: "Compare the annual leave policy with standard industry sick leave entitlements." },
    { title: "Extract deadlines", text: "What are the critical dates, deadlines, or timelines defined in these documents?" },
  ];

  return (
    <section className="overflow-hidden rounded-2xl border bg-white shadow-sm transition-all duration-300">
      <div className="border-b p-5 bg-gradient-to-r from-slate-50 to-white">
        <h2 className="text-2xl font-bold text-ink">Ask AI Assistant</h2>
        <p className="mt-1 text-sm text-slate-500">
          Search, validate compliance, and grounded multi-turn conversations based on uploaded documents.
        </p>
      </div>

      <div className="grid min-h-[650px] lg:grid-cols-[300px_1fr]">
        {/* SIDEBAR */}
        <aside className="border-b bg-slate-50 p-4 lg:border-b-0 lg:border-r flex flex-col justify-between">
          <div className="space-y-4">
            <button
              type="button"
              className="w-full rounded-lg bg-brand hover:bg-brand/90 px-4 py-2.5 font-semibold text-white shadow transition-all focus:ring-2 focus:ring-brand/40"
              onClick={() => void createNew()}
            >
              + New Conversation
            </button>

            {conversationsLoading ? (
              <div className="space-y-2 py-4 animate-pulse">
                <div className="h-10 bg-slate-200 rounded w-full" />
                <div className="h-10 bg-slate-200 rounded w-full" />
                <div className="h-10 bg-slate-200 rounded w-full" />
              </div>
            ) : conversations.length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">No active history.</p>
            ) : (
              <div className="space-y-2 max-h-[480px] overflow-y-auto pr-1">
                {conversations.map((conversation) => (
                  <ConversationItem
                    key={conversation.id}
                    conversation={conversation}
                    isActive={active?.id === conversation.id}
                    onSelect={() => setActive(conversation)}
                    onRename={async (id, title) => {
                      await patchActive({ title });
                    }}
                    onDelete={handleDeleteConfirm}
                  />
                ))}
              </div>
            )}
          </div>

          <div className="border-t pt-3 mt-4">
            <label className="flex items-center gap-2 cursor-pointer select-none text-xs text-slate-500">
              <input
                type="checkbox"
                className="rounded text-brand focus:ring-brand"
                checked={debug}
                onChange={(event) => setDebug(event.target.checked)}
              />
              Show Safe Debug Logs
            </label>
          </div>
        </aside>

        {/* ACTIVE CONVERSATION BOX */}
        <div className="flex min-w-0 flex-col bg-slate-50/30">
          {active ? (
            <>
              {/* Header Details */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b bg-white px-5 py-3 shadow-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="font-bold text-slate-800 truncate">{active.title}</span>
                </div>
                <div className="flex items-center gap-2">
                  <select
                    aria-label="Retrieval strategy"
                    className="rounded-lg border bg-white px-2.5 py-1.5 text-xs focus:ring-2 focus:ring-brand/30 outline-none"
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
                  <label className="flex items-center gap-1.5 text-xs text-slate-600 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      className="rounded text-brand focus:ring-brand"
                      checked={active.query_rewrite_enabled}
                      onChange={(event) =>
                        void patchActive({ query_rewrite_enabled: event.target.checked })
                      }
                    />
                    Rewrite query
                  </label>
                </div>
              </div>

              {/* Message List */}
              <div className="flex-1 space-y-4 overflow-y-auto p-5 max-h-[500px]">
                {messages.length === 0 && (
                  <div className="py-8 text-center space-y-4">
                    <p className="text-sm font-semibold text-slate-500">
                      Ask a policy question or pick one of these suggestions to begin:
                    </p>
                    <div className="grid gap-3 sm:grid-cols-2 max-w-2xl mx-auto px-4">
                      {SUGGESTIONS.map((s) => (
                        <button
                          key={s.title}
                          type="button"
                          className="rounded-xl border border-slate-200 bg-white p-4 text-left hover:border-brand hover:shadow-md transition-all active:scale-[0.98]"
                          onClick={() => void send(s.text)}
                        >
                          <span className="block font-bold text-sm text-slate-800">{s.title}</span>
                          <span className="block text-xs text-slate-500 mt-1">{s.text}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {messages.map((message) => (
                  <div key={message.id} className="space-y-1">
                    <article
                      className={`max-w-3xl rounded-2xl p-4 shadow-sm relative group ${
                        message.role === "user"
                          ? "ml-auto bg-brand text-white"
                          : message.status === "failed"
                            ? "bg-rose-50 text-rose-700 border border-rose-100"
                            : "bg-white border border-slate-100 text-slate-800"
                      }`}
                    >
                      {message.role === "assistant" ? (
                        <div className="prose max-w-none">
                          <MarkdownRenderer
                            text={message.content || ""}
                            citations={message.citations}
                            onCitation={setSelectedSource}
                          />
                        </div>
                      ) : (
                        <p className="whitespace-pre-wrap text-sm leading-relaxed">{message.content}</p>
                      )}

                      {/* Controls overlay for assistant answers */}
                      {message.role === "assistant" && message.content && (
                        <div className="mt-3 pt-2.5 border-t border-slate-100 flex items-center justify-between text-xs text-slate-400">
                          <span>
                            {message.model_name || "AI"} · {message.evidence_status ? `${message.evidence_status} evidence` : "validated"}
                          </span>
                          <div className="flex gap-2">
                            <button
                              type="button"
                              className="px-2 py-1 rounded hover:bg-slate-100 hover:text-slate-800 transition-colors"
                              onClick={() => handleCopyMessage(message.id, message.content)}
                            >
                              {copiedMessageId === message.id ? "Copied!" : "📋 Copy"}
                            </button>
                            <button
                              type="button"
                              className="px-2 py-1 rounded hover:bg-slate-100 hover:text-slate-800 transition-colors"
                              onClick={handleRegenerate}
                            >
                              🔄 Regenerate
                            </button>
                          </div>
                        </div>
                      )}
                    </article>
                  </div>
                ))}

                {/* Streaming / Typing response card */}
                {streamingMessageId && (
                  <article className="max-w-3xl rounded-2xl p-4 shadow-sm bg-white border border-slate-100 text-slate-800 space-y-2">
                    <div className="prose max-w-none">
                      <MarkdownRenderer
                        text={streamingText}
                        citations={[]}
                        onCitation={setSelectedSource}
                      />
                      <span className="inline-block w-1.5 h-4 bg-brand ml-1 animate-pulse" />
                    </div>
                  </article>
                )}

                <div ref={messagesEndRef} />
              </div>

              {/* COMPOSER ROW */}
              <div className="border-t bg-white p-4">
                {error && (
                  <div className="mb-3 rounded-lg bg-rose-50 border border-rose-100 p-3.5 text-sm text-rose-700 flex justify-between items-center">
                    <span>{error}</span>
                    <button
                      type="button"
                      className="rounded bg-rose-600 px-3 py-1 font-semibold text-white hover:bg-rose-700 text-xs"
                      onClick={() => void send(question)}
                    >
                      Retry
                    </button>
                  </div>
                )}

                <div className="flex gap-3 relative">
                  <textarea
                    ref={textareaRef}
                    className="min-h-[75px] max-h-[220px] flex-1 resize-none rounded-xl border border-slate-200 p-3 text-sm focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20 transition-all leading-normal"
                    value={question}
                    maxLength={2000}
                    disabled={active.status !== "active"}
                    onChange={(event) => setQuestion(event.target.value)}
                    onKeyDown={onComposerKeyDown}
                    placeholder={
                      active.status === "archived"
                        ? "Reopen this conversation to continue"
                        : "Ask a follow-up question… (Ctrl + Enter to send)"
                    }
                  />

                  <div className="flex flex-col justify-end gap-2">
                    {/* Character limit counter */}
                    <span className="text-[10px] text-right text-slate-400 self-end pr-1">
                      {question.length}/2000
                    </span>

                    {sending ? (
                      <button
                        type="button"
                        className="rounded-lg bg-rose-600 px-5 py-2.5 font-semibold text-white hover:bg-rose-700 transition-all text-xs"
                        onClick={handleStopGenerating}
                      >
                        ⏹️ Stop
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="rounded-lg bg-brand hover:bg-brand/90 px-5 py-2.5 font-semibold text-white disabled:opacity-40 transition-all text-xs"
                        disabled={!question.trim() || active.status !== "active"}
                        onClick={() => void send()}
                      >
                        Send
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="grid flex-1 place-items-center p-8 text-center text-slate-400">
              <div className="space-y-2">
                <p className="font-bold text-ink">No active conversation</p>
                <p className="text-sm">Create one or select from history on the sidebar to get started.</p>
                <button
                  type="button"
                  className="rounded-lg bg-brand hover:bg-brand/90 px-4 py-2 font-semibold text-white mt-2"
                  onClick={() => void createNew()}
                >
                  Create Conversation
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* CITATION / SOURCE DRAWER VIEWER */}
      {selectedSource && (
        <div className="fixed inset-0 z-50 flex justify-end">
          {/* Glass background overlay */}
          <div
            className="absolute inset-0 bg-black/30 backdrop-blur-xs transition-opacity"
            onClick={() => setSelectedSource(null)}
          />

          {/* Drawer container panel */}
          <div className="relative w-full max-w-md bg-white p-6 shadow-2xl flex flex-col h-full z-10 transition-transform transform translate-x-0 border-l border-slate-200">
            <div className="flex items-center justify-between border-b pb-4">
              <h3 className="text-lg font-bold text-ink flex items-center gap-2">
                📄 Source Citation Details
              </h3>
              <button
                type="button"
                className="text-slate-400 hover:text-slate-600 text-xl font-bold p-1 rounded-full hover:bg-slate-100 transition-colors"
                onClick={() => setSelectedSource(null)}
              >
                ✕
              </button>
            </div>

            <div className="flex-1 overflow-y-auto space-y-5 py-4">
              <div>
                <span className="text-xs font-bold text-slate-400 uppercase tracking-wide">Document Name</span>
                <p className="text-sm font-semibold text-slate-800">{selectedSource.document_title}</p>
              </div>

              <div>
                <span className="text-xs font-bold text-slate-400 uppercase tracking-wide">File Information</span>
                <p className="text-sm text-slate-600">
                  {selectedSource.original_filename} (Chunk {selectedSource.chunk_index + 1})
                </p>
              </div>

              <div>
                <span className="text-xs font-bold text-slate-400 uppercase tracking-wide">Page Coverage</span>
                <p className="text-sm text-slate-600">
                  Page {selectedSource.page_start ?? "—"}
                  {selectedSource.page_end && selectedSource.page_end !== selectedSource.page_start
                    ? `–${selectedSource.page_end}`
                    : ""}
                </p>
              </div>

              <div>
                <span className="text-xs font-bold text-slate-400 uppercase tracking-wide">Scores & Method</span>
                <div className="mt-1 grid grid-cols-2 gap-2 bg-slate-50 p-2.5 rounded-lg text-xs text-slate-600">
                  <span>Relevance: {selectedSource.relevance_score?.toFixed(3) ?? "n/a"}</span>
                  <span>Reranker: {selectedSource.reranker_score?.toFixed(3) ?? "n/a"}</span>
                  <span className="col-span-2">Retrieval: {selectedSource.retrieval_method}</span>
                </div>
              </div>

              <div className="border-t pt-3">
                <span className="text-xs font-bold text-slate-400 uppercase tracking-wide">Quoted Evidence Content</span>
                <p className="mt-2 rounded-lg border border-blue-100 bg-blue-50/50 p-4 text-sm text-slate-700 leading-relaxed font-mono whitespace-pre-wrap">
                  {selectedSource.quoted_text}
                </p>
              </div>
            </div>

            <div className="border-t pt-4 flex gap-3">
              <button
                type="button"
                className="flex-1 rounded-lg border border-slate-300 hover:bg-slate-50 py-2.5 font-semibold text-slate-700 transition-colors text-sm"
                onClick={() => setSelectedSource(null)}
              >
                Close details
              </button>
              <button
                type="button"
                className="flex-1 rounded-lg bg-brand hover:bg-brand/90 py-2.5 font-semibold text-white transition-colors text-sm"
                onClick={() => handleDownloadOriginal(selectedSource.document_title)}
              >
                📥 Download Original
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
