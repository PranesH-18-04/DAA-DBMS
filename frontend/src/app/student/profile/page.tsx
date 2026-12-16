"use client";

import { AlertCircle, CheckCircle2, Plus, RefreshCw, Save, Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type CatalogSkill = {
  id: number;
  name: string;
  category: string;
};

type SkillRow = { skill_id: number; level: number };
type CourseRow = {
  course_code: string;
  course_name: string;
  related_skill_id: number;
  grade_points: number;
};
type ProjectRow = {
  title: string;
  summary: string;
  tech_tags: string[];
};

type ProfileApiResponse = {
  user: { full_name: string; email: string };
  profile: {
    roll_number: string;
    branch: string;
    graduation_year: number;
    cgpa: number;
    active_backlogs: number;
    interests: string[];
    skills: Array<{ skill_id: number; level: number }>;
    course_grades: CourseRow[];
    projects: ProjectRow[];
  };
};

export default function StudentProfileEditorPage() {
  const [catalogSkills, setCatalogSkills] = useState<CatalogSkill[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const [fullName, setFullName] = useState("");
  const [rollNumber, setRollNumber] = useState("");
  const [branch, setBranch] = useState("CSE");
  const [gradYear, setGradYear] = useState(2026);
  const [cgpa, setCgpa] = useState("8.0");
  const [backlogs, setBacklogs] = useState("0");
  const [interestsText, setInterestsText] = useState("");
  const [skills, setSkills] = useState<SkillRow[]>([]);
  const [courses, setCourses] = useState<CourseRow[]>([]);
  const [projects, setProjects] = useState<ProjectRow[]>([]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cat, prof] = await Promise.all([
        apiFetch<{ skills: CatalogSkill[] }>("/api/student/skills-catalog"),
        apiFetch<ProfileApiResponse>("/api/student/profile"),
      ]);
      setCatalogSkills(cat.skills);
      setFullName(prof.user.full_name);
      setRollNumber(prof.profile.roll_number);
      setBranch(prof.profile.branch);
      setGradYear(prof.profile.graduation_year);
      setCgpa(String(prof.profile.cgpa));
      setBacklogs(String(prof.profile.active_backlogs));
      setInterestsText((prof.profile.interests || []).join(", "));
      setSkills(prof.profile.skills.map((s) => ({ skill_id: s.skill_id, level: s.level })));
      setCourses(
        prof.profile.course_grades.map((c) => ({
          course_code: c.course_code,
          course_name: c.course_name,
          related_skill_id: c.related_skill_id,
          grade_points: c.grade_points,
        }))
      );
      setProjects(
        prof.profile.projects.map((p) => ({
          title: p.title,
          summary: p.summary,
          tech_tags: p.tech_tags || [],
        }))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load profile");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const interests = interestsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);

      await apiFetch("/api/student/profile", {
        method: "PUT",
        body: JSON.stringify({
          full_name: fullName,
          branch,
          graduation_year: Number(gradYear),
          cgpa: Number(cgpa),
          active_backlogs: Number(backlogs),
          interests,
          skills,
          course_grades: courses.map((c) => ({
            ...c,
            grade_points: Number(c.grade_points),
          })),
          projects,
        }),
      });
      setSuccessMsg("Profile saved! Your skill-gap analysis now reflects these updates.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation failed while saving");
    } finally {
      setSaving(false);
    }
  }

  function addSkillRow() {
    const used = new Set(skills.map((s) => s.skill_id));
    const nextSkill = catalogSkills.find((s) => !used.has(s.id));
    if (!nextSkill) return;
    setSkills([...skills, { skill_id: nextSkill.id, level: 3 }]);
  }

  function addCourseRow() {
    const firstSkillId = catalogSkills[0]?.id ?? 1;
    setCourses([
      ...courses,
      {
        course_code: "CS499",
        course_name: "Elective Course",
        related_skill_id: firstSkillId,
        grade_points: 8.0,
      },
    ]);
  }

  function addProjectRow() {
    const defaultTag = catalogSkills[0]?.name ? [catalogSkills[0].name] : [];
    setProjects([
      ...projects,
      {
        title: "New Portfolio Project",
        summary: "Describe what you built and its technical impact.",
        tech_tags: defaultTag,
      },
    ]);
  }

  function toggleProjectTag(projIdx: number, tagName: string) {
    setProjects((prev) =>
      prev.map((proj, idx) => {
        if (idx !== projIdx) return proj;
        const exists = proj.tech_tags.includes(tagName);
        return {
          ...proj,
          tech_tags: exists
            ? proj.tech_tags.filter((t) => t !== tagName)
            : [...proj.tech_tags, tagName],
        };
      })
    );
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="student-profile" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold tracking-tight">Student Profile &amp; Skills</h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Roll No: <strong>{rollNumber || "—"}</strong> · All changes are validated server-side.
            </p>
          </div>
          <Link
            href="/student/gaps"
            className="px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold"
          >
            View Skill Gaps
          </Link>
        </div>

        {loading && (
          <div className="p-8 rounded-lg border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-lowest dark:bg-dark-surface-container animate-pulse">
            Loading student profile...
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
              onClick={loadAll}
              className="inline-flex items-center gap-1.5 underline font-semibold"
            >
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
              Reload
            </button>
          </div>
        )}

        {successMsg && (
          <div className="rounded-lg bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary p-4 text-[14px] flex items-center gap-2 font-medium">
            <CheckCircle2 className="w-5 h-5 shrink-0" aria-hidden="true" />
            <span>{successMsg}</span>
          </div>
        )}

        {!loading && catalogSkills.length > 0 && (
          <form onSubmit={handleSave} className="flex flex-col gap-6">
            {/* Core Academic Details */}
            <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Full Name</label>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Branch</label>
                <select
                  value={branch}
                  onChange={(e) => setBranch(e.target.value)}
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                >
                  <option value="CSE">CSE</option>
                  <option value="IT">IT</option>
                  <option value="ECE">ECE</option>
                  <option value="EEE">EEE</option>
                  <option value="ME">ME</option>
                </select>
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Graduation Year</label>
                <input
                  type="number"
                  min={2020}
                  max={2035}
                  required
                  value={gradYear}
                  onChange={(e) => setGradYear(Number(e.target.value))}
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">CGPA (0.0 – 10.0)</label>
                <input
                  type="number"
                  step="0.01"
                  min={0}
                  max={10}
                  required
                  value={cgpa}
                  onChange={(e) => setCgpa(e.target.value)}
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant tabular-nums"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Active Backlogs</label>
                <input
                  type="number"
                  min={0}
                  max={30}
                  required
                  value={backlogs}
                  onChange={(e) => setBacklogs(e.target.value)}
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant tabular-nums"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[12px] font-semibold">Domain Interests (comma-separated)</label>
                <input
                  value={interestsText}
                  onChange={(e) => setInterestsText(e.target.value)}
                  placeholder="Backend & Systems, Cybersecurity"
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>
            </section>

            {/* Skills Section */}
            <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-[18px] font-semibold">Technical Skills (Level 1–5)</h2>
                  <p className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    1 = Beginner · 3 = Applied · 5 = Production Mastery
                  </p>
                </div>
                <button
                  type="button"
                  onClick={addSkillRow}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold"
                >
                  <Plus className="w-4 h-4" aria-hidden="true" />
                  Add Skill
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {skills.map((sk, idx) => (
                  <div
                    key={`${sk.skill_id}-${idx}`}
                    className="flex items-center gap-2 p-3 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high"
                  >
                    <select
                      value={sk.skill_id}
                      onChange={(e) => {
                        const val = Number(e.target.value);
                        setSkills(skills.map((item, i) => (i === idx ? { ...item, skill_id: val } : item)));
                      }}
                      className="flex-1 rounded px-2 py-1.5 text-[13px] bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant"
                    >
                      {catalogSkills.map((opt) => (
                        <option key={opt.id} value={opt.id}>
                          {opt.name} ({opt.category})
                        </option>
                      ))}
                    </select>
                    <select
                      value={sk.level}
                      onChange={(e) => {
                        const lvl = Number(e.target.value);
                        setSkills(skills.map((item, i) => (i === idx ? { ...item, level: lvl } : item)));
                      }}
                      className="w-24 rounded px-2 py-1.5 text-[13px] bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant tabular-nums"
                    >
                      {[1, 2, 3, 4, 5].map((l) => (
                        <option key={l} value={l}>
                          Lvl {l}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      aria-label="Remove skill"
                      onClick={() => setSkills(skills.filter((_, i) => i !== idx))}
                      className="p-1.5 text-light-error dark:text-dark-error hover:opacity-80"
                    >
                      <Trash2 className="w-4 h-4" aria-hidden="true" />
                    </button>
                  </div>
                ))}
              </div>
            </section>

            {/* Course Grades */}
            <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <h2 className="text-[18px] font-semibold">Relevant Course Grades</h2>
                <button
                  type="button"
                  onClick={addCourseRow}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold"
                >
                  <Plus className="w-4 h-4" aria-hidden="true" />
                  Add Course
                </button>
              </div>

              <div className="flex flex-col gap-3">
                {courses.map((cg, idx) => (
                  <div
                    key={idx}
                    className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-center p-3 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high"
                  >
                    <input
                      required
                      value={cg.course_code}
                      onChange={(e) =>
                        setCourses(
                          courses.map((c, i) => (i === idx ? { ...c, course_code: e.target.value } : c))
                        )
                      }
                      placeholder="CS302"
                      className="sm:col-span-2 rounded px-2 py-1.5 text-[13px] bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <input
                      required
                      value={cg.course_name}
                      onChange={(e) =>
                        setCourses(
                          courses.map((c, i) => (i === idx ? { ...c, course_name: e.target.value } : c))
                        )
                      }
                      placeholder="Database Systems"
                      className="sm:col-span-4 rounded px-2 py-1.5 text-[13px] bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <select
                      value={cg.related_skill_id}
                      onChange={(e) =>
                        setCourses(
                          courses.map((c, i) =>
                            i === idx ? { ...c, related_skill_id: Number(e.target.value) } : c
                          )
                        )
                      }
                      className="sm:col-span-4 rounded px-2 py-1.5 text-[13px] bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant"
                    >
                      {catalogSkills.map((opt) => (
                        <option key={opt.id} value={opt.id}>
                          {opt.name}
                        </option>
                      ))}
                    </select>
                    <input
                      type="number"
                      step="0.1"
                      min={0}
                      max={10}
                      required
                      value={cg.grade_points}
                      onChange={(e) =>
                        setCourses(
                          courses.map((c, i) =>
                            i === idx ? { ...c, grade_points: Number(e.target.value) } : c
                          )
                        )
                      }
                      className="sm:col-span-1 rounded px-2 py-1.5 text-[13px] bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant tabular-nums"
                    />
                    <button
                      type="button"
                      aria-label="Remove course"
                      onClick={() => setCourses(courses.filter((_, i) => i !== idx))}
                      className="sm:col-span-1 p-1.5 text-light-error dark:text-dark-error justify-self-end"
                    >
                      <Trash2 className="w-4 h-4" aria-hidden="true" />
                    </button>
                  </div>
                ))}
              </div>
            </section>

            {/* Projects */}
            <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-[18px] font-semibold">Projects</h2>
                  <p className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Select canonical skills tags from the verified catalog.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={addProjectRow}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold"
                >
                  <Plus className="w-4 h-4" aria-hidden="true" />
                  Add Project
                </button>
              </div>

              <div className="flex flex-col gap-4">
                {projects.map((proj, idx) => (
                  <div
                    key={idx}
                    className="p-4 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high flex flex-col gap-3"
                  >
                    <div className="flex gap-2">
                      <input
                        required
                        minLength={2}
                        value={proj.title}
                        onChange={(e) =>
                          setProjects(
                            projects.map((p, i) => (i === idx ? { ...p, title: e.target.value } : p))
                          )
                        }
                        placeholder="Project title"
                        className="flex-1 rounded px-3 py-1.5 text-[14px] font-semibold bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant"
                      />
                      <button
                        type="button"
                        aria-label="Remove project"
                        onClick={() => setProjects(projects.filter((_, i) => i !== idx))}
                        className="p-2 text-light-error dark:text-dark-error"
                      >
                        <Trash2 className="w-4 h-4" aria-hidden="true" />
                      </button>
                    </div>
                    <textarea
                      required
                      minLength={5}
                      rows={2}
                      value={proj.summary}
                      onChange={(e) =>
                        setProjects(
                          projects.map((p, i) => (i === idx ? { ...p, summary: e.target.value } : p))
                        )
                      }
                      className="rounded px-3 py-2 text-[13px] bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <div className="flex flex-wrap gap-1.5">
                      {catalogSkills.map((sk) => {
                        const selected = proj.tech_tags.includes(sk.name);
                        return (
                          <button
                            key={sk.id}
                            type="button"
                            onClick={() => toggleProjectTag(idx, sk.name)}
                            className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-colors ${
                              selected
                                ? "bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border-transparent"
                                : "bg-light-surface-container-lowest dark:bg-dark-surface-container border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface-variant dark:text-dark-on-surface-variant"
                            }`}
                          >
                            {sk.name}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 px-6 py-2.5 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[14px] font-semibold hover:opacity-90 disabled:opacity-60"
              >
                <Save className="w-4 h-4" aria-hidden="true" />
                {saving ? "Saving..." : "Save Profile"}
              </button>
            </div>
          </form>
        )}
      </main>
    </div>
  );
}
