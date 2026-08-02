"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { setAuthToken } from "@/lib/api";

const developmentUsers = [
  ["dev-owner", "Owner"],
  ["dev-admin", "Admin"],
  ["dev-member", "Member"],
  ["dev-viewer", "Viewer"],
] as const;

function safeNext(value: string | null): string {
  return value?.startsWith("/") && !value.startsWith("//") ? value : "/";
}

function SignInForm() {
  const search = useSearchParams();
  const provider = process.env.NEXT_PUBLIC_AUTH_PROVIDER ?? "development";
  const next = safeNext(search.get("next"));

  function developmentSignIn(token: string) {
    setAuthToken(token);
    window.location.replace(next);
  }

  return (
    <main className="mx-auto grid min-h-screen max-w-lg place-items-center px-6">
      <section className="w-full rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-widest text-brand">PolicyLens AI</p>
        <h1 className="mt-3 text-3xl font-bold text-ink">Sign in</h1>
        {provider === "development" ? (
          <>
            <p className="mt-3 rounded bg-amber-50 p-3 text-sm text-amber-900">
              Development authentication is active. Never enable this provider in production.
            </p>
            <div className="mt-6 grid grid-cols-2 gap-3">
              {developmentUsers.map(([token, label]) => (
                <button
                  className="rounded-lg border border-slate-300 px-4 py-3 text-sm font-semibold hover:border-brand hover:text-brand"
                  key={token}
                  onClick={() => developmentSignIn(token)}
                >
                  {label}
                </button>
              ))}
            </div>
          </>
        ) : (
          <a
            className="mt-6 block rounded-lg bg-brand px-4 py-3 text-center font-semibold text-white"
            href={process.env.NEXT_PUBLIC_AUTH_SIGN_IN_URL ?? "/api/auth/login"}
          >
            Continue with your identity provider
          </a>
        )}
      </section>
    </main>
  );
}

export default function SignInPage() {
  return (
    <Suspense fallback={<main className="grid min-h-screen place-items-center">Loading sign in...</main>}>
      <SignInForm />
    </Suspense>
  );
}
