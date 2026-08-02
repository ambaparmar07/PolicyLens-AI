"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { askDocuments, getAnswerHistory, getSavedAnswer } from "@/lib/api";
import type {
  AnswerCitation,
  AnswerHistoryItem,
  DocumentMetadata,
  GroundedAnswer,
  RetrievalStrategy,
} from "@/types/documents";

interface AnswerPanelProps {
  workspaceId: string;
  documents: DocumentMetadata[];
}

function AnswerText({
  answer,
  citations,
  onCitation,
}: {
  answer: string;
  citations: AnswerCitation[];
  onCitation: (citation: AnswerCitation) => void;
}) {
  const citationMap = useMemo(
    () => new Map(citations.map((citation) => [citation.citation_id, citation])),
    [citations],
  );
  return (
    <p className="whitespace-pre-wrap leading-7 text-slate-800">
      {answer.split(/(\[C\d+\])/g).map((part, index) => {
        const match = part.match(/^\[(C\d+)\]$/);
        const source = match ? citationMap.get(match[1]) : undefined;
        return source ? (
          <button
            key={`${part}-${index}`}
            type="button"
            className="mx-0.5 rounded bg-blue-100 px-1.5 py-0.5 font-semibold text-brand hover:bg-blue-200"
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

export function AnswerPanel({ workspaceId, documents }: AnswerPanelProps) {
  const [question, setQuestion] = useState("");
  const [strategy, setStrategy] = useState<RetrievalStrategy>("hybrid_reranked");
  const [selectedDocuments, setSelectedDocuments] = useState<string[]>([]);
  const [rewrite, setRewrite] = useState(false);
  const [debug, setDebug] = useState(false);
  const [answer, setAnswer] = useState<GroundedAnswer | null>(null);
  const [selectedSource, setSelectedSource] = useState<AnswerCitation | null>(null);
  const [history, setHistory] = useState<AnswerHistoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refreshHistory = useCallback(async () => {
    if (!workspaceId) return;
    const response = await getAnswerHistory(workspaceId);
    setHistory(response.items);
  }, [workspaceId]);

  useEffect(() => {
    if (!workspaceId) return;
    void getAnswerHistory(workspaceId)
      .then((response) => setHistory(response.items))
      .catch(() => setHistory([]));
  }, [workspaceId]);

  async function ask() {
    if (!question.trim() || !workspaceId) return;
    setLoading(true);
    setError(null);
    setSelectedSource(null);
    try {
      const response = await askDocuments(
        workspaceId,
        question,
        strategy,
        selectedDocuments,
        rewrite,
        debug,
      );
      setAnswer(response);
      await refreshHistory();
    } catch (exception) {
      setError(exception instanceof Error ? exception.message : "Answer generation failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="rounded-2xl border bg-white p-6 shadow-sm">
      <h2 className="text-2xl font-bold text-ink">Ask documents</h2>
      <p className="mt-1 text-sm text-slate-500">
        Answers are shown only after evidence, citation, and groundedness validation.
      </p>
      <textarea
        className="mt-5 min-h-28 w-full rounded-lg border border-slate-300 p-4"
        value={question}
        maxLength={2000}
        onChange={(event) => setQuestion(event.target.value)}
        placeholder="How many annual leave days are provided?"
      />
      <div className="mt-3 flex flex-wrap gap-3">
        <select
          className="rounded-lg border border-slate-300 px-3 py-2"
          value={strategy}
          onChange={(event) => setStrategy(event.target.value as RetrievalStrategy)}
        >
          <option value="hybrid_reranked">Hybrid + reranking</option>
          <option value="hybrid">Hybrid</option>
          <option value="semantic">Semantic</option>
          <option value="keyword">Keyword</option>
        </select>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input
            type="checkbox"
            checked={rewrite}
            onChange={(event) => setRewrite(event.target.checked)}
          />
          Rewrite query
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input
            type="checkbox"
            checked={debug}
            onChange={(event) => setDebug(event.target.checked)}
          />
          Debug
        </label>
        <button
          type="button"
          disabled={loading || !question.trim()}
          className="ml-auto rounded-lg bg-brand px-5 py-2 font-semibold text-white disabled:opacity-50"
          onClick={() => void ask()}
        >
          {loading ? "Retrieving and validating..." : "Ask"}
        </button>
      </div>
      <div className="mt-3 flex flex-wrap gap-3">
        {documents.filter((item) => item.status === "ready").map((document) => (
          <label key={document.id} className="flex items-center gap-2 text-xs text-slate-600">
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
      {error && <p className="mt-4 rounded-lg bg-rose-50 p-3 text-rose-700">{error}</p>}
      {answer && (
        <article
          className={`mt-6 rounded-xl border p-5 ${
            answer.status === "insufficient_evidence"
              ? "border-amber-200 bg-amber-50"
              : answer.status === "conflicting_evidence"
                ? "border-orange-200 bg-orange-50"
                : "border-emerald-200 bg-emerald-50"
          }`}
        >
          <p className="mb-3 text-xs font-bold uppercase tracking-wide text-slate-500">
            {answer.status.replaceAll("_", " ")} · {answer.evidence_status} evidence
          </p>
          <AnswerText
            answer={answer.answer}
            citations={answer.citations}
            onCitation={setSelectedSource}
          />
          {answer.claims.length > 1 && (
            <div className="mt-4 space-y-2 border-t border-slate-200 pt-4">
              <p className="text-xs font-bold uppercase tracking-wide text-slate-500">
                Validated claims
              </p>
              {answer.claims.map((claim) => (
                <p key={claim.claim_id} className="text-sm text-slate-700">
                  {claim.answer_part_id ? `${claim.answer_part_id.replaceAll("_", " ")}: ` : ""}
                  {claim.text}
                </p>
              ))}
            </div>
          )}
          {answer.debug && (
            <details className="mt-4 text-xs text-slate-600">
              <summary className="cursor-pointer font-semibold">Safe debug details</summary>
              <pre className="mt-2 overflow-auto whitespace-pre-wrap">
                {JSON.stringify(answer.debug, null, 2)}
              </pre>
            </details>
          )}
        </article>
      )}
      {selectedSource && (
        <aside className="mt-4 rounded-xl border border-blue-200 bg-blue-50 p-5">
          <div className="flex justify-between gap-4">
            <div>
              <p className="font-bold text-ink">
                [{selectedSource.citation_id}] {selectedSource.document_title}
              </p>
              <p className="text-xs text-slate-600">
                {selectedSource.original_filename} · {selectedSource.section_title ?? "No section"} ·
                Page {selectedSource.page_start ?? "—"}
                {selectedSource.page_end &&
                selectedSource.page_end !== selectedSource.page_start
                  ? `–${selectedSource.page_end}`
                  : ""} · Chunk {selectedSource.chunk_index + 1}
              </p>
            </div>
            <button type="button" onClick={() => setSelectedSource(null)}>Close</button>
          </div>
          <p className="mt-4 whitespace-pre-wrap text-sm text-slate-700">
            {selectedSource.quoted_text}
          </p>
          <p className="mt-3 text-xs text-slate-500">
            Relevance {selectedSource.relevance_score?.toFixed(3) ?? "n/a"} · Reranker{" "}
            {selectedSource.reranker_score?.toFixed(3) ?? "n/a"} ·{" "}
            {selectedSource.retrieval_method}
          </p>
        </aside>
      )}
      <div className="mt-8">
        <h3 className="font-bold text-ink">Answer history</h3>
        <div className="mt-3 grid gap-2">
          {history.map((item) => (
            <button
              key={item.id}
              type="button"
              className="rounded-lg border p-3 text-left hover:bg-slate-50"
              onClick={async () => {
                setAnswer(await getSavedAnswer(workspaceId, item.id));
                setSelectedSource(null);
              }}
            >
              <span className="font-medium text-ink">{item.question}</span>
              <span className="mt-1 block truncate text-xs text-slate-500">
                {item.answer_status.replaceAll("_", " ")} · {item.evidence_status ?? "pending"} ·{" "}
                {item.model_name ?? "pending"} · {new Date(item.created_at).toLocaleString()}
              </span>
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
