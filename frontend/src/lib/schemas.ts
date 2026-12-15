// Runtime validation of every API response (contract: docs/API_SPEC.md).
import { z } from "zod";

export const ProblemSchema = z.object({
  code: z.string(),
  detail: z.string(),
  status: z.number(),
  retry_after: z.number().optional(),
  resets_at: z.string().optional(),
  install_required: z.boolean().optional(),
  max_mb: z.number().optional(),
});
export type Problem = z.infer<typeof ProblemSchema>;

export const SnapshotCreatedSchema = z.object({
  snapshot_id: z.string().uuid(),
  repo_id: z.string().uuid(),
  status: z.string(),
});

export const SnapshotSchema = z.object({
  id: z.string().uuid(),
  repo_id: z.string().uuid(),
  repo: z.string(),
  ref: z.string().nullable(),
  commit_sha: z.string(),
  status: z.enum(["queued", "parsing", "indexing", "ready", "failed"]),
  stage: z.string(),
  progress: z.number(),
  error: z.string().nullable(),
  error_code: z.string().nullable().optional(),
  stats: z.record(z.string(), z.unknown()),
  created_at: z.string(),
});
export type Snapshot = z.infer<typeof SnapshotSchema>;

export const TreeEntrySchema = z.object({ path: z.string(), language: z.string().nullable(), loc: z.number() });
export const TreeSchema = z.array(TreeEntrySchema);
export type TreeEntry = z.infer<typeof TreeEntrySchema>;

export const FileSchema = z.object({
  path: z.string(),
  language: z.string().nullable(),
  loc: z.number(),
  content: z.string(),
});
export type FileContent = z.infer<typeof FileSchema>;

export const SymbolSchema = z.object({
  id: z.number(),
  name: z.string(),
  qualified_name: z.string(),
  kind: z.string(),
  path: z.string(),
  start_line: z.number(),
  end_line: z.number(),
  signature: z.string(),
  docstring: z.string().nullable(),
  callers: z.number(),
  callees: z.number(),
});
export const SymbolListSchema = z.array(SymbolSchema);
export type SymbolInfo = z.infer<typeof SymbolSchema>;

export const SummarySchema = z.object({ summary_md: z.string(), suggested_questions: z.array(z.string()) });

export const CitationSchema = z.object({ path: z.string(), start: z.number(), end: z.number() });
export type Citation = z.infer<typeof CitationSchema>;

export const TraceStepSchema = z.object({
  step: z.number(),
  depth: z.number(),
  symbol_id: z.number(),
  symbol: z.string(),
  qualified_name: z.string(),
  file: z.string(),
  start: z.number(),
  end: z.number(),
  calls: z.array(z.string()),
  unresolved: z.array(z.string()),
});
export type TraceStep = z.infer<typeof TraceStepSchema>;
export const TraceSchema = z.object({ entry_symbol: z.string(), steps: z.array(TraceStepSchema) });

export const DoneSchema = z.object({
  message_id: z.string(),
  conversation_id: z.string(),
  content: z.string(),
  citations: z.array(CitationSchema),
  low_confidence: z.boolean(),
  bad_citations: z.array(CitationSchema),
  intent: z.string().nullable().optional(),
  cached: z.boolean().optional(),
  usage: z.object({ used: z.number(), budget: z.number() }),
});
export type DonePayload = z.infer<typeof DoneSchema>;

export const UsageSchema = z.object({
  used: z.number(),
  budget: z.number(),
  remaining: z.number(),
  resets_at: z.string(),
  offline_mode: z.boolean(),
  kill_switch: z.boolean(),
});
export type Usage = z.infer<typeof UsageSchema>;

export const DemoSchema = z.object({ url: z.string(), ref: z.string().nullable() });

export const VivaQuestionSchema = z.object({
  id: z.string().uuid(),
  position: z.number(),
  text: z.string(),
  category: z.string(),
  topic: z.string(),
  difficulty: z.string(),
  status: z.enum(["pending", "answered", "skipped"]),
  user_answer: z.string().nullable().optional(),
  score: z.number().nullable().optional(),
  covered: z.array(z.string()).nullable().optional(),
  missed: z.array(z.string()).nullable().optional(),
  incorrect: z.array(z.string()).nullable().optional(),
  feedback_md: z.string().nullable().optional(),
  model_answer: z.string().nullable().optional(),
  code_refs: z.array(z.string()).nullable().optional(),
});
export type VivaQuestion = z.infer<typeof VivaQuestionSchema>;

const WeakSpotSchema = z.object({ name: z.string(), score: z.number(), count: z.number() });
export const VivaSessionSchema = z.object({
  id: z.string().uuid(),
  snapshot_id: z.string().uuid(),
  difficulty: z.string(),
  status: z.string(),
  focus: z.string().nullable(),
  overall_score: z.number(),
  questions: z.array(VivaQuestionSchema),
  weak_categories: z.array(WeakSpotSchema),
  weak_topics: z.array(WeakSpotSchema),
});
export type VivaSession = z.infer<typeof VivaSessionSchema>;

export const MessageSchema = z.object({
  id: z.string(),
  role: z.string(),
  content: z.string(),
  citations: z.array(CitationSchema),
  meta: z.record(z.string(), z.unknown()),
  feedback: z.number().nullable(),
  created_at: z.string(),
});
export const ConversationSchema = z.object({
  id: z.string(),
  snapshot_id: z.string(),
  messages: z.array(MessageSchema),
});
