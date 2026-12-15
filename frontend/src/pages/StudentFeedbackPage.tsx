import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  BookOpen,
  Compass,
  FolderGit2,
  Lightbulb,
  Sparkles,
  Target,
} from "lucide-react";
import { api } from "../api/client";
import { StudentAvatar } from "../components/StudentAvatar";
import { Badge, Card, EmptyState, ErrorState, LoadingState } from "../components/UiPrimitives";
import type { CategoryKind, StudentSummary } from "../types/api";

type RecommendData = Awaited<ReturnType<typeof api.getStudentRecommendations>>;
type FeedbackData = Awaited<ReturnType<typeof api.getStudentFeedback>>;

function BreakdownBar({
  label,
  value,
  weight,
  colorClass,
}: {
  label: string;
  value: number;
  weight: string;
  colorClass: string;
}) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-zinc-600 dark:text-zinc-300">
          {label} <span className="text-zinc-400">({weight})</span>
        </span>
        <span className="font-mono font-medium tabular-nums text-zinc-900 dark:text-zinc-100">
          {pct}%
        </span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
        <div className={`h-full rounded-full ${colorClass}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function StudentFeedbackPage({
  category,
  initialStudentId,
}: {
  category: CategoryKind;
  initialStudentId: number | null;
}) {
  const [students, setStudents] = useState<StudentSummary[]>([]);
  const [studentId, setStudentId] = useState<number | null>(initialStudentId);
  const [targetOpeningId, setTargetOpeningId] = useState<number | null>(null);
  const [recs, setRecs] = useState<RecommendData | null>(null);
  const [feedback, setFeedback] = useState<FeedbackData | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoadingList(true);
    void api
      .getStudents(category, "MinCostMaxFlow")
      .then((res) => {
        setStudents(res.students);
        if (res.students.length > 0 && (!studentId || !res.students.some((s) => s.student_id === studentId))) {
          setStudentId(initialStudentId ?? res.students[0].student_id);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load students."))
      .finally(() => setLoadingList(false));
  }, [category, initialStudentId, studentId]);

  useEffect(() => {
    if (studentId === null) return;
    setLoadingDetail(true);
    setError(null);
    void Promise.all([
      api.getStudentRecommendations(studentId, category),
      api.getStudentFeedback(studentId, targetOpeningId),
    ])
      .then(([recData, fbData]) => {
        setRecs(recData);
        setFeedback(fbData);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load recommendations & feedback."))
      .finally(() => setLoadingDetail(false));
  }, [studentId, category, targetOpeningId]);

  if (loadingList) return <LoadingState label="Loading student roster…" />;
  if (error && !feedback) return <ErrorState message={error} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50">
            Student Feedback &amp; Recommendations
          </h1>
          <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
            Explainable 4-component match scores, related-domain discovery, and SQL-driven skill gap coaching.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="fb-student-select" className="text-xs font-medium text-zinc-600 dark:text-zinc-300">
            Student:
          </label>
          <select
            id="fb-student-select"
            value={studentId ?? ""}
            onChange={(e) => {
              setTargetOpeningId(null);
              setStudentId(Number(e.target.value));
            }}
            className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-900 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
          >
            {students.map((s) => (
              <option key={s.student_id} value={s.student_id}>
                {s.roll_no} — {s.name} ({s.branch}, {s.cgpa.toFixed(2)})
              </option>
            ))}
          </select>
        </div>
      </div>

      {loadingDetail && <LoadingState label="Computing explainable scores & gap analysis…" />}

      {!loadingDetail && recs && feedback && (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left column: Ranked Recommended Openings */}
          <div className="space-y-4 lg:col-span-5">
            <Card className="p-4">
              <div className="flex items-center justify-between border-b border-zinc-200 pb-3 dark:border-zinc-800">
                <div className="flex items-center gap-2.5">
                  <StudentAvatar name={recs.student.name} studentId={recs.student.student_id} size="sm" />
                  <div>
                    <div className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
                      {recs.student.name}
                    </div>
                    <div className="font-mono text-[11px] text-zinc-500">
                      {recs.student.roll_no} · {recs.student.branch} · CGPA {recs.student.cgpa.toFixed(2)}
                    </div>
                  </div>
                </div>
                <Badge tone="indigo">{recs.total} eligible</Badge>
              </div>

              <div className="mt-3 max-h-[620px] space-y-2.5 overflow-y-auto pr-1">
                {recs.recommendations.length === 0 ? (
                  <EmptyState
                    title="No eligible openings"
                    description="Check eligibility gaps on the right to see what is blocking this student."
                  />
                ) : (
                  recs.recommendations.map((rec) => {
                    const isSelected = feedback.target_opening.opening_id === rec.opening_id;
                    return (
                      <button
                        key={rec.opening_id}
                        type="button"
                        onClick={() => setTargetOpeningId(rec.opening_id)}
                        className={`w-full rounded-xl border p-3.5 text-left transition ${
                          isSelected
                            ? "border-zinc-900 bg-zinc-50 dark:border-zinc-100 dark:bg-zinc-900"
                            : "border-zinc-200 bg-white hover:border-zinc-300 dark:border-zinc-800 dark:bg-[#111113] dark:hover:border-zinc-700"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
                                {rec.org_name}
                              </span>
                              {rec.is_related_domain && (
                                <Badge tone="amber">related domain</Badge>
                              )}
                            </div>
                            <div className="mt-0.5 text-[11px] text-zinc-500">
                              {rec.title ?? rec.kind} {rec.package_display ? `· ${rec.package_display}` : ""}
                            </div>
                          </div>
                          <div className="text-right">
                            <div className="font-mono text-base font-bold tabular-nums text-zinc-950 dark:text-zinc-50">
                              {rec.score_pct}%
                            </div>
                            <div className="font-mono text-[10px] text-zinc-400">
                              {rec.score.toFixed(2)}
                            </div>
                          </div>
                        </div>

                        <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2">
                          <BreakdownBar label="Courses" value={rec.breakdown.course_skill} weight="35%" colorClass="bg-indigo-500" />
                          <BreakdownBar label="Projects" value={rec.breakdown.project} weight="30%" colorClass="bg-emerald-500" />
                          <BreakdownBar label="Domain" value={rec.breakdown.domain} weight="25%" colorClass="bg-amber-500" />
                          <BreakdownBar label="CGPA" value={rec.breakdown.cgpa} weight="10%" colorClass="bg-sky-500" />
                        </div>
                      </button>
                    );
                  })
                )}
              </div>
            </Card>
          </div>

          {/* Right column: Actionable Feedback for Target Opening */}
          <div className="space-y-4 lg:col-span-7">
            <Card className="p-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-200 pb-3 dark:border-zinc-800">
                <div className="flex items-center gap-2">
                  <Target className="h-4 w-4 text-indigo-500" />
                  <div>
                    <h2 className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
                      Target Role: {feedback.target_opening.org_name}
                    </h2>
                    <p className="text-[11px] text-zinc-500">
                      {feedback.target_opening.title ?? feedback.target_opening.kind} · Min CGPA{" "}
                      {feedback.target_opening.min_cgpa} · Max Backlogs {feedback.target_opening.max_backlogs}
                    </p>
                  </div>
                </div>
                <Badge tone={feedback.eligible ? "emerald" : "rose"}>
                  {feedback.eligible ? "Eligible" : "Ineligible"}
                </Badge>
              </div>

              {/* Score Uplift */}
              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
                  <div className="text-[11px] text-zinc-500">Current Score</div>
                  <div className="mt-0.5 font-mono text-lg font-bold text-zinc-950 dark:text-zinc-50">
                    {Math.round(feedback.score_uplift.current_score * 100)}%
                  </div>
                </div>
                <div className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
                  <div className="text-[11px] text-zinc-500">Projected After Closing Gaps</div>
                  <div className="mt-0.5 font-mono text-lg font-bold text-emerald-600 dark:text-emerald-400">
                    {Math.round(feedback.score_uplift.projected_score * 100)}%
                  </div>
                </div>
                <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 dark:border-emerald-900/50 dark:bg-emerald-950/20">
                  <div className="flex items-center gap-1 text-[11px] text-emerald-700 dark:text-emerald-300">
                    <Sparkles className="h-3.5 w-3.5" /> Estimated Uplift
                  </div>
                  <div className="mt-0.5 font-mono text-lg font-bold text-emerald-700 dark:text-emerald-300">
                    +{Math.round(feedback.score_uplift.estimated_gain * 100)}%
                  </div>
                </div>
              </div>
            </Card>

            {/* Missing / Weak Skills */}
            <Card className="p-5">
              <div className="mb-3 flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-500" />
                <h3 className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
                  Missing or Below-Threshold Skills ({feedback.missing_skills.length})
                </h3>
              </div>
              {feedback.missing_skills.length === 0 ? (
                <p className="text-xs text-emerald-600 dark:text-emerald-400">
                  All required skills meet or exceed the opening&apos;s minimum score threshold.
                </p>
              ) : (
                <div className="space-y-2">
                  {feedback.missing_skills.map((ms) => (
                    <div
                      key={ms.skill_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-200 px-3 py-2 text-xs dark:border-zinc-800"
                    >
                      <div className="flex items-center gap-2">
                        <Badge tone="rose">{ms.skill_name}</Badge>
                        <span className="text-zinc-500">{ms.reason}</span>
                      </div>
                      <span className="font-mono text-[11px] text-zinc-600 dark:text-zinc-300">
                        Course avg: {ms.current_score} / {ms.min_score}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            {/* Weak Courses & Courses to Take */}
            <Card className="p-5">
              <div className="mb-3 flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-indigo-500" />
                <h3 className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
                  Course Recommendations
                </h3>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <div className="mb-1.5 text-[11px] font-medium text-zinc-500">Weak Courses (Improve Grade)</div>
                  {feedback.weak_courses.low_grade_courses.length === 0 ? (
                    <p className="text-xs text-zinc-400">No low-grade courses flagged.</p>
                  ) : (
                    <ul className="space-y-1.5 text-xs">
                      {feedback.weak_courses.low_grade_courses.map((c) => (
                        <li key={`${c.course_id}-${c.skill_name}`} className="rounded-lg border border-zinc-200 p-2 dark:border-zinc-800">
                          <div className="font-medium text-zinc-900 dark:text-zinc-100">{c.course_name}</div>
                          <div className="text-[11px] text-zinc-500">
                            Grade {c.grade} &lt; {c.target_grade} ({c.skill_name})
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <div className="mb-1.5 text-[11px] font-medium text-zinc-500">Recommended Courses to Take</div>
                  {feedback.weak_courses.courses_to_take.length === 0 ? (
                    <p className="text-xs text-zinc-400">No additional courses needed.</p>
                  ) : (
                    <ul className="space-y-1.5 text-xs">
                      {feedback.weak_courses.courses_to_take.map((c) => (
                        <li key={`${c.course_id}-${c.builds_skill}`} className="rounded-lg border border-zinc-200 p-2 dark:border-zinc-800">
                          <div className="font-medium text-zinc-900 dark:text-zinc-100">{c.course_name}</div>
                          <div className="text-[11px] text-zinc-500">Builds: {c.builds_skill}</div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </Card>

            {/* Project Suggestions */}
            <Card className="p-5">
              <div className="mb-3 flex items-center gap-2">
                <FolderGit2 className="h-4 w-4 text-emerald-500" />
                <h3 className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
                  Project Suggestions
                </h3>
              </div>
              {feedback.project_suggestions.length === 0 ? (
                <p className="text-xs text-zinc-400">Your projects already cover the target skills.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {feedback.project_suggestions.map((ps) => (
                    <li
                      key={ps.skill_name}
                      className="flex items-start gap-2 rounded-lg border border-zinc-200 p-2.5 dark:border-zinc-800"
                    >
                      <Lightbulb className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
                      <div>
                        <span className="font-semibold capitalize text-zinc-900 dark:text-zinc-100">
                          {ps.skill_name}:
                        </span>{" "}
                        <span className="text-zinc-600 dark:text-zinc-300">{ps.idea}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            {/* Eligibility Gaps & Related Roles */}
            <div className="grid gap-4 sm:grid-cols-2">
              <Card className="p-4">
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                  Eligibility Gaps
                </h3>
                <div className="space-y-1.5 text-xs">
                  <div className="flex justify-between">
                    <span className="text-zinc-500">CGPA vs Cutoff</span>
                    <span className="font-mono font-medium">
                      {feedback.eligibility_gaps.student_cgpa.toFixed(2)} / {feedback.eligibility_gaps.min_cgpa.toFixed(2)}
                      {feedback.eligibility_gaps.cgpa_gap > 0 && ` (-${feedback.eligibility_gaps.cgpa_gap})`}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-500">Backlogs vs Max</span>
                    <span className="font-mono font-medium">
                      {feedback.eligibility_gaps.student_backlogs} / {feedback.eligibility_gaps.max_backlogs}
                      {feedback.eligibility_gaps.backlog_gap > 0 && ` (+${feedback.eligibility_gaps.backlog_gap})`}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-500">Branch ({feedback.eligibility_gaps.student_branch})</span>
                    <Badge tone={feedback.eligibility_gaps.branch_allowed ? "emerald" : "rose"}>
                      {feedback.eligibility_gaps.branch_allowed ? "Allowed" : "Restricted"}
                    </Badge>
                  </div>
                </div>
              </Card>

              <Card className="p-4">
                <div className="mb-2 flex items-center gap-1.5">
                  <Compass className="h-3.5 w-3.5 text-amber-500" />
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                    Related Roles to Explore
                  </h3>
                </div>
                {feedback.related_roles.length === 0 ? (
                  <p className="text-xs text-zinc-400">No related domains mapped.</p>
                ) : (
                  <div className="space-y-1.5 text-xs">
                    {feedback.related_roles.map((rr) => (
                      <div key={`${rr.from_interest}-${rr.domain}`} className="flex items-center justify-between">
                        <span className="flex items-center gap-1 font-medium text-zinc-800 dark:text-zinc-200">
                          <ArrowUpRight className="h-3 w-3 text-zinc-400" />
                          {rr.domain}
                        </span>
                        <Badge tone="amber">{Math.round(rr.relation_weight * 100)}% match</Badge>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
