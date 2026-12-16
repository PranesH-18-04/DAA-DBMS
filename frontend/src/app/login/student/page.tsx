"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type AuthConfig = {
  demo_mode: boolean;
  student_signup_enabled: boolean;
  allowed_student_domains: string[];
};

export default function StudentLoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [authCfg, setAuthCfg] = useState<AuthConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Login fields
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  // Register fields
  const [fullName, setFullName] = useState("");
  const [rollNumber, setRollNumber] = useState("");
  const [branch, setBranch] = useState("CSE");
  const [gradYear, setGradYear] = useState(2026);
  const [cgpa, setCgpa] = useState("8.2");
  const [backlogs, setBacklogs] = useState(0);

  useEffect(() => {
    fetch("/api/auth/config")
      .then((r) => (r.ok ? r.json() : null))
      .then((d: AuthConfig | null) => setAuthCfg(d))
      .catch(() => null);
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await apiFetch("/api/auth/student/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
      } else {
        await apiFetch("/api/auth/student/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            full_name: fullName,
            roll_number: rollNumber,
            branch,
            graduation_year: Number(gradYear),
            cgpa: Number(cgpa),
            active_backlogs: Number(backlogs),
          }),
        });
      }
      router.push("/student");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="login" />

      <main className="flex-1 flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-[460px] rounded-xl bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 sm:p-8 flex flex-col gap-6">
          <div>
            <span className="inline-flex px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary mb-2">
              Student Portal
            </span>
            <h1 className="text-[24px] font-bold tracking-tight">
              {mode === "login" ? "Student Sign In" : "Student Registration"}
            </h1>
            <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
              Access your skill-gap breakdown, selection chances, and interview experiences.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-1 p-1 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`py-2 rounded text-[13px] font-semibold transition-colors ${
                mode === "login"
                  ? "bg-light-surface-container-lowest dark:bg-dark-surface-container shadow-sm"
                  : "text-light-on-surface-variant dark:text-dark-on-surface-variant"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`py-2 rounded text-[13px] font-semibold transition-colors ${
                mode === "register"
                  ? "bg-light-surface-container-lowest dark:bg-dark-surface-container shadow-sm"
                  : "text-light-on-surface-variant dark:text-dark-on-surface-variant"
              }`}
            >
              Sign Up
            </button>
          </div>

          {error && (
            <div className="rounded-md bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container px-4 py-3 text-[13px] font-medium">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            {mode === "register" && (
              <>
                {authCfg && !authCfg.student_signup_enabled ? (
                  <div className="rounded-md bg-light-amber-container text-light-on-amber-container p-3 text-[13px]">
                    Student self-signup is currently disabled (no allowed campus email domains configured).
                  </div>
                ) : (
                  <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Allowed email domains:{" "}
                    <strong>{authCfg?.allowed_student_domains.join(", ") || "placewise.edu"}</strong>
                  </div>
                )}

                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Full Name</label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Aarav Sharma"
                    className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="flex flex-col gap-1">
                    <label className="text-[12px] font-semibold">Roll Number</label>
                    <input
                      required
                      value={rollNumber}
                      onChange={(e) => setRollNumber(e.target.value)}
                      placeholder="22CSE101"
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
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div className="flex flex-col gap-1">
                    <label className="text-[12px] font-semibold">Grad Year</label>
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
                    <label className="text-[12px] font-semibold">CGPA</label>
                    <input
                      type="number"
                      step="0.01"
                      min={0}
                      max={10}
                      required
                      value={cgpa}
                      onChange={(e) => setCgpa(e.target.value)}
                      className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className="text-[12px] font-semibold">Backlogs</label>
                    <input
                      type="number"
                      min={0}
                      max={20}
                      required
                      value={backlogs}
                      onChange={(e) => setBacklogs(Number(e.target.value))}
                      className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                  </div>
                </div>
              </>
            )}

            <div className="flex flex-col gap-1">
              <label htmlFor="student-email" className="text-[12px] font-semibold">
                Campus Email
              </label>
              <input
                id="student-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="student01@placewise.edu"
                className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="student-password" className="text-[12px] font-semibold">
                Password {mode === "register" && "(min 8 characters)"}
              </label>
              <input
                id="student-password"
                type="password"
                required
                minLength={mode === "register" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="mt-2 py-2.5 px-4 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[14px] font-semibold hover:opacity-90 disabled:opacity-60"
            >
              {submitting
                ? "Please wait..."
                : mode === "login"
                ? "Sign in as Student"
                : "Create Student Account"}
            </button>
          </form>

          {authCfg?.demo_mode && mode === "login" && (
            <div className="rounded-md bg-light-amber-container/70 dark:bg-dark-amber-container/60 p-3 text-[12px] text-light-on-amber-container dark:text-dark-on-amber-container flex items-center justify-between gap-2">
              <div>
                <strong>DEMO_MODE:</strong> <code>student01@placewise.edu</code> /{" "}
                <code>StudentDemo123!</code>
              </div>
              <button
                type="button"
                onClick={() => {
                  setEmail("student01@placewise.edu");
                  setPassword("StudentDemo123!");
                }}
                className="underline font-semibold whitespace-nowrap"
              >
                Fill demo
              </button>
            </div>
          )}

          <div className="text-center text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Are you placement faculty?{" "}
            <Link href="/login/faculty" className="text-light-primary dark:text-dark-primary font-semibold underline">
              Faculty login
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
