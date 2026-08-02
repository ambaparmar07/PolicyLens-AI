"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/auth-shell";
import {
  createWorkspaceInvitation,
  getWorkspaceInvitations,
  getWorkspaceMembers,
  removeWorkspaceMember,
  revokeWorkspaceInvitation,
  updateWorkspaceMember,
} from "@/lib/api";
import type {
  WorkspaceInvitation,
  WorkspaceMember,
  WorkspaceRole,
} from "@/types/identity";

const roles: WorkspaceRole[] = ["admin", "member", "viewer"];

export function WorkspaceAccessPanel({ workspaceId }: { workspaceId: string }) {
  const { can, user } = useAuth();
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [invitations, setInvitations] = useState<WorkspaceInvitation[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<WorkspaceRole>("member");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    if (!workspaceId || !can("workspace.manage_members")) return;
    const [memberResult, invitationResult] = await Promise.all([
      getWorkspaceMembers(workspaceId),
      getWorkspaceInvitations(workspaceId),
    ]);
    setMembers(memberResult.items);
    setInvitations(invitationResult.items);
  }, [can, workspaceId]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void refresh().catch((error: unknown) =>
        setMessage(error instanceof Error ? error.message : "Unable to load access settings"),
      );
    }, 0);
    return () => window.clearTimeout(timer);
  }, [refresh]);

  if (!can("workspace.manage_members")) return null;

  async function invite(event: FormEvent) {
    event.preventDefault();
    try {
      const created = await createWorkspaceInvitation(workspaceId, email, role);
      setEmail("");
      setMessage(
        created.acceptance_url
          ? `Development invitation: ${created.acceptance_url}`
          : "Invitation created.",
      );
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Invitation failed");
    }
  }

  return (
    <section className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="text-2xl font-bold text-ink">Workspace access</h2>
      <p className="mt-1 text-sm text-slate-500">
        Manage roles, suspended access, and expiring invitations.
      </p>
      {message && <p role="status" className="mt-4 break-all rounded bg-slate-50 p-3 text-sm">{message}</p>}

      <form className="mt-5 flex flex-wrap gap-3" onSubmit={invite}>
        <input
          aria-label="Invitation email"
          className="min-w-64 flex-1 rounded border border-slate-300 px-3 py-2"
          onChange={(event) => setEmail(event.target.value)}
          placeholder="colleague@example.com"
          required
          type="email"
          value={email}
        />
        <select
          aria-label="Invitation role"
          className="rounded border border-slate-300 px-3 py-2"
          onChange={(event) => setRole(event.target.value as WorkspaceRole)}
          value={role}
        >
          {roles.map((item) => <option key={item}>{item}</option>)}
        </select>
        <button className="rounded bg-brand px-4 py-2 font-semibold text-white">Invite</button>
      </form>

      <div className="mt-6 space-y-3">
        {members.map((member) => (
          <article className="flex flex-wrap items-center justify-between gap-3 rounded border p-3" key={member.id}>
            <div>
              <p className="font-semibold">{member.user.display_name ?? member.user.email}</p>
              <p className="text-xs text-slate-500">{member.user.email} · {member.status}</p>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label={`Role for ${member.user.email}`}
                className="rounded border px-2 py-1 text-sm"
                disabled={member.user.id === user.id && member.role === "owner"}
                onChange={(event) => void updateWorkspaceMember(
                  workspaceId,
                  member.id,
                  { role: event.target.value as WorkspaceRole },
                ).then(refresh).catch((error: Error) => setMessage(error.message))}
                value={member.role}
              >
                <option value="owner">owner</option>
                {roles.map((item) => <option key={item}>{item}</option>)}
              </select>
              {member.status === "suspended" ? (
                <button className="text-sm text-emerald-700" onClick={() => void updateWorkspaceMember(workspaceId, member.id, { status: "active" }).then(refresh)}>Reactivate</button>
              ) : (
                <button className="text-sm text-amber-700" onClick={() => void updateWorkspaceMember(workspaceId, member.id, { status: "suspended" }).then(refresh)}>Suspend</button>
              )}
              <button className="text-sm text-rose-700" onClick={() => void removeWorkspaceMember(workspaceId, member.id).then(refresh)}>Remove</button>
            </div>
          </article>
        ))}
      </div>

      <h3 className="mt-7 font-bold">Pending invitations</h3>
      <div className="mt-2 space-y-2">
        {invitations.filter((item) => item.status === "pending").map((item) => (
          <div className="flex items-center justify-between rounded bg-slate-50 p-3 text-sm" key={item.id}>
            <span>{item.email} · {item.role} · expires {new Date(item.expires_at).toLocaleString()}</span>
            <button className="text-rose-700" onClick={() => void revokeWorkspaceInvitation(workspaceId, item.id).then(refresh)}>Revoke</button>
          </div>
        ))}
      </div>
    </section>
  );
}
