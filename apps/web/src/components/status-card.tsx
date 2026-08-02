import type { ServiceStatus } from "@/types/health";

interface StatusCardProps {
  label: string;
  status: ServiceStatus | "checking";
}

const statusStyles = {
  healthy: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  degraded: "bg-amber-50 text-amber-700 ring-amber-600/20",
  unavailable: "bg-rose-50 text-rose-700 ring-rose-600/20",
  checking: "bg-slate-100 text-slate-600 ring-slate-500/20",
};

export function StatusCard({ label, status }: StatusCardProps) {
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <p className="text-sm font-medium text-slate-500">{label}</p>
      <div className="mt-4 flex items-center gap-3">
        <span
          aria-hidden="true"
          className={`h-2.5 w-2.5 rounded-full ${
            status === "healthy"
              ? "bg-emerald-500"
              : status === "degraded"
                ? "bg-amber-500"
              : status === "unavailable"
                ? "bg-rose-500"
                : "animate-pulse bg-slate-400"
          }`}
        />
        <span
          className={`rounded-full px-3 py-1 text-sm font-semibold capitalize ring-1 ring-inset ${statusStyles[status]}`}
        >
          {status}
        </span>
      </div>
    </article>
  );
}
