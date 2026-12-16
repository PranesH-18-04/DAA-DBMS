"use client";

import { useEffect, useState } from "react";

type HealthResponse = {
  status: string;
  app: string;
  database_connected: boolean;
  pgvector_enabled: boolean;
  signup_domains_configured: boolean;
  llm_provider: string;
};

export default function PhaseOneHome() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((data: HealthResponse) => setHealth(data))
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-30 bg-light-surface-container-lowest border-b border-light-outline-variant">
        <div className="max-w-[1280px] mx-auto px-6 py-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center justify-center w-9 h-9 rounded-md bg-light-primary text-light-on-primary">
              <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                school
              </span>
            </span>
            <span className="text-[18px] font-semibold tracking-tight">PlaceWise</span>
            <span className="ml-2 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-amber-container text-light-on-amber-container">
              SAMPLE MODE · PHASE 1
            </span>
          </div>
          <span className="text-[13px] font-medium text-light-on-surface-variant">
            Foundation &amp; Schema Shell
          </span>
        </div>
      </header>

      <main className="max-w-[1280px] w-full mx-auto px-6 py-12 flex flex-col gap-6">
        <div className="rounded-lg bg-light-surface-container-lowest border border-light-outline-variant p-6">
          <h1 className="text-[28px] font-semibold tracking-tight mb-2">
            PlaceWise — Phase 1 Foundation
          </h1>
          <p className="text-light-on-surface-variant text-[15px] mb-6">
            PostgreSQL + pgvector schema, RLS locks, Alembic migrations, deterministic SAMPLE seed,
            and same-origin <code>/api/*</code> Next.js proxy are initialized.
          </p>

          <div className="rounded-md bg-light-surface-container-low border border-light-outline-variant p-4 text-[14px]">
            <div className="font-semibold mb-2">Backend Proxy Health (/api/health)</div>
            {health ? (
              <ul className="space-y-1 tabular-nums">
                <li>Status: <span className="font-semibold text-light-primary">{health.status}</span></li>
                <li>Database Connected: <strong>{String(health.database_connected)}</strong></li>
                <li>pgvector Enabled: <strong>{String(health.pgvector_enabled)}</strong></li>
                <li>Signup Domain Gate Active: <strong>{String(health.signup_domains_configured)}</strong></li>
                <li>LLM Provider: <strong>{health.llm_provider}</strong></li>
              </ul>
            ) : error ? (
              <p className="text-light-error">
                Backend unreachable ({error}). Start FastAPI on port 8000 to verify live DB health.
              </p>
            ) : (
              <p className="text-light-on-surface-variant">Checking /api/health...</p>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
