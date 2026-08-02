"use client";

import { useCallback, useEffect, useState } from "react";

import {
  getEvaluationRuns,
  runEvaluation,
  setEvaluationBaseline,
} from "@/lib/api";
import type { EvaluationRun } from "@/types/evaluations";

export function EvaluationDashboard({ workspaceId }: { workspaceId: string }) {
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<EvaluationRun | null>(null);
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const response = await getEvaluationRuns();
      setRuns(response.items);
      setEnabled(true);
    } catch {
      // A 404 is the intended production behavior when developer endpoints are disabled.
      setEnabled(false);
    }
  }, []);

  useEffect(() => {
    getEvaluationRuns()
      .then((response) => {
        setRuns(response.items);
        setEnabled(true);
      })
      .catch(() => {
        setEnabled(false);
      });
  }, []);

  if (!enabled) return null;

  async function execute() {
    setBusy(true);
    setMessage("Running deterministic golden evaluation…");
    try {
      const run = await runEvaluation(workspaceId);
      setSelected(run);
      setMessage(`Evaluation ${run.status}: ${run.passed_examples} passed.`);
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Evaluation failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-8 rounded-2xl border border-indigo-100 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-indigo-600">
            Developer quality lab
          </p>
          <h2 className="mt-1 text-2xl font-bold text-ink">RAG evaluation</h2>
          <p className="mt-1 text-sm text-slate-500">
            Deterministic CI gates, regression baselines, and advisory quality signals.
          </p>
        </div>
        <button
          type="button"
          disabled={busy || !workspaceId}
          onClick={() => void execute()}
          className="rounded-lg bg-indigo-600 px-4 py-2 font-semibold text-white disabled:opacity-50"
        >
          {busy ? "Evaluating…" : "Run deterministic evaluation"}
        </button>
      </div>
      {message && <p role="status" className="mt-4 rounded-lg bg-slate-50 p-3 text-sm">{message}</p>}
      <div className="mt-5 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead><tr className="border-b text-slate-500">
            <th className="p-2">Run</th><th>Status</th><th>Dataset</th>
            <th>Examples</th><th>Created</th><th>Actions</th>
          </tr></thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id} className="border-b border-slate-100">
                <td className="p-2 font-mono text-xs">{run.id.slice(0, 8)}</td>
                <td>
                  <span className={run.status === "passed" ? "text-emerald-700" : "text-rose-700"}>
                    {run.status}{run.is_baseline ? " · baseline" : ""}
                  </span>
                </td>
                <td>{run.dataset_version}</td>
                <td>{run.passed_examples}/{run.total_examples}</td>
                <td>{new Date(run.created_at).toLocaleString()}</td>
                <td className="space-x-3">
                  <button className="text-indigo-600 underline" onClick={() => setSelected(run)}>
                    Inspect
                  </button>
                  {run.status === "passed" && !run.is_baseline && (
                    <button
                      className="text-indigo-600 underline"
                      onClick={async () => {
                        await setEvaluationBaseline(run.id);
                        await refresh();
                      }}
                    >
                      Set baseline
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {selected && (
        <div className="mt-5 grid gap-4 lg:grid-cols-2">
          <div className="rounded-xl bg-slate-50 p-4">
            <h3 className="font-semibold">Overall metrics</h3>
            <dl className="mt-2 space-y-1 text-sm">
              {Object.entries(selected.summary_metrics_json).map(([name, value]) => (
                <div key={name} className="flex justify-between gap-4">
                  <dt>{name}</dt><dd>{Number(value).toFixed(3)}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="rounded-xl bg-slate-50 p-4">
            <h3 className="font-semibold">Threshold failures</h3>
            <ul className="mt-2 space-y-1 text-sm text-rose-700">
              {selected.threshold_results_json.filter((item) => !item.passed).map((item) => (
                <li key={item.metric}>{item.metric}: {item.reason}</li>
              ))}
              {selected.threshold_results_json.every((item) => item.passed) && (
                <li className="text-emerald-700">All configured thresholds passed.</li>
              )}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}
