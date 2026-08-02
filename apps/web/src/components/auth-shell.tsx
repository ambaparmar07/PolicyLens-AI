"use client";

import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useRouter } from "next/navigation";

import { createWorkspace, getAuthToken, getCurrentUser, setAuthToken } from "@/lib/api";
import type { CurrentMembership, CurrentUser, Permission } from "@/types/identity";

interface AuthContextValue {
  user: CurrentUser;
  activeMembership: CurrentMembership | null;
  setActiveWorkspace: (workspaceId: string) => void;
  can: (permission: Permission) => boolean;
  signOut: () => void;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthShell");
  return context;
}

export function AuthShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState("");

  const loadSession = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const current = await getCurrentUser();
      if (current.status !== "active") {
        setError("Your account is not active. Contact a workspace owner.");
        setUser(null);
        return;
      }
      setUser(current);
      const remembered = window.sessionStorage.getItem("policylens.active-workspace");
      const selected =
        current.memberships.find((item) => item.workspace_id === remembered) ??
        current.memberships[0];
      setActiveWorkspaceId(selected?.workspace_id ?? "");
    } catch (caught) {
      setUser(null);
      if (getAuthToken()) {
        setError(caught instanceof Error ? caught.message : "Authentication failed");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadSession(), 0);
    return () => window.clearTimeout(timer);
  }, [loadSession]);

  const signOut = useCallback(() => {
    setAuthToken(null);
    window.sessionStorage.removeItem("policylens.active-workspace");
    setUser(null);
    setActiveWorkspaceId("");
    router.replace("/sign-in");
  }, [router]);

  function setActiveWorkspace(workspaceId: string) {
    window.sessionStorage.setItem("policylens.active-workspace", workspaceId);
    setActiveWorkspaceId(workspaceId);
  }

  async function createNewWorkspace() {
    const name = window.prompt("Workspace name")?.trim();
    if (!name) return;
    const suggested = name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "");
    const slug = window.prompt("Workspace URL slug", suggested)?.trim();
    if (!slug) return;
    const workspace = await createWorkspace(name, slug);
    await loadSession();
    setActiveWorkspace(workspace.id);
  }

  const activeMembership =
    user?.memberships.find((item) => item.workspace_id === activeWorkspaceId) ?? null;
  const value = useMemo<AuthContextValue | null>(
    () =>
      user
        ? {
            user,
            activeMembership,
            setActiveWorkspace,
            can: (permission) =>
              Boolean(activeMembership?.permissions.includes(permission)),
            signOut,
            refreshSession: loadSession,
          }
        : null,
    [user, activeMembership, loadSession, signOut],
  );

  if (loading) {
    return <main className="grid min-h-screen place-items-center">Loading session...</main>;
  }
  if (!user || !value) return <main className="grid min-h-screen place-items-center px-6 text-center"><div><p className="text-rose-700">{error ?? "Authentication required"}</p><a className="mt-4 inline-block text-brand underline" href="/sign-in">Return to sign in</a></div></main>;

  return (
    <AuthContext.Provider value={value}>
      {user.development_auth && (
        <div className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-xs font-semibold text-amber-900">
          Development authentication is active
        </div>
      )}
      <header className="flex items-center justify-between border-b bg-white px-6 py-3">
        <div>
          <p className="font-semibold">{user.display_name ?? user.email}</p>
          <p className="text-xs text-slate-500">{activeMembership?.role ?? "No workspace"}</p>
        </div>
        <div className="flex items-center gap-3">
          <select
            aria-label="Active workspace"
            className="rounded border border-slate-300 px-3 py-2 text-sm"
            onChange={(event) => setActiveWorkspace(event.target.value)}
            value={activeWorkspaceId}
          >
            {user.memberships.map((membership) => (
              <option key={membership.id} value={membership.workspace_id}>
                {membership.workspace_name} ({membership.role})
              </option>
            ))}
          </select>
          <button
            className="text-sm font-semibold text-brand"
            onClick={() => void createNewWorkspace()}
          >
            Create workspace
          </button>
          <button className="text-sm font-semibold text-slate-600" onClick={signOut}>
            Sign out
          </button>
        </div>
      </header>
      {children}
    </AuthContext.Provider>
  );
}
