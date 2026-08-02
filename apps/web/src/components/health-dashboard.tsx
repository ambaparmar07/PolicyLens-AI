"use client";

import { useEffect, useState } from "react";

import { getHealth } from "@/lib/api";
import type { HealthResponse } from "@/types/health";

import { StatusCard } from "./status-card";

export function HealthDashboard() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [hasError, setHasError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then((response) => {
        setHealth(response);
        setHasError(false);
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name !== "AbortError") {
          setHasError(true);
        }
      });
    return () => controller.abort();
  }, []);

  const fallback = hasError ? "unavailable" : "checking";

  return (
    <section aria-label="System health" className="mt-12">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatusCard label="API connection" status={health?.api ?? fallback} />
        <StatusCard label="PostgreSQL" status={health?.postgresql ?? fallback} />
        <StatusCard label="Weaviate" status={health?.weaviate ?? fallback} />
      </div>
      {health && (
        <p className="mt-5 text-center text-sm text-slate-500">
          Application version {health.version}
        </p>
      )}
      {hasError && (
        <p role="alert" className="mt-5 text-center text-sm text-rose-700">
          The API is unreachable. Confirm the backend is running on port 8000.
        </p>
      )}
    </section>
  );
}

