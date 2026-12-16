"use client";

import {
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Database,
  FileSpreadsheet,
  SlidersHorizontal,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type AuditLogRow = {
  id: number;
  actor_user_id: string | null;
  action: string;
  details: Record<string, unknown>;
  created_at: string | null;
};

type DashboardData = {
  totals: { pending: number; approved: number; rejected: number; total: number };
  by_company: Array<{
    company_name: string;
    pending: number;
    approved: number;
    rejected: number;
    total: number;
  }>;
  by_department: Array<{
    department: string;
    pending: number;
    approved: number;
    rejected: number;
    total: number;
  }>;
};

export default function FacultyConsolePage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showNames, setShowNames] = useState(false);
  const [logs, setLogs] = useState<AuditLogRow[]>([]);
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);

  const [inviteEmail, setInviteEmail] = useState("");
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  async function loadFacultyData() {
    setLoading(true);
    setError(null);
    try {
      const [priv, audit, dash] = await Promise.all([
        apiFetch<{ show_student_names_public: boolean }>("/api/faculty/settings/privacy"),
        apiFetch<{ logs: AuditLogRow[] }>("/api/faculty/audit-logs"),
        apiFetch<DashboardData>("/api/faculty/dashboard"),
      ]);
      setShowNames(priv.show_student_names_public);
      setLogs(audit.logs);
      setDashboard(dash);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Faculty access required");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadFacultyData();
  }, []);

  async function togglePrivacy(nextVal: boolean) {
    setStatusMsg(null);
    setError(null);
    try {
      const res = await apiFetch<{ show_student_names_public: boolean }>(
        "/api/faculty/settings/privacy",
        {
          method: "PUT",
          body: JSON.stringify({ show_student_names_public: nextVal }),
        }
      );
      setShowNames(res.show_student_names_public);
      setStatusMsg(
        `Public student identity display set to ${res.show_student_names_public ? "ON (consented only)" : "OFF"} and logged.`
      );
      const audit = await apiFetch<{ logs: AuditLogRow[] }>("/api/faculty/audit-logs");
      setLogs(audit.logs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update setting");
    }
  }

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    setCreatedToken(null);
    setError(null);
    try {
      const res = await apiFetch<{ invite_token: string; email: string }>("/api/faculty/invite", {
        method: "POST",
        body: JSON.stringify({ email: inviteEmail }),
      });
      setCreatedToken(res.invite_token);
      setInviteEmail("");
      const audit = await apiFetch<{ logs: AuditLogRow[] }>("/api/faculty/audit-logs");
      setLogs(audit.logs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create invite");
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="faculty" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold tracking-tight">Faculty &amp; Placement Cell Dashboard</h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Feedback collection analytics, moderation queue, catalog management, reports, and privacy controls.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              href="/faculty/moderation"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold"
            >
              <ClipboardCheck className="w-4 h-4" aria-hidden="true" />
              Moderation ({dashboard?.totals.pending ?? 0})
            </Link>
            <Link
              href="/faculty/manage"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container"
            >
              <Database className="w-4 h-4" aria-hidden="true" />
              Manage Catalog
            </Link>
            <Link
              href="/faculty/reports"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container"
            >
              <FileSpreadsheet className="w-4 h-4" aria-hidden="true" />
              Reports &amp; Import
            </Link>
            <Link
              href="/faculty/simulator"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container"
            >
              <SlidersHorizontal className="w-4 h-4" aria-hidden="true" />
              Model &amp; Allocator
            </Link>
          </div>
        </div>

        {loading && (
          <div className="p-6 rounded-lg border border-light-outline-variant dark:border-dark-outline-variant">
            Loading faculty dashboard...
          </div>
        )}

        {error && (
          <div className="rounded-lg bg-light-error-container text-light-on-error-container p-4 text-[14px] flex items-center justify-between gap-4">
            <span>{error}</span>
            <div className="flex items-center gap-3">
              <button type="button" onClick={loadFacultyData} className="underline font-semibold">
                Retry
              </button>
              <Link href="/login/faculty" className="underline font-semibold">
                Go to Faculty Login
              </Link>
            </div>
          </div>
        )}

        {statusMsg && (
          <div className="rounded-lg bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary p-4 text-[14px] font-medium">
            {statusMsg}
          </div>
        )}

        {!loading && !error && dashboard && (
          <>
            {/* Feedback Collection Totals */}
            <section className="grid grid-cols-2 lg:grid-cols-4 gap-4" aria-label="Feedback moderation summary">
              <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
                <div className="flex items-center justify-between text-[12px] font-semibold uppercase tracking-wider text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  <span>Total Experiences</span>
                  <ClipboardCheck className="w-4 h-4 text-light-primary dark:text-dark-primary" aria-hidden="true" />
                </div>
                <div className="mt-2 text-[28px] font-bold tabular-nums">{dashboard.totals.total}</div>
              </div>
              <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
                <div className="flex items-center justify-between text-[12px] font-semibold uppercase tracking-wider text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  <span>Approved (Indexed)</span>
                  <CheckCircle2 className="w-4 h-4 text-light-primary dark:text-dark-primary" aria-hidden="true" />
                </div>
                <div className="mt-2 text-[28px] font-bold tabular-nums text-light-primary dark:text-dark-primary">
                  {dashboard.totals.approved}
                </div>
              </div>
              <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
                <div className="flex items-center justify-between text-[12px] font-semibold uppercase tracking-wider text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  <span>Pending Review</span>
                  <Clock className="w-4 h-4 text-amber-600 dark:text-amber-400" aria-hidden="true" />
                </div>
                <div className="mt-2 text-[28px] font-bold tabular-nums text-amber-600 dark:text-amber-400">
                  {dashboard.totals.pending}
                </div>
              </div>
              <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
                <div className="flex items-center justify-between text-[12px] font-semibold uppercase tracking-wider text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  <span>Rejected</span>
                  <XCircle className="w-4 h-4 text-light-error" aria-hidden="true" />
                </div>
                <div className="mt-2 text-[28px] font-bold tabular-nums text-light-error">
                  {dashboard.totals.rejected}
                </div>
              </div>
            </section>

            {/* Feedback by Department Chart & Table */}
            <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
                <h2 className="text-[18px] font-semibold">Feedback by Department</h2>
                <div className="h-[260px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={dashboard.by_department}>
                      <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                      <XAxis dataKey="department" tick={{ fontSize: 12 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="approved" stackId="a" fill="#0d9488" name="Approved" />
                      <Bar dataKey="pending" stackId="a" fill="#d97706" name="Pending" />
                      <Bar dataKey="rejected" stackId="a" fill="#dc2626" name="Rejected" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
                <h2 className="text-[18px] font-semibold">Feedback Collected by Company</h2>
                <div className="overflow-x-auto max-h-[260px]">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-light-outline-variant dark:border-dark-outline-variant">
                      <tr>
                        <th className="py-2 pr-3 font-semibold">Company</th>
                        <th className="py-2 pr-3 font-semibold text-right">Approved</th>
                        <th className="py-2 pr-3 font-semibold text-right">Pending</th>
                        <th className="py-2 pr-3 font-semibold text-right">Rejected</th>
                        <th className="py-2 font-semibold text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                      {dashboard.by_company.map((row) => (
                        <tr key={row.company_name}>
                          <td className="py-2 pr-3 font-medium">{row.company_name}</td>
                          <td className="py-2 pr-3 text-right tabular-nums">{row.approved}</td>
                          <td className="py-2 pr-3 text-right tabular-nums">{row.pending}</td>
                          <td className="py-2 pr-3 text-right tabular-nums">{row.rejected}</td>
                          <td className="py-2 text-right font-semibold tabular-nums">{row.total}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </section>

            {/* Governance: Privacy Toggle + Faculty Invites */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
                <h2 className="text-[18px] font-semibold">Public Records Privacy Toggle</h2>
                <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  When OFF (default), public <code>/</code> displays aggregate company, role, CTC,
                  year, and branch counts only. When ON, only records with{" "}
                  <code>consent_given = true</code> show a graduate display name &amp; roll label.
                  CGPA, email, and phone are never exposed.
                </p>

                <div className="flex items-center justify-between p-4 rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high">
                  <div>
                    <div className="text-[14px] font-semibold">Show Consented Names Publicly</div>
                    <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Current state: <strong>{showNames ? "ENABLED" : "DISABLED"}</strong>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => togglePrivacy(!showNames)}
                    className={`px-4 py-2 rounded text-[13px] font-semibold ${
                      showNames
                        ? "bg-light-error text-light-on-error"
                        : "bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary"
                    }`}
                  >
                    {showNames ? "Turn OFF" : "Turn ON"}
                  </button>
                </div>
              </section>

              <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
                <h2 className="text-[18px] font-semibold">Invite New Faculty Member</h2>
                <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  Faculty accounts cannot self-register. Issue a single-use invite token valid for 48 hours.
                </p>

                <form onSubmit={handleInvite} className="flex gap-2">
                  <input
                    type="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="new.faculty@placewise.edu"
                    className="flex-1 rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <button
                    type="submit"
                    className="px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold"
                  >
                    Create Invite
                  </button>
                </form>

                {createdToken && (
                  <div className="rounded-md bg-light-amber-container text-light-on-amber-container p-3 text-[12px] break-all">
                    <strong>One-time invite token:</strong> <code>{createdToken}</code>
                  </div>
                )}
              </section>
            </div>

            {/* Audit Logs */}
            <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-3">
              <h2 className="text-[18px] font-semibold">Audit Log</h2>
              {logs.length === 0 ? (
                <p className="text-[13px] text-light-on-surface-variant">No audit events recorded yet.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-light-outline-variant dark:border-dark-outline-variant">
                      <tr>
                        <th className="py-2 pr-4 font-semibold">ID</th>
                        <th className="py-2 pr-4 font-semibold">Action</th>
                        <th className="py-2 pr-4 font-semibold">Details</th>
                        <th className="py-2 font-semibold">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                      {logs.map((log) => (
                        <tr key={log.id}>
                          <td className="py-2 pr-4 tabular-nums">#{log.id}</td>
                          <td className="py-2 pr-4 font-semibold">{log.action}</td>
                          <td className="py-2 pr-4 font-mono text-[12px]">{JSON.stringify(log.details)}</td>
                          <td className="py-2 text-light-on-surface-variant">{log.created_at}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
