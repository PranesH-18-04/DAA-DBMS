"use client";

import { AlertCircle, RefreshCw, ShieldCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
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

type SummaryResponse = {
  show_student_names_public: boolean;
  contains_sample_data: boolean;
  kpis: {
    total_offers: number;
    total_companies: number;
    avg_package_lpa: number;
    median_package_lpa: number;
    highest_package_lpa: number;
  };
  branch_breakdown: { branch: string; offers: number; avg_lpa: number }[];
  year_trends: { academic_year: number; offers: number; avg_lpa: number; median_lpa: number }[];
  company_role_offers: {
    company_name: string;
    role_title: string;
    branches: string;
    offers: number;
    median_lpa: number;
    ctc_min_lpa: number;
    ctc_max_lpa: number;
  }[];
};

type PublicRecord = {
  id: number;
  company_name: string;
  industry: string;
  role_title: string;
  domain: string;
  ctc_min_lpa: number;
  ctc_max_lpa: number;
  academic_year: number;
  branch: string;
  package_lpa: number;
  is_sample: boolean;
  student_display_name?: string | null;
  student_roll_label?: string | null;
};

type RecordsResponse = {
  show_student_names_public: boolean;
  contains_sample_data: boolean;
  records: PublicRecord[];
};

export default function PublicPlacementRecordsPage() {
  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [recordsData, setRecordsData] = useState<RecordsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadCount, setReloadCount] = useState(0);

  const [yearFilter, setYearFilter] = useState<string>("all");
  const [branchFilter, setBranchFilter] = useState<string>("all");
  const [companyQuery, setCompanyQuery] = useState<string>("");

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const sumParams = new URLSearchParams();
        const recParams = new URLSearchParams();
        if (yearFilter !== "all") {
          sumParams.set("year", yearFilter);
          recParams.set("year", yearFilter);
        }
        if (branchFilter !== "all") {
          sumParams.set("branch", branchFilter);
          recParams.set("branch", branchFilter);
        }
        if (companyQuery.trim()) {
          recParams.set("company", companyQuery.trim());
        }
        recParams.set("limit", "150");

        const [sumRes, recRes] = await Promise.all([
          fetch(`/api/public/placements/summary?${sumParams.toString()}`, {
            signal: controller.signal,
          }),
          fetch(`/api/public/placements/records?${recParams.toString()}`, {
            signal: controller.signal,
          }),
        ]);
        if (!sumRes.ok || !recRes.ok) {
          const failedCode = !sumRes.ok ? sumRes.status : recRes.status;
          throw new Error(`Placement API returned HTTP ${failedCode}. Check that the backend and database are running.`);
        }
        const [sumJson, recJson] = (await Promise.all([
          sumRes.json(),
          recRes.json(),
        ])) as [SummaryResponse, RecordsResponse];
        setSummary(sumJson);
        setRecordsData(recJson);
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setSummary(null);
        setRecordsData(null);
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load placement records from /api/public/placements."
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }
    load();
    return () => controller.abort();
  }, [yearFilter, branchFilter, companyQuery, reloadCount]);

  const filteredOffers = useMemo(() => {
    if (!summary) return [];
    const q = companyQuery.trim().toLowerCase();
    if (!q) return summary.company_role_offers;
    return summary.company_role_offers.filter(
      (r) =>
        r.company_name.toLowerCase().includes(q) ||
        r.role_title.toLowerCase().includes(q)
    );
  }, [summary, companyQuery]);

  const showSampleBadge =
    summary?.contains_sample_data || recordsData?.contains_sample_data;

  function renderKpiValue(formatted: string | null, accentClass = "") {
    if (loading && !summary) {
      return (
        <div
          className="mt-2 h-8 w-24 rounded bg-light-surface-container-low dark:bg-dark-surface-container-high animate-pulse"
          aria-label="Loading metric"
        />
      );
    }
    if (error && !summary) {
      return (
        <div className="mt-2 text-[14px] font-semibold text-light-error dark:text-dark-error">
          Unavailable
        </div>
      );
    }
    return (
      <div className={`mt-2 text-[28px] font-bold tabular-nums ${accentClass}`}>
        {formatted ?? "0"}
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="records" />

      <main
        id="records"
        className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-8"
      >
        {/* Hero & Sample Banner */}
        <section className="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary">
                <ShieldCheck className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                Public Aggregate Records
              </span>
              {showSampleBadge && (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-light-amber-container dark:bg-dark-amber-container text-light-on-amber-container dark:text-dark-on-amber-container">
                  SAMPLE DATA
                </span>
              )}
            </div>
            <h1 className="text-[32px] sm:text-[40px] leading-tight font-bold tracking-tight">
              Campus Placement Records
            </h1>
            <p className="text-[15px] text-light-on-surface-variant dark:text-dark-on-surface-variant max-w-2xl">
              Verified recruiter packages, branch outcomes, and multi-year hiring trends. Student
              identities remain hidden unless explicitly enabled by faculty with graduate consent.
            </p>
          </div>

          <div className="text-[12px] font-semibold px-3 py-2 rounded-md border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-lowest dark:bg-dark-surface-container self-start md:self-auto">
            Student Names:{" "}
            <span
              className={
                summary?.show_student_names_public
                  ? "text-light-primary dark:text-dark-primary"
                  : "text-light-on-surface-variant dark:text-dark-on-surface-variant"
              }
            >
              {summary
                ? summary.show_student_names_public
                  ? "Consented Only (ON)"
                  : "Hidden (OFF)"
                : loading
                ? "Checking..."
                : "Unavailable"}
            </span>
          </div>
        </section>

        {/* Error Alert with Retry */}
        {error && (
          <div
            role="alert"
            className="rounded-lg border border-light-error dark:border-dark-error bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container p-4 flex flex-wrap items-center justify-between gap-4"
          >
            <div className="flex items-start gap-3">
              <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" aria-hidden="true" />
              <div>
                <div className="text-[14px] font-semibold">Unable to load placement data</div>
                <div className="text-[13px] opacity-90">{error}</div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setReloadCount((c) => c + 1)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded bg-light-error dark:bg-dark-error text-light-on-error dark:text-dark-on-error text-[13px] font-semibold hover:opacity-90"
            >
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
              Retry
            </button>
          </div>
        )}

        {/* KPI Cards */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
            <div className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Total Verified Offers
            </div>
            {renderKpiValue(
              summary ? String(summary.kpis.total_offers) : null,
              "text-light-primary dark:text-dark-primary"
            )}
          </div>

          <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
            <div className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Recruiting Companies
            </div>
            {renderKpiValue(summary ? String(summary.kpis.total_companies) : null)}
          </div>

          <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
            <div className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Median Package
            </div>
            {renderKpiValue(
              summary ? `${summary.kpis.median_package_lpa.toFixed(1)} LPA` : null
            )}
          </div>

          <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
            <div className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Highest Package
            </div>
            {renderKpiValue(
              summary ? `${summary.kpis.highest_package_lpa.toFixed(1)} LPA` : null,
              "text-light-amber dark:text-dark-amber"
            )}
          </div>
        </section>

        {/* Filters */}
        <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-4 flex flex-wrap items-end gap-4">
          <div className="flex flex-col gap-1 min-w-[140px]">
            <label
              htmlFor="filter-year"
              className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant"
            >
              Academic Year
            </label>
            <select
              id="filter-year"
              value={yearFilter}
              onChange={(e) => setYearFilter(e.target.value)}
              className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
            >
              <option value="all">All years</option>
              <option value="2026">2026</option>
              <option value="2025">2025</option>
              <option value="2024">2024</option>
            </select>
          </div>

          <div className="flex flex-col gap-1 min-w-[140px]">
            <label
              htmlFor="filter-branch"
              className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant"
            >
              Branch
            </label>
            <select
              id="filter-branch"
              value={branchFilter}
              onChange={(e) => setBranchFilter(e.target.value)}
              className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
            >
              <option value="all">All branches</option>
              <option value="CSE">CSE</option>
              <option value="IT">IT</option>
              <option value="ECE">ECE</option>
              <option value="EEE">EEE</option>
              <option value="ME">ME</option>
            </select>
          </div>

          <div className="flex flex-col gap-1 flex-1 min-w-[200px]">
            <label
              htmlFor="filter-company"
              className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant"
            >
              Company Search
            </label>
            <input
              id="filter-company"
              type="text"
              placeholder="Filter by company name..."
              value={companyQuery}
              onChange={(e) => setCompanyQuery(e.target.value)}
              className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
            />
          </div>

          <button
            type="button"
            onClick={() => {
              setYearFilter("all");
              setBranchFilter("all");
              setCompanyQuery("");
            }}
            className="px-4 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[14px] font-semibold hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container-high"
          >
            Reset
          </button>
        </section>

        {/* Recharts Branch & Year Charts */}
        <section id="branch-chart" className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
            <h2 className="text-[18px] font-semibold mb-1">Branch-wise Offers &amp; Avg CTC</h2>
            <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant mb-4">
              Selected offers aggregated strictly from <code>public_placements</code>
            </p>
            <div className="h-[270px] w-full">
              {loading && !summary ? (
                <div className="h-full w-full rounded bg-light-surface-container-low dark:bg-dark-surface-container-high animate-pulse" />
              ) : error && !summary ? (
                <div className="h-full flex flex-col items-center justify-center gap-2 text-[14px] text-light-error dark:text-dark-error">
                  <span>Failed to load branch chart.</span>
                  <button
                    type="button"
                    onClick={() => setReloadCount((c) => c + 1)}
                    className="underline font-semibold"
                  >
                    Retry
                  </button>
                </div>
              ) : summary && summary.branch_breakdown.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.branch_breakdown}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                    <XAxis dataKey="branch" stroke="#64748B" />
                    <YAxis stroke="#64748B" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111C2D",
                        borderColor: "#334155",
                        color: "#E2E8F0",
                        borderRadius: "8px",
                      }}
                    />
                    <Legend />
                    <Bar dataKey="offers" name="Offers" fill="#0F766E" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="avg_lpa" name="Avg CTC (LPA)" fill="#D97706" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  No matching branch records.
                </div>
              )}
            </div>
          </div>

          <div className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5">
            <h2 className="text-[18px] font-semibold mb-1">Year-over-Year Placement Trend</h2>
            <p className="text-[13px] text-light-on-surface-variant dark:text-dark-on-surface-variant mb-4">
              Offers and median package (LPA) across academic years
            </p>
            <div className="h-[270px] w-full">
              {loading && !summary ? (
                <div className="h-full w-full rounded bg-light-surface-container-low dark:bg-dark-surface-container-high animate-pulse" />
              ) : error && !summary ? (
                <div className="h-full flex flex-col items-center justify-center gap-2 text-[14px] text-light-error dark:text-dark-error">
                  <span>Failed to load year trend chart.</span>
                  <button
                    type="button"
                    onClick={() => setReloadCount((c) => c + 1)}
                    className="underline font-semibold"
                  >
                    Retry
                  </button>
                </div>
              ) : summary && summary.year_trends.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.year_trends}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                    <XAxis dataKey="academic_year" stroke="#64748B" />
                    <YAxis stroke="#64748B" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111C2D",
                        borderColor: "#334155",
                        color: "#E2E8F0",
                        borderRadius: "8px",
                      }}
                    />
                    <Legend />
                    <Bar dataKey="offers" name="Offers" fill="#0F766E" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="median_lpa" name="Median LPA" fill="#D97706" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  No matching year records.
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Recruiter Summary Table + Detailed Records */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div className="lg:col-span-7 flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-[20px] font-semibold">Recruiter Offers Summary</h2>
              <span className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">
                {filteredOffers.length} roles
              </span>
            </div>
            <div className="overflow-x-auto rounded-lg border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-lowest dark:bg-dark-surface-container">
              <table className="w-full text-left border-collapse">
                <thead className="bg-light-surface-container-low dark:bg-dark-surface-container-high border-b border-light-outline-variant dark:border-dark-outline-variant">
                  <tr>
                    <th className="px-4 py-3 text-[12px] font-semibold">Company</th>
                    <th className="px-4 py-3 text-[12px] font-semibold">Role</th>
                    <th className="px-4 py-3 text-[12px] font-semibold">Branches</th>
                    <th className="px-4 py-3 text-[12px] font-semibold text-right">Offers</th>
                    <th className="px-4 py-3 text-[12px] font-semibold text-right">Range / Median</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                  {filteredOffers.map((row) => (
                    <tr
                      key={`${row.company_name}-${row.role_title}`}
                      className="hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container-high transition-colors"
                    >
                      <td className="px-4 py-3 font-semibold text-[14px]">{row.company_name}</td>
                      <td className="px-4 py-3 text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        {row.role_title}
                      </td>
                      <td className="px-4 py-3 text-[12px] font-semibold">{row.branches}</td>
                      <td className="px-4 py-3 text-[14px] text-right tabular-nums">{row.offers}</td>
                      <td className="px-4 py-3 text-[14px] font-semibold text-light-primary dark:text-dark-primary text-right tabular-nums">
                        {row.ctc_min_lpa}–{row.ctc_max_lpa} ({row.median_lpa} LPA)
                      </td>
                    </tr>
                  ))}
                  {!loading && filteredOffers.length === 0 && (
                    <tr>
                      <td
                        colSpan={5}
                        className="px-4 py-6 text-center text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant"
                      >
                        {error ? "Could not load recruiter offers." : "No matching recruiter roles."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="lg:col-span-5 flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-[20px] font-semibold">Individual Verified Offers</h2>
              <span className="text-[12px] font-semibold text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">
                {recordsData?.records.length ?? 0} shown
              </span>
            </div>
            <div className="max-h-[480px] overflow-y-auto rounded-lg border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-lowest dark:bg-dark-surface-container divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
              {recordsData?.records.slice(0, 40).map((rec) => (
                <div key={rec.id} className="p-4 flex items-center justify-between gap-3">
                  <div>
                    <div className="font-semibold text-[14px]">
                      {rec.company_name} · {rec.role_title}
                    </div>
                    <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      {rec.academic_year} · {rec.branch}
                      {rec.student_display_name
                        ? ` · ${rec.student_display_name} (${rec.student_roll_label})`
                        : " · Identity hidden"}
                    </div>
                  </div>
                  <div className="text-right">
                    <span className="text-[14px] font-bold text-light-primary dark:text-dark-primary tabular-nums">
                      {rec.package_lpa.toFixed(1)} LPA
                    </span>
                  </div>
                </div>
              ))}
              {!loading && (!recordsData || recordsData.records.length === 0) && (
                <div className="p-6 text-center text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {error ? "Could not load individual offers." : "No records match the current filters."}
                </div>
              )}
            </div>
          </div>
        </section>

        <footer
          id="methodology"
          className="pt-6 border-t border-light-outline-variant dark:border-dark-outline-variant text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant flex flex-wrap justify-between gap-2"
        >
          <span>
            Public views query strictly <code>public_placements</code> (selected offers only; no
            CGPA, backlogs, emails, or phone numbers).
          </span>
          <span>Note: Records badged SAMPLE are synthetic demonstration data.</span>
        </footer>
      </main>
    </div>
  );
}
