"use client";

import { AlertCircle, BarChart3, Play, RefreshCw, RotateCcw, Users } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type ModelMetrics = {
  model_mode: string;
  min_records_required: number;
  total_records: number;
  selected_count: number;
  unselected_count: number;
  cv_roc_auc: number | null;
  cv_brier_score: number | null;
  coefficients: Record<string, number>;
  contains_sample_data: boolean;
  illustrative_notice: string;
};

type RoleConfig = {
  role_id: number;
  company_name: string;
  title: string;
  open_seats: number;
  default_seats: number;
};

type MatchedPair = {
  student: {
    roll_number: string;
    full_name: string;
    branch: string;
    cgpa: number;
  };
  role: {
    role_id: number;
    company_name: string;
    title: string;
  };
  probability: number;
  chance_pct: number;
};

type AllocationResult = {
  matched_pairs: MatchedPair[];
  total_matched: number;
  total_utility: number;
  unplaced_students: Array<{
    roll_number: string;
    full_name: string;
    branch: string;
    cgpa: number;
  }>;
  unfilled_seats: Array<{
    role_id: number;
    company_name: string;
    title: string;
    open_seats: number;
    filled: number;
    remaining: number;
  }>;
  roles_config: RoleConfig[];
  total_students: number;
  total_seats: number;
  model_mode: string;
  simulation_only_notice: string;
};

export default function FacultyModelAndSimulatorPage() {
  const [metrics, setMetrics] = useState<ModelMetrics | null>(null);
  const [allocation, setAllocation] = useState<AllocationResult | null>(null);
  const [seatCaps, setSeatCaps] = useState<Record<number, number>>({});
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSimulation = useCallback(async (overrides: Record<number, number>) => {
    setSimulating(true);
    setError(null);
    try {
      const res = await apiFetch<AllocationResult>("/api/faculty/simulator/allocate", {
        method: "POST",
        body: JSON.stringify({ seat_overrides: overrides }),
      });
      setAllocation(res);
      const nextCaps: Record<number, number> = {};
      for (const r of res.roles_config) {
        nextCaps[r.role_id] = r.open_seats;
      }
      setSeatCaps(nextCaps);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed");
    } finally {
      setSimulating(false);
    }
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [m, sim] = await Promise.all([
        apiFetch<ModelMetrics>("/api/faculty/model/metrics"),
        apiFetch<AllocationResult>("/api/faculty/simulator/allocate", {
          method: "POST",
          body: JSON.stringify({ seat_overrides: {} }),
        }),
      ]);
      setMetrics(m);
      setAllocation(sim);
      const initialCaps: Record<number, number> = {};
      for (const r of sim.roles_config) {
        initialCaps[r.role_id] = r.default_seats;
      }
      setSeatCaps(initialCaps);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Faculty access required");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  function resetSeatOverrides() {
    if (!allocation) return;
    const defaults: Record<number, number> = {};
    for (const r of allocation.roles_config) {
      defaults[r.role_id] = r.default_seats;
    }
    setSeatCaps(defaults);
    runSimulation({});
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="faculty-simulator" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold tracking-tight">
              Selection Model Quality &amp; MCMF Seat Allocator
            </h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Inspect global LogisticRegression cross-validated metrics and run pure Min-Cost Max-Flow
              allocation simulations.
            </p>
          </div>
          <Link
            href="/faculty"
            className="px-4 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold"
          >
            Back to Faculty Console
          </Link>
        </div>

        {loading && (
          <div className="p-8 rounded-lg border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-lowest dark:bg-dark-surface-container animate-pulse">
            Training global selection model &amp; running initial allocation...
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-lg bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container p-4 text-[14px] flex flex-wrap items-center justify-between gap-3"
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="w-5 h-5 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
            <div className="flex gap-3">
              <button
                type="button"
                onClick={loadAll}
                className="inline-flex items-center gap-1.5 underline font-semibold"
              >
                <RefreshCw className="w-4 h-4" aria-hidden="true" />
                Retry
              </button>
              <Link href="/login/faculty" className="underline font-semibold">
                Faculty Login
              </Link>
            </div>
          </div>
        )}

        {/* Model Quality Card */}
        {metrics && (
          <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <BarChart3 className="w-5 h-5 text-light-primary dark:text-dark-primary" aria-hidden="true" />
                <h2 className="text-[18px] font-semibold">Global Selection Model Quality</h2>
              </div>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary">
                {metrics.model_mode}
              </span>
            </div>

            <div className="rounded-md bg-light-amber-container/70 dark:bg-dark-amber-container/50 text-light-on-amber-container dark:text-dark-on-amber-container p-3 text-[13px]">
              <strong>Note:</strong> {metrics.illustrative_notice}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div className="p-3.5 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  Training Records
                </div>
                <div className="text-[22px] font-bold tabular-nums">{metrics.total_records}</div>
                <div className="text-[11px] text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">
                  {metrics.selected_count} selected · {metrics.unselected_count} unselected
                </div>
              </div>
              <div className="p-3.5 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  5-Fold CV ROC-AUC
                </div>
                <div className="text-[22px] font-bold tabular-nums text-light-primary dark:text-dark-primary">
                  {metrics.cv_roc_auc !== null ? metrics.cv_roc_auc.toFixed(4) : "Fallback"}
                </div>
              </div>
              <div className="p-3.5 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  5-Fold CV Brier Score
                </div>
                <div className="text-[22px] font-bold tabular-nums">
                  {metrics.cv_brier_score !== null ? metrics.cv_brier_score.toFixed(4) : "Fallback"}
                </div>
              </div>
              <div className="p-3.5 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  Standardized Coefs
                </div>
                <div className="text-[11px] font-mono mt-1 space-y-0.5">
                  {Object.entries(metrics.coefficients).length > 0
                    ? Object.entries(metrics.coefficients).map(([k, v]) => (
                        <div key={k}>
                          {k}: <strong>{v}</strong>
                        </div>
                      ))
                    : "Calibrated fit_score"}
                </div>
              </div>
            </div>
          </section>
        )}

        {/* MCMF Seat Allocation Simulator */}
        {allocation && (
          <section className="flex flex-col gap-6">
            <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <Users className="w-5 h-5 text-light-primary dark:text-dark-primary" aria-hidden="true" />
                  <div>
                    <h2 className="text-[18px] font-semibold">
                      Min-Cost Max-Flow Seat Allocation Simulator
                    </h2>
                    <p className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      {allocation.simulation_only_notice}
                    </p>
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={resetSeatOverrides}
                    disabled={simulating}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold"
                  >
                    <RotateCcw className="w-4 h-4" aria-hidden="true" />
                    Reset Defaults
                  </button>
                  <button
                    type="button"
                    onClick={() => runSimulation(seatCaps)}
                    disabled={simulating}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold disabled:opacity-60"
                  >
                    <Play className="w-4 h-4" aria-hidden="true" />
                    {simulating ? "Simulating..." : "Run Simulation"}
                  </button>
                </div>
              </div>

              {/* KPI Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                <div className="p-3.5 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                  <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Matched Students
                  </div>
                  <div className="text-[24px] font-bold tabular-nums text-light-primary dark:text-dark-primary">
                    {allocation.total_matched} / {allocation.total_students}
                  </div>
                </div>
                <div className="p-3.5 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                  <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Total Expected Utility
                  </div>
                  <div className="text-[24px] font-bold tabular-nums">
                    {allocation.total_utility.toFixed(2)}
                  </div>
                </div>
                <div className="p-3.5 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                  <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Unplaced Students
                  </div>
                  <div className="text-[24px] font-bold tabular-nums">
                    {allocation.unplaced_students.length}
                  </div>
                </div>
                <div className="p-3.5 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                  <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Roles w/ Unfilled Seats
                  </div>
                  <div className="text-[24px] font-bold tabular-nums">
                    {allocation.unfilled_seats.length}
                  </div>
                </div>
              </div>

              {/* Editable Seat Caps */}
              <div>
                <h3 className="text-[14px] font-semibold mb-2">
                  Simulated Seat Caps (Edit for this simulation only)
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 max-h-[260px] overflow-y-auto pr-1">
                  {allocation.roles_config.map((r) => (
                    <div
                      key={r.role_id}
                      className="flex items-center justify-between gap-2 p-2.5 rounded bg-light-surface-container-low dark:bg-dark-surface-container-high text-[12px]"
                    >
                      <div className="truncate">
                        <div className="font-semibold truncate">{r.company_name}</div>
                        <div className="text-light-on-surface-variant dark:text-dark-on-surface-variant truncate">
                          {r.title}
                        </div>
                      </div>
                      <input
                        type="number"
                        min={0}
                        max={100}
                        aria-label={`Seats for ${r.company_name} ${r.title}`}
                        value={seatCaps[r.role_id] ?? r.open_seats}
                        onChange={(e) =>
                          setSeatCaps((prev) => ({
                            ...prev,
                            [r.role_id]: Math.max(0, Number(e.target.value)),
                          }))
                        }
                        className="w-16 rounded px-2 py-1 text-right tabular-nums bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant"
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Matched Pairs + Unplaced / Unfilled */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              <div className="lg:col-span-7 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
                <h3 className="text-[16px] font-semibold mb-3">
                  Matched Pairs ({allocation.matched_pairs.length})
                </h3>
                <div className="max-h-[420px] overflow-y-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-light-outline-variant dark:border-dark-outline-variant">
                      <tr>
                        <th className="py-2 pr-3 font-semibold">Student</th>
                        <th className="py-2 pr-3 font-semibold">Branch / CGPA</th>
                        <th className="py-2 pr-3 font-semibold">Assigned Role</th>
                        <th className="py-2 text-right font-semibold">Prob</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                      {allocation.matched_pairs.map((m) => (
                        <tr key={`${m.student.roll_number}-${m.role.role_id}`}>
                          <td className="py-2 pr-3 font-medium">
                            {m.student.full_name}{" "}
                            <span className="text-[11px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                              ({m.student.roll_number})
                            </span>
                          </td>
                          <td className="py-2 pr-3 tabular-nums">
                            {m.student.branch} · {m.student.cgpa}
                          </td>
                          <td className="py-2 pr-3">
                            {m.role.company_name} — {m.role.title}
                          </td>
                          <td className="py-2 text-right font-semibold text-light-primary dark:text-dark-primary tabular-nums">
                            {m.chance_pct.toFixed(1)}%
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="lg:col-span-5 flex flex-col gap-5">
                <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
                  <h3 className="text-[16px] font-semibold mb-2">
                    Unplaced Students ({allocation.unplaced_students.length})
                  </h3>
                  {allocation.unplaced_students.length === 0 ? (
                    <p className="text-[13px] text-light-primary dark:text-dark-primary">
                      All students were matched!
                    </p>
                  ) : (
                    <ul className="text-[12px] space-y-1 max-h-[180px] overflow-y-auto">
                      {allocation.unplaced_students.map((s) => (
                        <li key={s.roll_number}>
                          <strong>{s.roll_number}</strong> · {s.full_name} ({s.branch}, CGPA {s.cgpa})
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
                  <h3 className="text-[16px] font-semibold mb-2">
                    Unfilled Seats ({allocation.unfilled_seats.length} roles)
                  </h3>
                  {allocation.unfilled_seats.length === 0 ? (
                    <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Zero unfilled seats remaining.
                    </p>
                  ) : (
                    <ul className="text-[12px] space-y-1 max-h-[180px] overflow-y-auto">
                      {allocation.unfilled_seats.map((u) => (
                        <li key={u.role_id}>
                          <strong>
                            {u.company_name} — {u.title}:
                          </strong>{" "}
                          {u.remaining} left (filled {u.filled}/{u.open_seats})
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
