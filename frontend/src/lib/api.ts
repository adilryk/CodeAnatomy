// API client. All calls go to the same-origin proxy (/api/proxy/*), which attaches the
// session identity server-side — no backend URL or token ever reaches the browser.
import { z } from "zod";
import { useApiKey } from "./store";
import {
  ConversationSchema,
  DemoSchema,
  FileSchema,
  ProblemSchema,
  SnapshotCreatedSchema,
  SnapshotSchema,
  SummarySchema,
  SymbolListSchema,
  TraceSchema,
  TreeSchema,
  UsageSchema,
  VivaQuestionSchema,
  VivaSessionSchema,
  type Problem,
} from "./schemas";

export const API_BASE = "/api/proxy";

const FRIENDLY: Record<string, string> = {
  repo_too_large: "This repository is too big for CodeAnatomy (limit: 100 MB, 5,000 files).",
  rate_limited: "You're going a bit fast. Please wait a moment and try again.",
  budget_exceeded: "Today's free budget is used up. Add your own API key in Settings to keep going.",
  unsupported_language: "No supported code found. CodeAnatomy reads Python, JavaScript, TypeScript, Java, Go, C and C++.",
  index_in_progress: "This repository is still being indexed — hang on a few seconds.",
  not_found: "We couldn't find that.",
  service_disabled: "The shared demo budget is switched off. Add your own API key in Settings.",
  internal_error: "Something went wrong on our side. Please try again.",
};

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly problem: Problem,
  ) {
    super(problem.detail || FRIENDLY[problem.code] || "Request failed");
  }
  get code(): string {
    return this.problem.code;
  }
}

export function byokHeaders(): Record<string, string> {
  const { apiKey, model } = useApiKey.getState();
  const h: Record<string, string> = {};
  if (apiKey) h["X-LLM-Api-Key"] = apiKey;
  if (apiKey && model) h["X-LLM-Model"] = model;
  return h;
}

export async function toApiError(res: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON error */
  }
  const parsed = ProblemSchema.safeParse(body);
  const problem: Problem = parsed.success
    ? parsed.data
    : { code: res.status === 404 ? "not_found" : "internal_error", detail: "", status: res.status };
  if (!problem.detail) problem.detail = FRIENDLY[problem.code] ?? "Request failed";
  const retry = res.headers.get("retry-after");
  if (retry && !problem.retry_after) problem.retry_after = Number(retry);
  return new ApiError(res.status, problem);
}

async function request<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...byokHeaders(), ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return schema.parse(undefined);
  return schema.parse(await res.json());
}

const enc = encodeURIComponent;

export const api = {
  demo: () => request("/demo", DemoSchema),
  createRepo: (url: string, ref?: string) =>
    request("/repos", SnapshotCreatedSchema, { method: "POST", body: JSON.stringify({ url, ref: ref || null }) }),
  snapshot: (id: string) => request(`/snapshots/${id}`, SnapshotSchema),
  tree: (id: string) => request(`/snapshots/${id}/tree`, TreeSchema),
  file: (id: string, path: string) => request(`/snapshots/${id}/files?path=${enc(path)}`, FileSchema),
  symbols: (id: string, q: string, path?: string) =>
    request(`/snapshots/${id}/symbols?q=${enc(q)}${path ? `&path=${enc(path)}&limit=500` : "&limit=50"}`, SymbolListSchema),
  summary: (id: string) => request(`/snapshots/${id}/summary`, SummarySchema),
  trace: (id: string, entry: string, depth = 6) =>
    request(`/snapshots/${id}/trace`, TraceSchema, { method: "POST", body: JSON.stringify({ entry_symbol: entry, depth }) }),
  conversation: (id: string) => request(`/conversations/${id}`, ConversationSchema),
  feedback: (messageId: string, value: 1 | -1) =>
    request(`/messages/${messageId}/feedback`, z.undefined(), { method: "POST", body: JSON.stringify({ value }) }),
  usage: () => request("/usage", UsageSchema),
  createViva: (id: string, difficulty: string, numQuestions: number, focus?: string) =>
    request(`/snapshots/${id}/viva`, VivaSessionSchema, {
      method: "POST",
      body: JSON.stringify({ difficulty, num_questions: numQuestions, focus: focus || null }),
    }),
  viva: (sessionId: string) => request(`/viva/${sessionId}`, VivaSessionSchema),
  answer: (sessionId: string, questionId: string, answer: string, skip = false) =>
    request(`/viva/${sessionId}/answer`, VivaQuestionSchema, {
      method: "POST",
      body: JSON.stringify({ question_id: questionId, answer, skip }),
    }),
  deleteMyData: () => request("/me/data", z.undefined(), { method: "DELETE" }),
};

export const exportUrls = {
  studyGuide: (id: string) => `${API_BASE}/snapshots/${id}/export.md`,
  vivaReport: (sid: string) => `${API_BASE}/viva/${sid}/export.md`,
  anki: (sid: string) => `${API_BASE}/viva/${sid}/export.csv`,
};
