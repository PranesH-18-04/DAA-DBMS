"use client";

import { Download, FileUp, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch, ensureCsrfToken } from "@/lib/api";

type ReportRow = {
  company_name: string;
  industry_or_domain: string;
  role_title: string | null;
  total_candidates: number;
  selected_count: number;
  unselected_count: number;
  selection_rate_pct: number;
  avg_package_lpa: number;
  median_package_lpa: number;
  max_package_lpa: number;
};

type ImportResult = {
  imported_count: number;
  rejected_count: number;
  rejected_rows: Array<{ row_number: number; reason: string }>;
};

export default function FacultyReportsPage() {
  const [groupBy, setGroupBy] = useState<"company" | "role">("company");
  const [rows, setRows] = useState<ReportRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<ImportResult | null>(null);

  async function loadSummary(mode: "company" | "role") {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<{ rows: ReportRow[] }>(
        `/api/faculty/reports/summary?group_by=${mode}`
      );
      setRows(data.rows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reports");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadSummary(groupBy);
  }, [groupBy]);

  async function handleImport(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setImportResult(null);
    if (!selectedFile) {
      setError("Please select a CSV or JSON file first.");
      return;
    }
    setImporting(true);
    try {
      const csrf = await ensureCsrfToken();
      const form = new FormData();
      form.append("consent_confirmed", consentConfirmed ? "true" : "false");
      form.append("file", selectedFile);

      const res = await fetch("/api/faculty/placements/import", {
        method: "POST",
        headers: csrf ? { "X-CSRF-Token": csrf } : {},
        body: form,
        credentials: "include",
      });
      const body = await res.json();
      if (!res.ok) {
        throw new Error(body.detail || `Import failed (${res.status})`);
      }
      setImportResult(body as ImportResult);
      await loadSummary(groupBy);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    } finally {
      setImporting(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="faculty-reports" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold tracking-tight">Reports, CSV Export &amp; Consented Import</h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Company-wise and role-wise placement statistics with formula-injection-safe CSV exports and consented data imports.
            </p>
          </div>
          <Link href="/faculty" className="text-[13px] font-semibold underline">
            Back to Dashboard
          </Link>
        </div>

        {error && (
          <div className="rounded-lg bg-light-error-container text-light-on-error-container p-4 text-[14px]">
            {error}
          </div>
        )}

        {/* Reports & Export */}
        <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setGroupBy("company")}
                className={`px-4 py-2 rounded text-[13px] font-semibold ${
                  groupBy === "company"
                    ? "bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary"
                    : "border border-light-outline-variant dark:border-dark-outline-variant"
                }`}
              >
                Company-wise Report
              </button>
              <button
                type="button"
                onClick={() => setGroupBy("role")}
                className={`px-4 py-2 rounded text-[13px] font-semibold ${
                  groupBy === "role"
                    ? "bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary"
                    : "border border-light-outline-variant dark:border-dark-outline-variant"
                }`}
              >
                Role-wise Report
              </button>
            </div>

            <div className="flex flex-wrap gap-2">
              <a
                href={`/api/faculty/reports/export?group_by=${groupBy}`}
                download={`placewise_${groupBy}_report.csv`}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold"
              >
                <Download className="w-4 h-4" aria-hidden="true" />
                Export {groupBy === "company" ? "Company" : "Role"} CSV
              </a>
            </div>
          </div>

          <p className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
            CSV exports escape cells beginning with <code>= + - @</code> against spreadsheet formula injection and exclude all emails, phone numbers, CGPA, and author identity.
          </p>

          {loading ? (
            <div className="p-4 text-[13px]">Loading report rows...</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[13px]">
                <thead className="border-b border-light-outline-variant dark:border-dark-outline-variant">
                  <tr>
                    <th className="py-2 pr-3">Company</th>
                    {groupBy === "role" && <th className="py-2 pr-3">Role</th>}
                    <th className="py-2 pr-3">{groupBy === "company" ? "Industry" : "Domain"}</th>
                    <th className="py-2 pr-3 text-right">Candidates</th>
                    <th className="py-2 pr-3 text-right">Selected</th>
                    <th className="py-2 pr-3 text-right">Selection %</th>
                    <th className="py-2 pr-3 text-right">Avg LPA</th>
                    <th className="py-2 text-right">Max LPA</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                  {rows.map((r, idx) => (
                    <tr key={`${r.company_name}-${r.role_title ?? idx}`}>
                      <td className="py-2 pr-3 font-semibold">{r.company_name}</td>
                      {groupBy === "role" && <td className="py-2 pr-3">{r.role_title}</td>}
                      <td className="py-2 pr-3">{r.industry_or_domain}</td>
                      <td className="py-2 pr-3 text-right tabular-nums">{r.total_candidates}</td>
                      <td className="py-2 pr-3 text-right tabular-nums">{r.selected_count}</td>
                      <td className="py-2 pr-3 text-right tabular-nums">{r.selection_rate_pct}%</td>
                      <td className="py-2 pr-3 text-right tabular-nums">{r.avg_package_lpa}</td>
                      <td className="py-2 text-right tabular-nums">{r.max_package_lpa}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Consented CSV/JSON Import */}
        <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-light-primary dark:text-dark-primary" aria-hidden="true" />
            <h2 className="text-[18px] font-semibold">Consented CSV / JSON Placement Import</h2>
          </div>
          <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Max 2 MB and 1,000 rows per upload. Existing roll keys are never overwritten silently; invalid or duplicate rows appear in the rejected-rows report.
          </p>

          <form onSubmit={handleImport} className="flex flex-col gap-4 max-w-xl">
            <input
              type="file"
              accept=".csv,.json,text/csv,application/json"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="text-[13px]"
            />
            <label className="inline-flex items-start gap-2 text-[13px]">
              <input
                type="checkbox"
                checked={consentConfirmed}
                onChange={(e) => setConsentConfirmed(e.target.checked)}
                className="mt-1"
              />
              <span>
                I confirm institutional authorization and documented student consent (<code>consent_confirmed = true</code>) for importing these placement records.
              </span>
            </label>
            <button
              type="submit"
              disabled={importing}
              className="inline-flex items-center justify-center gap-2 px-4 py-2 w-fit rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold disabled:opacity-60"
            >
              <FileUp className="w-4 h-4" aria-hidden="true" />
              {importing ? "Importing..." : "Upload & Validate"}
            </button>
          </form>

          {importResult && (
            <div className="rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high p-4 flex flex-col gap-2 text-[13px]">
              <div>
                <strong>Imported:</strong> {importResult.imported_count} &middot;{" "}
                <strong>Rejected:</strong> {importResult.rejected_count}
              </div>
              {importResult.rejected_rows.length > 0 && (
                <ul className="list-disc pl-5 text-light-error space-y-1">
                  {importResult.rejected_rows.map((rr) => (
                    <li key={rr.row_number}>
                      Row {rr.row_number}: {rr.reason}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
