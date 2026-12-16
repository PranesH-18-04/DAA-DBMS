"use client";

import { AlertCircle, ArrowRight, BookOpen, Bot, MessageSquareQuote, RefreshCw, Target, TrendingUp, UserCog } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type StudentProfilePayload = {
  user: { id: string; email: string; full_name: string; role: string };
  profile: {
    roll_number: string;
    branch: string;
    graduation_year: number;
    cgpa: number;
    active_backlogs: number;
    interests: string[];
    is_sample: boolean;
    skills: Array<{ skill_id: number; skill_name: string; category: string; level: number }>;
    course_grades: Array<{
      id: number;
      course_code: string;
      course_name: string;
      related_skill_id: number;
      related_skill_name: string;
      grade_points: number;
    }>;
    projects: Array<{ id: number; title: string; summary: string; tech_tags: string[] }>;
    target_role_ids: number[];
  };
};

export default function StudentPortalPage() {
  const [data, setData] = useState<StudentProfilePayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<StudentProfilePayload>("/api/student/profile");
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Student login required");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="student" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <h1 className="text-[28px] font-bold tracking-tight">Student Workspace</h1>
              {data?.profile.is_sample && (
                <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container">
                  SAMPLE PROFILE
                </span>
              )}
            </div>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Manage your academic profile, skills, and projects, and inspect target company skill gaps.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              href="/student/profile"
              className="inline-flex items-center gap-2 px-4 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container-high"
            >
              <UserCog className="w-4 h-4" aria-hidden="true" />
              Edit Profile
            </Link>
            <Link
              href="/student/gaps"
              className="inline-flex items-center gap-2 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold hover:opacity-90"
            >
              <Target className="w-4 h-4" aria-hidden="true" />
              Analyze Skill Gaps
            </Link>
          </div>
        </div>

        {loading && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <div
                key={i}
                className="h-24 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant animate-pulse"
              />
            ))}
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
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={load}
                className="inline-flex items-center gap-1.5 underline font-semibold"
              >
                <RefreshCw className="w-4 h-4" aria-hidden="true" />
                Retry
              </button>
              <Link href="/login/student" className="underline font-semibold">
                Go to Student Login
              </Link>
            </div>
          </div>
        )}

        {data && (
          <>
            <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div>
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  Student
                </div>
                <div className="text-[16px] font-semibold">{data.user.full_name}</div>
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {data.profile.roll_number}
                </div>
              </div>
              <div>
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  Branch &amp; Year
                </div>
                <div className="text-[16px] font-semibold">
                  {data.profile.branch} · {data.profile.graduation_year}
                </div>
              </div>
              <div>
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  CGPA / Active Backlogs
                </div>
                <div className="text-[16px] font-semibold tabular-nums">
                  {data.profile.cgpa.toFixed(2)} / {data.profile.active_backlogs}
                </div>
              </div>
              <div>
                <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  Tracked Skills &amp; Targets
                </div>
                <div className="text-[16px] font-semibold tabular-nums">
                  {data.profile.skills.length} skills · {data.profile.target_role_ids.length} targets
                </div>
              </div>
            </section>

            <section className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <Link
                href="/student/profile"
                className="group rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 hover:border-light-primary dark:hover:border-dark-primary transition-colors flex flex-col justify-between gap-4"
              >
                <div className="flex flex-col gap-2">
                  <div className="inline-flex w-10 h-10 items-center justify-center rounded-md bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary">
                    <BookOpen className="w-5 h-5" aria-hidden="true" />
                  </div>
                  <h2 className="text-[18px] font-semibold">Profile, Skills &amp; Projects</h2>
                  <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Update your CGPA, backlog count, 1–5 skill ratings, course grades, and canonical
                    project tech tags.
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 text-[13px] font-semibold text-light-primary dark:text-dark-primary">
                  Open Profile Editor <ArrowRight className="w-4 h-4" aria-hidden="true" />
                </span>
              </Link>

              <Link
                href="/student/gaps"
                className="group rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 hover:border-light-primary dark:hover:border-dark-primary transition-colors flex flex-col justify-between gap-4"
              >
                <div className="flex flex-col gap-2">
                  <div className="inline-flex w-10 h-10 items-center justify-center rounded-md bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container">
                    <Target className="w-5 h-5" aria-hidden="true" />
                  </div>
                  <h2 className="text-[18px] font-semibold">Skill Gap Engine</h2>
                  <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Compare your skills vs role requirements, inspect eligibility, starter projects,
                    and weighted related roles.
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 text-[13px] font-semibold text-light-primary dark:text-dark-primary">
                  Open Skill Gaps <ArrowRight className="w-4 h-4" aria-hidden="true" />
                </span>
              </Link>

              <Link
                href="/student/chances"
                className="group rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 hover:border-light-primary dark:hover:border-dark-primary transition-colors flex flex-col justify-between gap-4"
              >
                <div className="flex flex-col gap-2">
                  <div className="inline-flex w-10 h-10 items-center justify-center rounded-md bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary">
                    <TrendingUp className="w-5 h-5" aria-hidden="true" />
                  </div>
                  <h2 className="text-[18px] font-semibold">Selection Chances &amp; What-If</h2>
                  <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Inspect top-k ranked company selection estimates, factor breakdowns, and simulate
                    skill improvements.
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 text-[13px] font-semibold text-light-primary dark:text-dark-primary">
                  View Selection Chances <ArrowRight className="w-4 h-4" aria-hidden="true" />
                </span>
              </Link>

              <Link
                href="/student/experiences"
                className="group rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 hover:border-light-primary dark:hover:border-dark-primary transition-colors flex flex-col justify-between gap-4"
              >
                <div className="flex flex-col gap-2">
                  <div className="inline-flex w-10 h-10 items-center justify-center rounded-md bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container">
                    <MessageSquareQuote className="w-5 h-5" aria-hidden="true" />
                  </div>
                  <h2 className="text-[18px] font-semibold">Interview Experiences</h2>
                  <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Search verified campus rounds via hybrid full-text + semantic search or share
                    anonymized interview feedback.
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 text-[13px] font-semibold text-light-primary dark:text-dark-primary">
                  Browse Experiences <ArrowRight className="w-4 h-4" aria-hidden="true" />
                </span>
              </Link>

              <Link
                href="/student/assistant"
                className="group rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 hover:border-light-primary dark:hover:border-dark-primary transition-colors flex flex-col justify-between gap-4"
              >
                <div className="flex flex-col gap-2">
                  <div className="inline-flex w-10 h-10 items-center justify-center rounded-md bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary">
                    <Bot className="w-5 h-5" aria-hidden="true" />
                  </div>
                  <h2 className="text-[18px] font-semibold">AI Prep Assistant (RAG)</h2>
                  <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Ask company- and round-specific prep questions grounded strictly in approved
                    experiences with [EXP-id] citations.
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 text-[13px] font-semibold text-light-primary dark:text-dark-primary">
                  Open AI Assistant <ArrowRight className="w-4 h-4" aria-hidden="true" />
                </span>
              </Link>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
