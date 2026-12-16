"use client";

import { AlertCircle, AlertTriangle, Bot, Send, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type CatalogCompany = { id: number; name: string };
type AssistantResponse = {
  answer: string;
  citations: Array<{
    id: number;
    company_name: string;
    role_title: string;
    difficulty: string;
    topics: string[];
  }>;
  retrieved_experience_ids: number[];
  used_fallback: boolean;
  llm_model_used?: string | null;
  llm_error?: string | null;
  refused_no_data: boolean;
  embedding_warning: string | null;
};

export default function StudentAssistantPage() {
  const [companies, setCompanies] = useState<CatalogCompany[]>([]);
  const [companyId, setCompanyId] = useState<string>("");
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AssistantResponse | null>(null);

  useEffect(() => {
    apiFetch<{ companies: CatalogCompany[] }>("/api/student/skills-catalog")
      .then((d) => setCompanies(d.companies || []))
      .catch(() => null);
  }, []);

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<AssistantResponse>("/api/assistant/ask", {
        method: "POST",
        body: JSON.stringify({
          question: question.trim(),
          company_id: companyId ? Number(companyId) : null,
        }),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assistant request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="student-assistant" />

      <main className="max-w-[960px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary mb-2">
            <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />
            Grounded RAG · Verified Citations Only
          </div>
          <h1 className="text-[28px] font-bold tracking-tight">Interview Prep AI Assistant</h1>
          <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Answers strictly from faculty-approved experiences and your skill gaps, citing exact{" "}
            <code>[EXP-id]</code> sources. Refuses to invent unrecorded questions.
          </p>
        </div>

        <form
          onSubmit={handleAsk}
          className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-4"
        >
          <div className="flex flex-wrap gap-3">
            <select
              aria-label="Optional target company"
              value={companyId}
              onChange={(e) => setCompanyId(e.target.value)}
              className="rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant min-w-[200px]"
            >
              <option value="">Auto-detect company</option>
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>

            <input
              required
              minLength={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. What was asked in round 2 at Atlassian?"
              className="flex-1 min-w-[240px] rounded px-3 py-2 text-[14px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
            />

            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 px-5 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[14px] font-semibold disabled:opacity-60"
            >
              <Send className="w-4 h-4" aria-hidden="true" />
              {loading ? "Thinking..." : "Ask"}
            </button>
          </div>

          <div className="flex flex-wrap gap-2 text-[12px]">
            {[
              "What was asked in round 2 at Atlassian?",
              "Summarize CrowdStrike interview topics",
              "What was asked at QuantumUnicornCorp?",
            ].map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => setQuestion(prompt)}
                className="px-2.5 py-1 rounded-full border border-light-outline-variant dark:border-dark-outline-variant hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container-high"
              >
                {prompt}
              </button>
            ))}
          </div>
        </form>

        {error && (
          <div
            role="alert"
            className="rounded-lg bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container p-4 text-[14px] flex items-center gap-2"
          >
            <AlertCircle className="w-5 h-5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {result && (
          <section className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold text-[16px]">
                <Bot className="w-5 h-5 text-light-primary dark:text-dark-primary" aria-hidden="true" />
                Assistant Response
              </div>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-light-surface-container-low dark:bg-dark-surface-container-high">
                {result.used_fallback
                  ? result.llm_error
                    ? `Extractive Cited Fallback (${result.llm_error})`
                    : "Extractive Cited Fallback (No LLM Key)"
                  : `LLM Grounded · ${result.llm_model_used || "Gemini"}`}
              </span>
            </div>

            {result.embedding_warning && (
              <div className="rounded-md bg-light-amber-container/70 dark:bg-dark-amber-container/50 text-light-on-amber-container dark:text-dark-on-amber-container p-2.5 text-[12px] flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
                <span>{result.embedding_warning}</span>
              </div>
            )}

            <div className="whitespace-pre-wrap text-[14px] leading-relaxed">
              {result.answer}
            </div>

            {result.citations.length > 0 && (
              <div className="pt-4 border-t border-light-outline-variant dark:border-dark-outline-variant">
                <div className="text-[12px] font-semibold mb-2">
                  Cited Approved Experiences ({result.citations.length})
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {result.citations.map((c) => (
                    <div
                      key={c.id}
                      className="p-3 rounded bg-light-surface-container-low dark:bg-dark-surface-container-high text-[12px]"
                    >
                      <div className="font-semibold">
                        [EXP-{c.id}] {c.company_name} — {c.role_title}
                      </div>
                      <div className="text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        Difficulty: {c.difficulty} · Topics: {c.topics.join(", ")}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
