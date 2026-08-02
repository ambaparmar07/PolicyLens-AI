import Link from "next/link";

export default function UnauthorizedPage() {
  return (
    <main className="mx-auto grid min-h-screen max-w-xl place-items-center px-6 text-center">
      <section>
        <p className="text-sm font-semibold uppercase tracking-widest text-rose-600">Access denied</p>
        <h1 className="mt-3 text-4xl font-bold">You cannot open this workspace resource</h1>
        <p className="mt-4 text-slate-600">Ask a workspace owner to review your membership and role.</p>
        <Link className="mt-6 inline-block text-brand underline" href="/">Return to PolicyLens</Link>
      </section>
    </main>
  );
}
