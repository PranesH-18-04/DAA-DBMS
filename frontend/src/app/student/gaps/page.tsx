"use client";

import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  FolderGit2,
  GitBranch,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type CatalogRole = {
  id: number;
  company_name: string;
  title: string;
  domain: string;
  ctc_min_lpa: number;
  ctc_max_lpa: number;
};

type SkillComparison = {
  skill_id: number;
  skill_name: string;
  category: string;
  required_level: number;
  current_level: number;
  deficit: number;
  weight: number;
  status: "met" | "partial" | "missing";
};

type RoleGap = {
  role_id: number;
  company_name: string;
  role_title: string;
  domain: string;
  ctc_min_lpa: number;
  ctc_max_lpa: number;
  eligible: boolean;
  eligibility_reasons: string[];
  skill_coverage: number;
  all_requirements_met: boolean;
  skill_comparisons: SkillComparison[];
  missing_skills: SkillComparison[];
  partial_deficits: SkillComparison[];
  weak_courses: Array<{
    course_code: string;
    course_name: string;
    related_skill_name: string;
    grade_points: number;
  }>;
  suggested_projects: Array<{
    skill_id: number;
    skill_name: string;
    priority_score: number;
    project_idea: string;
  }>;
  related_roles: Array<{
    role_id: number;
    company_name: string;
    title: string;
    relation_weight: number;
    reason: string;
    eligible: boolean;
    skill_coverage: number;
  }>;
  top_experience_topics: Array<{ topic: string; count: number }>;
};

type RecommendedRole = {
  role_id: number;
  company_name: string;
  role_title: string;
  domain: string;
  eligible: boolean;
  skill_coverage: number;
  is_target: boolean;
};

type GapsPayload = {
  student_branch: string;
  student_cgpa: number;
  student_active_backlogs: number;
  target_gaps: RoleGap[];
  top_recommended_roles: RecommendedRole[];
};

export default function StudentSkillGapsPage() {
  const [roles, setRoles] = useState<CatalogRole[]>([]);
  const [selectedRoleId, setSelectedRoleId] = useState<string>("");
  const [data, setData] = useState<GapsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyRoleId, setBusyRoleId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadGaps = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cat, gaps] = await Promise.all([
        apiFetch<{ roles: CatalogRole[] }>("/api/student/skills-catalog"),
        apiFetch<GapsPayload>("/api/student/skill-gaps?top_k=5"),
      ]);
      setRoles(cat.roles);
      if (cat.roles.length > 0 && !selectedRoleId) {
        setSelectedRoleId(String(cat.roles[0].id));
      }
      setData(gaps);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load skill gaps");
    } finally {
      setLoading(false);
    }
  }, [selectedRoleId]);

  useEffect(() => {
    loadGaps();
  }, [loadGaps]);

  async function handleAddTarget(roleId: number) {
    setBusyRoleId(roleId);
    setError(null);
    try {
      await apiFetch(`/api/student/targets/${roleId}`, { method: "POST" });
      await loadGaps();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add target role");
    } finally {
      setBusyRoleId(null);
    }
  }

  async function handleRemoveTarget(roleId: number) {
    setBusyRoleId(roleId);
    setError(null);
    try {
      await apiFetch(`/api/student/targets/${roleId}`, { method: "DELETE" });
      await loadGaps();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove target role");
    } finally {
      setBusyRoleId(null);
    }
  }

  const targetIds = new Set((data?.target_gaps || []).map((g) => g.role_id));

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="student-gaps" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        {/* Header & Target Role Picker */}
        <section className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold tracking-tight">Skill Gap Analyzer</h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              {data
                ? `${data.student_branch} · CGPA ${data.student_cgpa.toFixed(2)} · ${data.student_active_backlogs} active backlogs`
                : "Compare required skills against your current profile"}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Select company role to target"
              value={selectedRoleId}
              onChange={(e) => setSelectedRoleId(e.target.value)}
              className="rounded px-3 py-2 text-[14px] bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant min-w-[260px]"
            >
              {roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.company_name} — {r.title} ({r.ctc_min_lpa}–{r.ctc_max_lpa} LPA)
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!selectedRoleId || busyRoleId !== null}
              onClick={() => handleAddTarget(Number(selectedRoleId))}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold disabled:opacity-60"
            >
              <Plus className="w-4 h-4" aria-hidden="true" />
              Add Target Role
            </button>
          </div>
        </section>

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
                onClick={loadGaps}
                className="inline-flex items-center gap-1.5 underline font-semibold"
              >
                <RefreshCw className="w-4 h-4" aria-hidden="true" />
                Retry
              </button>
              <Link href="/login/student" className="underline font-semibold">
                Student Login
              </Link>
            </div>
          </div>
        )}

        {loading && !data && (
          <div className="space-y-4">
            {[1, 2].map((i) => (
              <div
                key={i}
                className="h-56 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant animate-pulse"
              />
            ))}
          </div>
        )}

        {data && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Target Role Gap Cards */}
            <div className="lg:col-span-8 flex flex-col gap-6">
              {data.target_gaps.length === 0 ? (
                <div className="rounded-lg border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-lowest dark:bg-dark-surface-container p-8 text-center">
                  <p className="text-[15px] font-semibold mb-1">No target roles selected yet</p>
                  <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Pick a company role above or add one from the Top Skill Matches sidebar.
                  </p>
                </div>
              ) : (
                data.target_gaps.map((gap) => (
                  <article
                    key={gap.role_id}
                    className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-5"
                  >
                    {/* Card Header */}
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="text-[20px] font-bold">
                            {gap.company_name} — {gap.role_title}
                          </h2>
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${
                              gap.eligible
                                ? "bg-light-primary/15 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary"
                                : "bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container"
                            }`}
                          >
                            {gap.eligible ? (
                              <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
                            ) : (
                              <XCircle className="w-3.5 h-3.5" aria-hidden="true" />
                            )}
                            {gap.eligible ? "Eligible" : "Ineligible"}
                          </span>
                          {gap.all_requirements_met && (
                            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container">
                              Ready
                            </span>
                          )}
                        </div>
                        <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
                          {gap.domain} · {gap.ctc_min_lpa}–{gap.ctc_max_lpa} LPA · Skill Coverage:{" "}
                          <strong className="tabular-nums">
                            {Math.round(gap.skill_coverage * 100)}%
                          </strong>
                        </p>
                      </div>

                      <button
                        type="button"
                        disabled={busyRoleId === gap.role_id}
                        onClick={() => handleRemoveTarget(gap.role_id)}
                        className="inline-flex items-center gap-1 text-[12px] font-semibold text-light-error dark:text-dark-error hover:underline"
                      >
                        <Trash2 className="w-4 h-4" aria-hidden="true" />
                        Remove
                      </button>
                    </div>

                    {/* Eligibility Gaps */}
                    {!gap.eligible && gap.eligibility_reasons.length > 0 && (
                      <div className="rounded-md bg-light-error-container/70 dark:bg-dark-error-container/50 text-light-on-error-container dark:text-dark-on-error-container p-3 text-[13px] flex flex-col gap-1">
                        <div className="font-semibold flex items-center gap-1.5">
                          <AlertTriangle className="w-4 h-4" aria-hidden="true" />
                          Eligibility Gaps
                        </div>
                        <ul className="list-disc pl-5 space-y-0.5">
                          {gap.eligibility_reasons.map((r, idx) => (
                            <li key={idx}>{r}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {/* Required vs Current Skill Bars */}
                    <div className="flex flex-col gap-3">
                      <h3 className="text-[14px] font-semibold">Required vs Current Skills</h3>
                      {gap.skill_comparisons.length === 0 ? (
                        <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                          No specific technical skill levels are gated for this role.
                        </p>
                      ) : (
                        <div className="flex flex-col gap-2.5">
                          {gap.skill_comparisons.map((sk) => {
                            const reqPct = (sk.required_level / 5) * 100;
                            const curPct = (sk.current_level / 5) * 100;
                            const barColor =
                              sk.status === "met"
                                ? "bg-light-primary dark:bg-dark-primary"
                                : sk.status === "partial"
                                ? "bg-light-amber dark:bg-dark-amber"
                                : "bg-light-error dark:bg-dark-error";
                            return (
                              <div key={sk.skill_id} className="flex flex-col gap-1">
                                <div className="flex items-center justify-between text-[13px]">
                                  <span className="font-medium">
                                    {sk.skill_name}{" "}
                                    <span className="text-[11px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                                      (wt {Math.round(sk.weight * 100)}%)
                                    </span>
                                  </span>
                                  <span className="tabular-nums text-[12px] font-semibold">
                                    You: {sk.current_level}/5 · Required: {sk.required_level}/5
                                  </span>
                                </div>
                                <div className="relative h-2.5 w-full rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-high overflow-hidden">
                                  <div
                                    className="absolute inset-y-0 left-0 bg-light-outline/25 dark:bg-dark-outline/25"
                                    style={{ width: `${reqPct}%` }}
                                    title={`Required level ${sk.required_level}/5`}
                                  />
                                  <div
                                    className={`relative h-full rounded-full ${barColor}`}
                                    style={{ width: `${curPct}%` }}
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>

                    {/* Missing Skills & Weak Courses */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <div className="rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high p-3.5">
                        <div className="text-[12px] font-semibold mb-2">
                          Missing &amp; Partial Skills
                        </div>
                        {gap.missing_skills.length === 0 && gap.partial_deficits.length === 0 ? (
                          <p className="text-[12px] text-light-primary dark:text-dark-primary font-medium">
                            You meet every required skill level.
                          </p>
                        ) : (
                          <div className="flex flex-wrap gap-1.5">
                            {gap.missing_skills.map((m) => (
                              <span
                                key={m.skill_id}
                                className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container"
                              >
                                Missing: {m.skill_name} (0/{m.required_level})
                              </span>
                            ))}
                            {gap.partial_deficits.map((p) => (
                              <span
                                key={p.skill_id}
                                className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container"
                              >
                                Boost: {p.skill_name} ({p.current_level}/{p.required_level})
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      <div className="rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high p-3.5">
                        <div className="text-[12px] font-semibold mb-2">Weak Related Courses (&lt; 7.5)</div>
                        {gap.weak_courses.length === 0 ? (
                          <p className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                            No weak related courses flagged.
                          </p>
                        ) : (
                          <ul className="text-[12px] space-y-1">
                            {gap.weak_courses.map((wc, idx) => (
                              <li key={idx}>
                                <strong>{wc.course_code}</strong> ({wc.course_name}) —{" "}
                                <span className="tabular-nums font-semibold">
                                  {wc.grade_points.toFixed(1)}/10
                                </span>{" "}
                                [{wc.related_skill_name}]
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>

                    {/* Suggested Projects */}
                    {gap.suggested_projects.length > 0 && (
                      <div className="rounded-md border border-light-outline-variant dark:border-dark-outline-variant p-4">
                        <div className="text-[13px] font-semibold mb-2 flex items-center gap-1.5">
                          <FolderGit2 className="w-4 h-4 text-light-primary dark:text-dark-primary" aria-hidden="true" />
                          Suggested Starter Projects
                        </div>
                        <ul className="space-y-1.5 text-[13px]">
                          {gap.suggested_projects.map((sp) => (
                            <li key={sp.skill_id}>
                              <strong>{sp.skill_name}:</strong> {sp.project_idea}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {/* Top Frequent Company Topics from Approved Experiences */}
                    {gap.top_experience_topics && gap.top_experience_topics.length > 0 && (
                      <div className="rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high p-3.5">
                        <div className="text-[12px] font-semibold mb-2">
                          Most Asked Topics at {gap.company_name} (Approved Experiences)
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {gap.top_experience_topics.map((tp) => (
                            <span
                              key={tp.topic}
                              className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary tabular-nums"
                            >
                              {tp.topic} ({tp.count})
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Weighted Related Roles */}
                    {gap.related_roles.length > 0 && (
                      <div className="rounded-md border border-light-outline-variant dark:border-dark-outline-variant p-4">
                        <div className="text-[13px] font-semibold mb-2 flex items-center gap-1.5">
                          <GitBranch className="w-4 h-4 text-light-amber dark:text-dark-amber" aria-hidden="true" />
                          Related Roles (Weighted Overlap)
                        </div>
                        <div className="flex flex-col gap-2">
                          {gap.related_roles.map((rr) => (
                            <div
                              key={rr.role_id}
                              className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded bg-light-surface-container-low dark:bg-dark-surface-container-high text-[12px]"
                            >
                              <div>
                                <div className="font-semibold">
                                  {rr.company_name} — {rr.title}{" "}
                                  <span className="text-light-primary dark:text-dark-primary tabular-nums">
                                    ({Math.round(rr.relation_weight * 100)}% related ·{" "}
                                    {Math.round(rr.skill_coverage * 100)}% skill fit)
                                  </span>
                                </div>
                                <div className="text-light-on-surface-variant dark:text-dark-on-surface-variant">
                                  {rr.reason}
                                </div>
                              </div>
                              {!targetIds.has(rr.role_id) && (
                                <button
                                  type="button"
                                  disabled={busyRoleId === rr.role_id}
                                  onClick={() => handleAddTarget(rr.role_id)}
                                  className="px-2.5 py-1 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-semibold"
                                >
                                  + Target
                                </button>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </article>
                ))
              )}
            </div>

            {/* Sidebar: Top Skill-Matched Roles (Inverted Index + Min-Heap) */}
            <aside className="lg:col-span-4 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-4">
              <div className="flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-light-primary dark:text-dark-primary" aria-hidden="true" />
                <div>
                  <h2 className="text-[16px] font-semibold">Top Skill Matches</h2>
                  <p className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Ranked via Inverted Index + O(n log k) Min-Heap
                  </p>
                </div>
              </div>

              <div className="flex flex-col gap-3">
                {data.top_recommended_roles.map((rec) => (
                  <div
                    key={rec.role_id}
                    className="p-3 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high flex flex-col gap-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-[14px] font-semibold">{rec.company_name}</div>
                        <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                          {rec.role_title}
                        </div>
                      </div>
                      <span className="text-[12px] font-bold text-light-primary dark:text-dark-primary tabular-nums">
                        {Math.round(rec.skill_coverage * 100)}%
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[11px]">
                      <span
                        className={
                          rec.eligible
                            ? "text-light-primary dark:text-dark-primary font-semibold"
                            : "text-light-error dark:text-dark-error font-semibold"
                        }
                      >
                        {rec.eligible ? "Eligible" : "Check eligibility"}
                      </span>
                      {rec.is_target ? (
                        <span className="text-light-on-surface-variant dark:text-dark-on-surface-variant font-semibold">
                          In targets
                        </span>
                      ) : (
                        <button
                          type="button"
                          disabled={busyRoleId === rec.role_id}
                          onClick={() => handleAddTarget(rec.role_id)}
                          className="underline font-semibold text-light-primary dark:text-dark-primary"
                        >
                          + Add target
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </aside>
          </div>
        )}
      </main>
    </div>
  );
}
