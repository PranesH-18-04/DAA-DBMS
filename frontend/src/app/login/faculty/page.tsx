"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type AuthConfig = {
  demo_mode: boolean;
};

export default function FacultyLoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "invite">("login");
  const [demoMode, setDemoMode] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [inviteToken, setInviteToken] = useState("");
  const [fullName, setFullName] = useState("");

  useEffect(() => {
    fetch("/api/auth/config")
      .then((r) => (r.ok ? r.json() : null))
      .then((d: AuthConfig | null) => setDemoMode(Boolean(d?.demo_mode)))
      .catch(() => null);
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await apiFetch("/api/auth/faculty/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
      } else {
        await apiFetch("/api/auth/faculty/accept-invite", {
          method: "POST",
          body: JSON.stringify({
            token: inviteToken,
            full_name: fullName,
            password,
          }),
        });
      }
      router.push("/faculty");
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
            <span className="inline-flex px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container mb-2">
              Faculty &amp; Placement Cell
            </span>
            <h1 className="text-[24px] font-bold tracking-tight">
              {mode === "login" ? "Faculty Sign In" : "Accept Faculty Invite"}
            </h1>
            <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
              Manage moderation, company roles, placement imports, and public privacy controls.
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
                setMode("invite");
                setError(null);
              }}
              className={`py-2 rounded text-[13px] font-semibold transition-colors ${
                mode === "invite"
                  ? "bg-light-surface-container-lowest dark:bg-dark-surface-container shadow-sm"
                  : "text-light-on-surface-variant dark:text-dark-on-surface-variant"
              }`}
            >
              Accept Invite
            </button>
          </div>

          {error && (
            <div className="rounded-md bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container px-4 py-3 text-[13px] font-medium">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            {mode === "login" ? (
              <div className="flex flex-col gap-1">
                <label htmlFor="faculty-email" className="text-[12px] font-semibold">
                  Faculty Email
                </label>
                <input
                  id="faculty-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="faculty@placewise.edu"
                  className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                />
              </div>
            ) : (
              <>
                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">One-Time Invite Token</label>
                  <input
                    required
                    value={inviteToken}
                    onChange={(e) => setInviteToken(e.target.value)}
                    placeholder="Paste invite token"
                    className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label className="text-[12px] font-semibold">Full Name</label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Prof. Meera Iyer"
                    className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                </div>
              </>
            )}

            <div className="flex flex-col gap-1">
              <label htmlFor="faculty-password" className="text-[12px] font-semibold">
                Password {mode === "invite" && "(min 8 characters)"}
              </label>
              <input
                id="faculty-password"
                type="password"
                required
                minLength={mode === "invite" ? 8 : 1}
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
                ? "Sign in as Faculty"
                : "Activate Faculty Account"}
            </button>
          </form>

          {demoMode && mode === "login" && (
            <div className="rounded-md bg-light-amber-container/70 dark:bg-dark-amber-container/60 p-3 text-[12px] text-light-on-amber-container dark:text-dark-on-amber-container flex items-center justify-between gap-2">
              <div>
                <strong>DEMO_MODE:</strong> <code>faculty@placewise.edu</code> /{" "}
                <code>FacultyDemo123!</code>
              </div>
              <button
                type="button"
                onClick={() => {
                  setEmail("faculty@placewise.edu");
                  setPassword("FacultyDemo123!");
                }}
                className="underline font-semibold whitespace-nowrap"
              >
                Fill demo
              </button>
            </div>
          )}

          <div className="text-center text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Looking for student access?{" "}
            <Link href="/login/student" className="text-light-primary dark:text-dark-primary font-semibold underline">
              Student login
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
