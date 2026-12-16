"use client";

import { AlertCircle, CheckCircle2, RefreshCw, ShieldAlert, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type ModerationItem = {
  id: number;
  company_name: string;
  role_title: string;
  difficulty: string;
  technologies: string[];
  topics: string[];
  technical_questions: string[];
  hr_questions: string[];
  preparation_notes: string;
  sanitized_content: string;
  raw_submission: {
    technologies?: string[];
    rounds?: Array<{ round_number: number; round_type: string; summary: string }>;
    technical_questions?: string[];
    hr_questions?: string[];
    preparation_notes?: string;
  } | null;
  status: "pending" | "approved" | "rejected";
  moderation_note: string | null;
};

export default function FacultyModerationPage() {
  const [statusFilter, setStatusFilter] = useState<"pending" | "approved" | "rejected" | "all">("pending");
  const [items, setItems] = useState<ModerationItem[]>([]);
  const [notesById, setNotesById] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ items: ModerationItem[] }>(
        `/api/faculty/moderation?status=${statusFilter}`
      );
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Faculty access required");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  async function decide(expId: number, action: "approve" | "reject") {
    setBusyId(expId);
    setError(null);
    setBanner(null);
    try {
      const res = await apiFetch<{ status: string; embedding_warning?: string | null }>(
        `/api/faculty/moderation/${expId}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            action,
            moderation_note: notesById[expId] || "",
          }),
        }
      );
      setBanner(
        `Experience #${expId} marked ${res.status}. Raw submission text permanently deleted.${
          res.embedding_warning ? ` (${res.embedding_warning})` : ""
        }`
      );
      await loadQueue();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Moderation update failed");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="faculty-moderation" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold tracking-tight">Experience Moderation Queue</h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Compare raw vs PII-scrubbed submissions side-by-side for pending items. Raw text is
              permanently deleted on approval or rejection.
            </p>
          </div>
          <Link
            href="/faculty"
            className="px-4 py-2 rounded border border-light-outline-variant dark:border-dark-outline-variant text-[13px] font-semibold"
          >
            Back to Faculty Console
          </Link>
        </div>

        <div className="flex flex-wrap gap-2">
          {(["pending", "approved", "rejected", "all"] as const).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`px-4 py-1.5 rounded-full text-[13px] font-semibold capitalize border ${
                statusFilter === st
                  ? "bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border-transparent"
                  : "border-light-outline-variant dark:border-dark-outline-variant"
              }`}
            >
              {st}
            </button>
          ))}
        </div>

        {banner && (
          <div className="rounded-lg bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary p-4 text-[13px] font-medium">
            {banner}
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
            <button type="button" onClick={loadQueue} className="inline-flex items-center gap-1 underline font-semibold">
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
              Retry
            </button>
          </div>
        )}

        {loading ? (
          <div className="p-8 rounded-lg border border-light-outline-variant animate-pulse">
            Loading moderation queue...
          </div>
        ) : items.length === 0 ? (
          <div className="p-8 rounded-lg border border-light-outline-variant text-center text-[14px] text-light-on-surface-variant">
            No {statusFilter} submissions found.
          </div>
        ) : (
          <div className="flex flex-col gap-5">
            {items.map((item) => (
              <article
                key={item.id}
                className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-[18px] font-bold">
                      #{item.id} · {item.company_name} — {item.role_title}
                    </h2>
                    <div className="text-[12px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Difficulty: {item.difficulty} · Topics: {item.topics.join(", ")} · Status:{" "}
                      <strong className="uppercase">{item.status}</strong>
                    </div>
                  </div>
                </div>

                {item.status === "pending" && item.raw_submission ? (
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    <div className="rounded-md border border-light-amber/40 bg-light-amber-container/30 dark:bg-dark-amber-container/25 p-4 text-[13px] flex flex-col gap-2">
                      <div className="font-semibold flex items-center gap-1.5 text-light-amber dark:text-dark-amber">
                        <ShieldAlert className="w-4 h-4" aria-hidden="true" />
                        Raw Submission (Pending Only — Deleted After Decision)
                      </div>
                      <div>
                        <strong>Notes:</strong> {item.raw_submission.preparation_notes}
                      </div>
                      <div>
                        <strong>Tech Questions:</strong>{" "}
                        {(item.raw_submission.technical_questions || []).join(" | ")}
                      </div>
                      <div>
                        <strong>HR Questions:</strong>{" "}
                        {(item.raw_submission.hr_questions || []).join(" | ")}
                      </div>
                    </div>

                    <div className="rounded-md border border-light-primary/30 bg-light-primary/5 dark:bg-dark-primary/10 p-4 text-[13px] flex flex-col gap-2">
                      <div className="font-semibold text-light-primary dark:text-dark-primary">
                        Scrubbed Public Version (Stored &amp; Indexed)
                      </div>
                      <div>
                        <strong>Notes:</strong> {item.preparation_notes}
                      </div>
                      <div>
                        <strong>Tech Questions:</strong> {item.technical_questions.join(" | ")}
                      </div>
                      <div>
                        <strong>HR Questions:</strong> {item.hr_questions.join(" | ")}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="rounded-md bg-light-surface-container-low dark:bg-dark-surface-container-high p-4 text-[13px]">
                    <strong>Scrubbed Content:</strong> {item.sanitized_content}
                    {item.moderation_note && (
                      <div className="mt-1 text-[12px] italic">
                        Moderation note: {item.moderation_note}
                      </div>
                    )}
                  </div>
                )}

                {item.status === "pending" && (
                  <div className="flex flex-wrap items-center gap-3 pt-2">
                    <input
                      value={notesById[item.id] || ""}
                      onChange={(e) =>
                        setNotesById((prev) => ({ ...prev, [item.id]: e.target.value }))
                      }
                      placeholder="Optional moderation note (required clarity for rejections)"
                      className="flex-1 min-w-[240px] rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => decide(item.id, "approve")}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold disabled:opacity-60"
                    >
                      <CheckCircle2 className="w-4 h-4" aria-hidden="true" />
                      Approve &amp; Index
                    </button>
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => decide(item.id, "reject")}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-light-error dark:bg-dark-error text-light-on-error dark:text-dark-on-error text-[13px] font-semibold disabled:opacity-60"
                    >
                      <XCircle className="w-4 h-4" aria-hidden="true" />
                      Reject
                    </button>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
