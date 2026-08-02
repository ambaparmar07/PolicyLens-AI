"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { acceptWorkspaceInvitation } from "@/lib/api";

export function InvitationAcceptance() {
  const token = useSearchParams().get("token") ?? "";
  const [state, setState] = useState<"idle" | "working" | "success" | "error">("idle");
  const [message, setMessage] = useState("");

  async function accept() {
    if (!token) {
      setState("error");
      setMessage("This invitation link is invalid.");
      return;
    }
    setState("working");
    try {
      const result = await acceptWorkspaceInvitation(token);
      setState("success");
      setMessage("Invitation accepted. Opening your workspace…");
      window.setTimeout(() => window.location.replace("/"), 800);
      document.cookie = `policylens_active_workspace=${result.workspace_id}; Path=/; SameSite=Lax`;
    } catch (error) {
      setState("error");
      setMessage(error instanceof Error ? error.message : "Invitation could not be accepted");
    }
  }

  return (
    <main className="mx-auto grid min-h-[70vh] max-w-xl place-items-center px-6">
      <section className="w-full rounded-2xl border bg-white p-8 shadow-sm">
        <h1 className="text-3xl font-bold">Join workspace</h1>
        <p className="mt-2 text-slate-600">Confirm this invitation using your authenticated email.</p>
        {message && <p role="status" className={`mt-4 rounded p-3 text-sm ${state === "error" ? "bg-rose-50 text-rose-700" : "bg-emerald-50 text-emerald-700"}`}>{message}</p>}
        {state !== "success" && (
          <button className="mt-6 rounded bg-brand px-4 py-2 font-semibold text-white disabled:opacity-50" disabled={state === "working"} onClick={() => void accept()}>
            {state === "working" ? "Accepting…" : "Accept invitation"}
          </button>
        )}
      </section>
    </main>
  );
}
