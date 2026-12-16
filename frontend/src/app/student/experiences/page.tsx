"use client";

import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  MessageSquarePlus,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type CatalogCompany = { id: number; name: string };
type CatalogRole = { id: number; company_id: number; company_name: string; title: string };

type ExperienceItem = {
  id: number;
  company_id: number;
  company_name: string;
  role_id: number;
  role_title: string;
  technologies: string[];
  rounds: Array<{ round_number: number; round_type: string; summary: string }>;
  topics: string[];
  technical_questions: string[];
  hr_questions: string[];
  difficulty: "easy" | "medium" | "hard";
  preparation_notes: string;
  relevance_score?: number;
  is_sample: boolean;
};

type MySubmission = {
  id: number;
  company_name: string;
  role_title: string;
  difficulty: string;
  status: string;
  moderation_note: string | null;
  created_at: string | null;
};

export default function StudentExperiencesPage() {
  const [tab, setTab] = useState<"browse" | "submit">("browse");
  const [companies, setCompanies] = useState<CatalogCompany[]>([]);
  const [roles, setRoles] = useState<CatalogRole[]>([]);
  const [experiences, setExperiences] = useState<ExperienceItem[]>([]);
  const [mySubs, setMySubs] = useState<MySubmission[]>([]);
  const [embeddingWarning, setEmbeddingWarning] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitMsg, setSubmitMsg] = useState<string | null>(null);

  // Filters
  const [q, setQ] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [roundType, setRoundType] = useState("");
  const [techFilter, setTechFilter] = useState("");
  const [topicFilter, setTopicFilter] = useState("");

  // Submit form
  const [formCompanyId, setFormCompanyId] = useState<number>(1);
  const [formRoleId, setFormRoleId] = useState<number>(1);
  const [formDiff, setFormDiff] = useState<"easy" | "medium" | "hard">("medium");
  const [formTechs, setFormTechs] = useState("Python, SQL");
  const [formTopics, setFormTopics] = useState("Arrays, SQL Joins");
  const [formRoundType, setFormRoundType] = useState("Technical");
  const [formRoundSummary, setFormRoundSummary] = useState("");
  const [formTechQs, setFormTechQs] = useState("");
  const [formHrQs, setFormHrQs] = useState("");
  const [formPrepNotes, setFormPrepNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadCatalogAndMine = useCallback(async () => {
    try {
      const [cat, mine] = await Promise.all([
        apiFetch<{ companies: CatalogCompany[]; roles: CatalogRole[] }>("/api/student/skills-catalog"),
        apiFetch<{ submissions: MySubmission[] }>("/api/student/experiences/mine"),
      ]);
      setCompanies(cat.companies || []);
      setRoles(cat.roles || []);
      setMySubs(mine.submissions || []);
      if (cat.companies?.length && cat.roles?.length) {
        const firstComp = cat.companies[0].id;
        setFormCompanyId(firstComp);
        const firstRole = cat.roles.find((r) => r.company_id === firstComp) || cat.roles[0];
        if (firstRole) setFormRoleId(firstRole.id);
      }
    } catch {
      // handled in loadExperiences
    }
  }, []);

  const loadExperiences = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (q.trim()) params.set("q", q.trim());
      if (companyId) params.set("company_id", companyId);
      if (roundType) params.set("round_type", roundType);
      if (techFilter.trim()) params.set("technology", techFilter.trim());
      if (topicFilter.trim()) params.set("topic", topicFilter.trim());
      params.set("limit", "25");

      const res = await apiFetch<{
        experiences: ExperienceItem[];
        embedding_warning: string | null;
      }>(`/api/student/experiences?${params.toString()}`);
      setExperiences(res.experiences);
      setEmbeddingWarning(res.embedding_warning);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load experiences");
    } finally {
      setLoading(false);
    }
  }, [q, companyId, roundType, techFilter, topicFilter]);

  useEffect(() => {
    loadCatalogAndMine();
    loadExperiences();
  }, [loadCatalogAndMine, loadExperiences]);

  const rolesForCompany = roles.filter((r) => r.company_id === formCompanyId);

  async function handleSubmitExperience(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setSubmitMsg(null);
    try {
      await apiFetch("/api/student/experiences", {
        method: "POST",
        body: JSON.stringify({
          company_id: formCompanyId,
          role_id: formRoleId,
          technologies: formTechs.split(",").map((s) => s.trim()).filter(Boolean),
          rounds: [
            {
              round_number: 1,
              round_type: formRoundType,
              summary: formRoundSummary,
            },
          ],
          topics: formTopics.split(",").map((s) => s.trim()).filter(Boolean),
          technical_questions: formTechQs.split("\n").map((s) => s.trim()).filter(Boolean),
          hr_questions: formHrQs.split("\n").map((s) => s.trim()).filter(Boolean),
          difficulty: formDiff,
          preparation_notes: formPrepNotes,
        }),
      });
      setSubmitMsg(
        "Submitted for faculty moderation! Any emails, phone numbers, roll numbers, or names were scrubbed from public fields."
      );
      setFormRoundSummary("");
      setFormTechQs("");
      setFormHrQs("");
      setFormPrepNotes("");
      await loadCatalogAndMine();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit experience");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="student-experiences" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold tracking-tight">Interview Experiences</h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Search faculty-approved anonymized experiences via Hybrid FTS + pgvector RRF, or
              submit your own feedback.
            </p>
          </div>
          <div className="flex gap-2 p-1 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
            <button
              type="button"
              onClick={() => setTab("browse")}
              className={`inline-flex items-center gap-1.5 px-4 py-1.5 rounded text-[13px] font-semibold ${
                tab === "browse"
                  ? "bg-light-surface-container-lowest dark:bg-dark-surface-container shadow-sm"
                  : ""
              }`}
            >
              <Search className="w-4 h-4" aria-hidden="true" />
              Browse Approved
            </button>
            <button
              type="button"
              onClick={() => setTab("submit")}
              className={`inline-flex items-center gap-1.5 px-4 py-1.5 rounded text-[13px] font-semibold ${
                tab === "submit"
                  ? "bg-light-surface-container-lowest dark:bg-dark-surface-container shadow-sm"
                  : ""
              }`}
            >
              <MessageSquarePlus className="w-4 h-4" aria-hidden="true" />
              Share Experience
            </button>
          </div>
        </div>

        {embeddingWarning && (
          <div className="rounded-lg bg-light-amber-container/80 dark:bg-dark-amber-container/60 text-light-on-amber-container dark:text-dark-on-amber-container p-3 text-[13px] flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span>{embeddingWarning}</span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-lg bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container p-4 text-[14px] flex items-center justify-between"
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="w-5 h-5 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
            <button type="button" onClick={loadExperiences} className="inline-flex items-center gap-1 underline font-semibold">
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
              Retry
            </button>
          </div>
        )}

        {tab === "browse" ? (
          <>
            {/* Search & Filters */}
            <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
              <div className="lg:col-span-2 flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Hybrid Search (FTS + Vector)</label>
                <input
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="e.g. Round 2 SQL joins, TCP handshake..."
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Company</label>
                <select
                  value={companyId}
                  onChange={(e) => setCompanyId(e.target.value)}
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                >
                  <option value="">All companies</option>
                  {companies.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Round Type</label>
                <select
                  value={roundType}
                  onChange={(e) => setRoundType(e.target.value)}
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                >
                  <option value="">All rounds</option>
                  <option value="OA">OA</option>
                  <option value="Technical">Technical</option>
                  <option value="System Design">System Design</option>
                  <option value="HR">HR</option>
                </select>
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Technology</label>
                <input
                  value={techFilter}
                  onChange={(e) => setTechFilter(e.target.value)}
                  placeholder="Python, Java..."
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Topic</label>
                <input
                  value={topicFilter}
                  onChange={(e) => setTopicFilter(e.target.value)}
                  placeholder="Graphs, SQL..."
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>
            </section>

            {/* Results */}
            {loading ? (
              <div className="p-8 rounded-lg border border-light-outline-variant animate-pulse">
                Searching approved experiences...
              </div>
            ) : experiences.length === 0 ? (
              <div className="p-8 rounded-lg border border-light-outline-variant text-center text-[14px] text-light-on-surface-variant">
                No approved experiences match those filters.
              </div>
            ) : (
              <div className="flex flex-col gap-4">
                {experiences.map((exp) => (
                  <article
                    key={exp.id}
                    className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[12px] font-bold text-light-primary dark:text-dark-primary">
                          [EXP-{exp.id}]
                        </span>
                        <h2 className="text-[18px] font-bold">
                          {exp.company_name} — {exp.role_title}
                        </h2>
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-light-surface-container-low dark:bg-dark-surface-container-high uppercase">
                          {exp.difficulty}
                        </span>
                        {exp.is_sample && (
                          <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container">
                            SAMPLE
                          </span>
                        )}
                      </div>
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-light-primary dark:text-dark-primary">
                        <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />
                        Anonymized &amp; Approved
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-1.5 text-[11px] font-semibold">
                      {exp.technologies.map((t) => (
                        <span key={t} className="px-2 py-0.5 rounded bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary">
                          {t}
                        </span>
                      ))}
                      {exp.topics.map((t) => (
                        <span key={t} className="px-2 py-0.5 rounded bg-light-surface-container-low dark:bg-dark-surface-container-high">
                          {t}
                        </span>
                      ))}
                    </div>

                    <div className="space-y-1 text-[13px]">
                      {exp.rounds.map((r) => (
                        <div key={r.round_number}>
                          <strong>
                            Round {r.round_number} ({r.round_type}):
                          </strong>{" "}
                          {r.summary}
                        </div>
                      ))}
                    </div>

                    {exp.technical_questions.length > 0 && (
                      <div className="text-[13px]">
                        <div className="font-semibold mb-1">Technical Questions:</div>
                        <ul className="list-disc pl-5 space-y-0.5">
                          {exp.technical_questions.map((tq, i) => (
                            <li key={i}>{tq}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {exp.preparation_notes && (
                      <p className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        <strong>Prep Notes:</strong> {exp.preparation_notes}
                      </p>
                    )}
                  </article>
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <form
              onSubmit={handleSubmitExperience}
              className="lg:col-span-8 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4"
            >
              <div className="rounded-md bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary p-3 text-[12px]">
                <strong>Privacy Guarantee:</strong> Emails, phone numbers, roll numbers, URLs, and
                names are scrubbed across all fields. Your identity is never shown to students or
                indexed, and raw text is deleted once faculty moderates your submission.
              </div>

              {submitMsg && (
                <div className="rounded-md bg-light-primary/10 text-light-primary p-3 text-[13px] flex items-center gap-2 font-medium">
                  <CheckCircle2 className="w-4 h-4" aria-hidden="true" />
                  <span>{submitMsg}</span>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Company</label>
                  <select
                    value={formCompanyId}
                    onChange={(e) => {
                      const cid = Number(e.target.value);
                      setFormCompanyId(cid);
                      const first = roles.find((r) => r.company_id === cid);
                      if (first) setFormRoleId(first.id);
                    }}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  >
                    {companies.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Role</label>
                  <select
                    value={formRoleId}
                    onChange={(e) => setFormRoleId(Number(e.target.value))}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  >
                    {rolesForCompany.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.title}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Difficulty</label>
                  <select
                    value={formDiff}
                    onChange={(e) => setFormDiff(e.target.value as "easy" | "medium" | "hard")}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  >
                    <option value="easy">Easy</option>
                    <option value="medium">Medium</option>
                    <option value="hard">Hard</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Technologies (comma-separated)</label>
                  <input
                    value={formTechs}
                    onChange={(e) => setFormTechs(e.target.value)}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Topics (comma-separated)</label>
                  <input
                    value={formTopics}
                    onChange={(e) => setFormTopics(e.target.value)}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Round Type</label>
                  <select
                    value={formRoundType}
                    onChange={(e) => setFormRoundType(e.target.value)}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  >
                    <option value="OA">OA</option>
                    <option value="Technical">Technical</option>
                    <option value="System Design">System Design</option>
                    <option value="HR">HR</option>
                  </select>
                </div>
                <div className="sm:col-span-3 flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Round Summary</label>
                  <input
                    required
                    minLength={3}
                    value={formRoundSummary}
                    onChange={(e) => setFormRoundSummary(e.target.value)}
                    placeholder="What happened in this round?"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                </div>
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Technical Questions (one per line)</label>
                <textarea
                  rows={3}
                  value={formTechQs}
                  onChange={(e) => setFormTechQs(e.target.value)}
                  placeholder="e.g. Explain database indexing and query plans."
                  className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">HR Questions (one per line)</label>
                <textarea
                  rows={2}
                  value={formHrQs}
                  onChange={(e) => setFormHrQs(e.target.value)}
                  placeholder="e.g. Tell me about a conflict you resolved."
                  className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Preparation Notes (min 10 chars)</label>
                <textarea
                  required
                  minLength={10}
                  rows={3}
                  value={formPrepNotes}
                  onChange={(e) => setFormPrepNotes(e.target.value)}
                  placeholder="What resources or topics helped most?"
                  className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="self-end px-5 py-2.5 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[14px] font-semibold disabled:opacity-60"
              >
                {submitting ? "Submitting..." : "Submit for Moderation"}
              </button>
            </form>

            {/* My Submissions Status */}
            <aside className="lg:col-span-4 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-3">
              <h2 className="text-[16px] font-semibold">My Submissions</h2>
              {mySubs.length === 0 ? (
                <p className="text-[13px] text-light-on-surface-variant">You have not submitted any experiences yet.</p>
              ) : (
                <div className="flex flex-col gap-2.5">
                  {mySubs.map((s) => (
                    <div
                      key={s.id}
                      className="p-3 rounded bg-light-surface-container-low dark:bg-dark-surface-container-high text-[12px]"
                    >
                      <div className="flex items-center justify-between font-semibold">
                        <span>{s.company_name}</span>
                        <span className="uppercase">{s.status}</span>
                      </div>
                      <div className="text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        {s.role_title}
                      </div>
                      {s.moderation_note && (
                        <div className="mt-1 italic">Note: {s.moderation_note}</div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </aside>
          </div>
        )}
      </main>
    </div>
  );
}
