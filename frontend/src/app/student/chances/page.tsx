"use client";

import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Info,
  RefreshCw,
  Sparkles,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type ActionableSkill = {
  skill_id: number;
  skill_name: string;
  current_level: number;
  required_level: number;
  needs_boost: boolean;
};

type ChanceItem = {
  role_id: number;
  company_name: string;
  role_title: string;
  domain: string;
  ctc_min_lpa: number;
  ctc_max_lpa: number;
  eligible: boolean;
  eligibility_reasons: string[];
  probability: number;
  chance_pct: number;
  skill_fit_score: number;
  skill_coverage: number;
  role_difficulty: number;
  factor_breakdown: {
    skill_coverage: number;
    course_score: number;
    project_score: number;
    interest_score: number;
    cgpa_norm: number;
    role_difficulty: number;
  };
  actionable_skills: ActionableSkill[];
};

type ChancesResponse = {
  model_mode: string;
  estimate_notice: string;
  contains_sample_data: boolean;
  illustrative_notice: string;
  ranked_chances: ChanceItem[];
};

type WhatIfResult = {
  role_id: number;
  skill_id: number;
  skill_name: string;
  current_level: number;
  simulated_level: number;
  eligible: boolean;
  baseline_chance_pct: number;
  simulated_chance_pct: number;
  delta_pct: number;
};

export default function StudentChancesPage() {
  const [data, setData] = useState<ChancesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedSkillByRole, setSelectedSkillByRole] = useState<Record<number, number>>({});
  const [whatIfByRole, setWhatIfByRole] = useState<Record<number, WhatIfResult>>({});
  const [simulatingRoleId, setSimulatingRoleId] = useState<number | null>(null);

  const loadChances = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<ChancesResponse>("/api/student/chances?top_k=15");
      setData(res);
      const defaults: Record<number, number> = {};
      for (const item of res.ranked_chances) {
        const boostTarget =
          item.actionable_skills.find((s) => s.needs_boost) || item.actionable_skills[0];
        if (boostTarget) {
          defaults[item.role_id] = boostTarget.skill_id;
        }
      }
      setSelectedSkillByRole(defaults);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load selection chances");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadChances();
  }, [loadChances]);

  async function runWhatIf(roleId: number) {
    const skillId = selectedSkillByRole[roleId];
    if (!skillId) return;
    setSimulatingRoleId(roleId);
    setError(null);
    try {
      const res = await apiFetch<WhatIfResult>("/api/student/chances/what-if", {
        method: "POST",
        body: JSON.stringify({ role_id: roleId, skill_id: skillId }),
      });
      setWhatIfByRole((prev) => ({ ...prev, [roleId]: res }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "What-if simulation failed");
    } finally {
      setSimulatingRoleId(null);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="student-chances" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <section className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container">
                <Info className="w-3.5 h-3.5" aria-hidden="true" />
                {data?.estimate_notice || "Estimate, not a guarantee"}
              </span>
              {data && (
                <span className="inline-flex px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary">
                  Model: {data.model_mode}
                </span>
              )}
            </div>
            <h1 className="text-[28px] font-bold tracking-tight">Ranked Selection Chances</h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Top-k ranked roles via min-heap over eligibility gate, shared skill-fit pipeline, and
              calibrated selection probability.
            </p>
          </div>
          <Link
            href="/student/gaps"
            className="px-4 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold"
          >
            Back to Skill Gaps
          </Link>
        </section>

        {data?.illustrative_notice && (
          <div className="rounded-lg border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-high p-3.5 text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
            {data.illustrative_notice}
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
            <button
              type="button"
              onClick={loadChances}
              className="inline-flex items-center gap-1.5 underline font-semibold"
            >
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
              Retry
            </button>
          </div>
        )}

        {loading && !data && (
          <div className="space-y-4">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-44 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant animate-pulse"
              />
            ))}
          </div>
        )}

        {data && (
          <div className="flex flex-col gap-5">
            {data.ranked_chances.map((item, idx) => {
              const wif = whatIfByRole[item.role_id];
              return (
                <article
                  key={item.role_id}
                  className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[12px] font-bold text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">
                          #{idx + 1}
                        </span>
                        <h2 className="text-[20px] font-bold">
                          {item.company_name} — {item.role_title}
                        </h2>
                        <span
                          className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${
                            item.eligible
                              ? "bg-light-primary/15 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary"
                              : "bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container"
                          }`}
                        >
                          {item.eligible ? (
                            <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
                          ) : (
                            <XCircle className="w-3.5 h-3.5" aria-hidden="true" />
                          )}
                          {item.eligible ? "Eligible" : "Ineligible"}
                        </span>
                      </div>
                      <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
                        {item.domain} · {item.ctc_min_lpa}–{item.ctc_max_lpa} LPA · Skill Fit:{" "}
                        <strong className="tabular-nums">
                          {Math.round(item.skill_fit_score * 100)}%
                        </strong>
                      </p>
                    </div>

                    <div className="text-right">
                      <div
                        className={`text-[28px] font-bold tabular-nums ${
                          item.eligible
                            ? "text-light-primary dark:text-dark-primary"
                            : "text-light-error dark:text-dark-error"
                        }`}
                      >
                        {item.eligible ? `${item.chance_pct.toFixed(1)}%` : "0.0%"}
                      </div>
                      <div className="text-[11px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        Estimate · Not a guarantee
                      </div>
                    </div>
                  </div>

                  {!item.eligible && item.eligibility_reasons.length > 0 && (
                    <div className="rounded-md bg-light-error-container/70 dark:bg-dark-error-container/50 text-light-on-error-container dark:text-dark-on-error-container p-3 text-[13px]">
                      <div className="font-semibold flex items-center gap-1.5 mb-1">
                        <AlertTriangle className="w-4 h-4" aria-hidden="true" />
                        0% Chance — Eligibility Gate Failed
                      </div>
                      <ul className="list-disc pl-5 space-y-0.5">
                        {item.eligibility_reasons.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Factor Breakdown */}
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-[12px]">
                    {[
                      ["Skill Coverage", item.factor_breakdown.skill_coverage],
                      ["Courses", item.factor_breakdown.course_score],
                      ["Projects", item.factor_breakdown.project_score],
                      ["Interest Match", item.factor_breakdown.interest_score],
                      ["CGPA Norm", item.factor_breakdown.cgpa_norm],
                      ["Role Difficulty", item.factor_breakdown.role_difficulty],
                    ].map(([label, val]) => (
                      <div
                        key={String(label)}
                        className="p-2.5 rounded bg-light-surface-container-low dark:bg-dark-surface-container-high"
                      >
                        <div className="text-light-on-surface-variant dark:text-dark-on-surface-variant">
                          {label}
                        </div>
                        <div className="font-bold tabular-nums mt-0.5">
                          {Math.round(Number(val) * 100)}%
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Pure What-If Simulator */}
                  {item.actionable_skills.length > 0 && (
                    <div className="rounded-md border border-light-outline-variant dark:border-dark-outline-variant p-3.5 flex flex-wrap items-center justify-between gap-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <Sparkles
                          className="w-4 h-4 text-light-amber dark:text-dark-amber"
                          aria-hidden="true"
                        />
                        <span className="text-[13px] font-semibold">What-If Simulator:</span>
                        <select
                          aria-label={`Select skill to simulate for ${item.role_title}`}
                          value={selectedSkillByRole[item.role_id] || ""}
                          onChange={(e) =>
                            setSelectedSkillByRole((prev) => ({
                              ...prev,
                              [item.role_id]: Number(e.target.value),
                            }))
                          }
                          className="rounded px-2.5 py-1 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                        >
                          {item.actionable_skills.map((sk) => (
                            <option key={sk.skill_id} value={sk.skill_id}>
                              {sk.skill_name} (you: {sk.current_level} → req: {sk.required_level})
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          disabled={simulatingRoleId === item.role_id}
                          onClick={() => runWhatIf(item.role_id)}
                          className="px-3 py-1 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[12px] font-semibold disabled:opacity-60"
                        >
                          {simulatingRoleId === item.role_id ? "Simulating..." : "Simulate Boost"}
                        </button>
                      </div>

                      {wif && (
                        <div className="inline-flex items-center gap-2 text-[13px] font-semibold tabular-nums">
                          <span>
                            Gain {wif.skill_name} ({wif.current_level} → {wif.simulated_level}):
                          </span>
                          <span>{wif.baseline_chance_pct.toFixed(1)}%</span>
                          <ArrowRight className="w-4 h-4" aria-hidden="true" />
                          <span className="text-light-primary dark:text-dark-primary">
                            {wif.simulated_chance_pct.toFixed(1)}% (
                            {wif.delta_pct >= 0 ? `+${wif.delta_pct.toFixed(1)}` : wif.delta_pct.toFixed(1)}
                            %)
                          </span>
                        </div>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
