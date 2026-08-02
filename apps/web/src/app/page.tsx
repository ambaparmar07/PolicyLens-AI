import { HealthDashboard } from "@/components/health-dashboard";
import { DocumentManager } from "@/components/document-manager";
import { AuthShell } from "@/components/auth-shell";

export default function Home() {
  return <AuthShell>
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col justify-center px-6 py-16">
      <div className="mx-auto max-w-2xl text-center">
        <p className="mb-4 text-sm font-semibold uppercase tracking-[0.2em] text-brand">
          Policy intelligence
        </p>
        <h1 className="text-5xl font-bold tracking-tight text-ink sm:text-6xl">
          PolicyLens AI
        </h1>
        <p className="mt-6 text-lg leading-8 text-slate-600">
          Grounded answers from your company policy documents, with exact citations.
        </p>
      </div>
      <HealthDashboard />
      <DocumentManager />
    </main>
  </AuthShell>;
}
