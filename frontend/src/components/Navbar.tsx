"use client";

import { GraduationCap, Moon, Sun } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

export type CurrentUser = {
  id: string;
  email: string;
  role: "student" | "faculty";
  full_name: string;
  demo_mode?: boolean;
};

type SessionProbe = {
  authenticated: boolean;
  user: CurrentUser | null;
};

export function Navbar({
  active = "records",
  onUserLoaded,
}: {
  active?:
    | "records"
    | "student"
    | "student-profile"
    | "student-gaps"
    | "student-chances"
    | "student-experiences"
    | "student-assistant"
    | "faculty"
    | "faculty-simulator"
    | "faculty-moderation"
    | "faculty-manage"
    | "faculty-reports"
    | "login";
  onUserLoaded?: (user: CurrentUser | null) => void;
}) {
  const [dark, setDark] = useState(false);
  const [user, setUser] = useState<CurrentUser | null>(null);

  useEffect(() => {
    try {
      const saved = localStorage.getItem("placewise-theme");
      if (saved === "dark") {
        document.documentElement.classList.add("dark");
        setDark(true);
      }
    } catch {
      // ignore storage failure
    }

    fetch("/api/auth/session", { credentials: "include" })
      .then((res) => (res.ok ? res.json() : { authenticated: false, user: null }))
      .then((data: SessionProbe) => {
        const currentUser = data?.authenticated ? data.user : null;
        setUser(currentUser);
        onUserLoaded?.(currentUser);
      })
      .catch(() => {
        setUser(null);
        onUserLoaded?.(null);
      });
  }, [onUserLoaded]);

  function toggleTheme() {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    try {
      localStorage.setItem("placewise-theme", next ? "dark" : "light");
    } catch {
      // ignore
    }
  }

  async function handleLogout() {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setUser(null);
    onUserLoaded?.(null);
    window.location.href = "/";
  }

  return (
    <header className="sticky top-0 z-30 bg-light-surface-container-lowest dark:bg-dark-surface-container-low border-b border-light-outline-variant dark:border-dark-outline-variant">
      <div className="max-w-[1280px] mx-auto px-4 sm:px-6 py-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-6 sm:gap-8">
          <Link
            href="/"
            className="flex items-center gap-2.5 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary dark:focus-visible:ring-dark-primary"
          >
            <span className="inline-flex items-center justify-center w-9 h-9 rounded-md bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary shrink-0">
              <GraduationCap className="w-5 h-5" aria-hidden="true" />
            </span>
            <span className="text-[18px] font-semibold tracking-tight text-light-on-surface dark:text-dark-on-surface">
              PlaceWise
            </span>
          </Link>

          <nav aria-label="Primary navigation" className="hidden md:flex items-center gap-6">
            <Link
              href="/"
              className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                active === "records"
                  ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                  : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
              }`}
            >
              Placement records
            </Link>
            {user?.role === "student" ? (
              <>
                <Link
                  href="/student"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "student"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Workspace
                </Link>
                <Link
                  href="/student/profile"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "student-profile"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Profile
                </Link>
                <Link
                  href="/student/gaps"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "student-gaps"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Skill Gaps
                </Link>
                <Link
                  href="/student/chances"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "student-chances"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Chances
                </Link>
                <Link
                  href="/student/experiences"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "student-experiences"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Experiences
                </Link>
                <Link
                  href="/student/assistant"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "student-assistant"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Assistant
                </Link>
              </>
            ) : user?.role === "faculty" ? (
              <>
                <Link
                  href="/faculty"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "faculty"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Console
                </Link>
                <Link
                  href="/faculty/moderation"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "faculty-moderation"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Moderation
                </Link>
                <Link
                  href="/faculty/simulator"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "faculty-simulator"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Model &amp; Allocator
                </Link>
                <Link
                  href="/faculty/manage"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "faculty-manage"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Manage
                </Link>
                <Link
                  href="/faculty/reports"
                  className={`text-[14px] font-semibold py-1 border-b-2 transition-colors ${
                    active === "faculty-reports"
                      ? "text-light-primary dark:text-dark-primary border-light-primary dark:border-dark-primary"
                      : "text-light-on-surface-variant dark:text-dark-on-surface-variant border-transparent hover:text-light-on-surface dark:hover:text-dark-on-surface"
                  }`}
                >
                  Reports
                </Link>
              </>
            ) : (
              <>
                <a
                  href="/#branch-chart"
                  className="text-[14px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface py-1"
                >
                  Branch outcomes
                </a>
                <a
                  href="/#methodology"
                  className="text-[14px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface py-1"
                >
                  Methodology
                </a>
              </>
            )}
          </nav>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            id="theme-toggle"
            type="button"
            onClick={toggleTheme}
            aria-label="Toggle color theme"
            className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant hover:bg-light-surface-container dark:hover:bg-dark-surface-container-high transition-colors shrink-0"
          >
            {dark ? (
              <Sun className="w-5 h-5" aria-hidden="true" />
            ) : (
              <Moon className="w-5 h-5" aria-hidden="true" />
            )}
          </button>

          {user ? (
            <>
              <Link
                href={user.role === "faculty" ? "/faculty" : "/student"}
                className="inline-flex items-center justify-center gap-2 px-4 py-2 min-h-[40px] rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[14px] font-semibold hover:opacity-90 transition-opacity"
              >
                {user.role === "faculty" ? "Faculty Console" : "Student Portal"}
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center justify-center px-4 py-2 min-h-[40px] rounded bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface dark:text-dark-on-surface text-[14px] font-semibold hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container-high"
              >
                Logout
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login/faculty"
                className="inline-flex items-center justify-center px-4 py-2 min-h-[40px] rounded bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface dark:text-dark-on-surface text-[14px] font-semibold hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container-high transition-colors"
              >
                Faculty login
              </Link>
              <Link
                href="/login/student"
                className="inline-flex items-center justify-center px-4 py-2 min-h-[40px] rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[14px] font-semibold hover:bg-light-primary-container dark:hover:opacity-90 transition-colors"
              >
                Student login
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
