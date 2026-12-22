import { z } from "zod";

export const courseSchema = z.object({
  name: z.string(),
  title: z.string(),
  code: z.string().nullable().optional(),
  calendar_tag: z.string().nullable().optional(),
  repos: z.array(z.string()),
});

export const coursesSchema = z.array(courseSchema);

export const configSchema = z.object({
  vault_path: z.string().nullable(),
  courses_dir: z.string(),
  embedding_model: z.string(),
  search_everything: z.boolean(),
  llm_mode: z.enum(["plan", "api_key"]),
});

export const modeStateSchema = z.object({
  mode: z.enum(["plan", "api_key"]),
  key_set: z.boolean(),
});

export const googleStatusSchema = z.object({
  client_set: z.boolean(),
  connected: z.boolean(),
  connecting: z.boolean(),
  error: z.string().nullable(),
  scopes: z.array(z.string()),
  can_write: z.boolean(),
  can_read: z.boolean(),
});
export type GoogleStatus = z.infer<typeof googleStatusSchema>;

export const calendarDeadlineSchema = z.object({
  id: z.string(),
  title: z.string(),
  course: z.string().nullable(),
  start: z.string(),
  all_day: z.boolean(),
  link: z.string().nullable(),
  repo_link: z.string().nullable(),
  source: z.string().optional(),
  calendar: z.string().nullable().optional(),
  read_only: z.boolean().optional(),
});
export const calendarItemSchema = z.object({
  id: z.string(),
  summary: z.string(),
  color: z.string().nullable(),
  primary: z.boolean(),
  selected: z.boolean(),
});
export const calendarItemsSchema = z.array(calendarItemSchema);
export type CalendarItem = z.infer<typeof calendarItemSchema>;
export type CalendarDeadline = z.infer<typeof calendarDeadlineSchema>;
export const deadlinesSchema = z.array(calendarDeadlineSchema);

export const testResultSchema = z.object({
  ok: z.boolean(),
  code: z.string().nullable(),
});

export const setupItemSchema = z.object({
  id: z.string(),
  ok: z.boolean(),
  detail: z.string(),
  hint: z.string().nullable().optional(),
  info: z.string().nullable().optional(),
});

export const setupStatusSchema = z.array(setupItemSchema);

export type Course = z.infer<typeof courseSchema>;
export type Config = z.infer<typeof configSchema>;

export const jobSchema = z.object({
  id: z.string(),
  course: z.string(),
  file_name: z.string(),
  state: z.enum(["queued", "running", "done", "failed"]),
  error_code: z.string().nullable(),
  doc_id: z.string().nullable(),
});

export const submittedSchema = z.object({ job_ids: z.array(z.string()) });

export const sourceSchema = z.object({
  doc_id: z.string(),
  course: z.string(),
  slug: z.string(),
  title: z.string(),
  source_file: z.string(),
  pages: z.number().nullable(),
});

export const sourcesSchema = z.array(sourceSchema);

export type Job = z.infer<typeof jobSchema>;
export type Source = z.infer<typeof sourceSchema>;

export const IMPORT_EXTENSIONS = [
  "pdf",
  "docx",
  "pptx",
  "html",
  "htm",
  "md",
  "png",
  "jpg",
  "jpeg",
  "webp",
  "bmp",
  "tif",
  "tiff",
];

export const syncReportSchema = z.object({
  added: z.number(),
  updated: z.number(),
  unchanged: z.number(),
  moved: z.number().default(0),
  orphans: z.array(z.string()),
  errors: z.array(z.string()),
  synced_at: z.string().nullable(),
});

export const exportResultSchema = z.object({
  path: z.string(),
  notes: z.number(),
});

export type ModeState = z.infer<typeof modeStateSchema>;

export const citationSchema = z.object({
  chunk_id: z.string(),
  title: z.string().default(""),
  quote: z.string(),
  locations: z.array(
    z.object({
      page: z.number().nullable(),
      bboxes: z.array(z.array(z.number())),
    }),
  ),
});

export const answerResultSchema = z.object({
  status: z.enum(["answered", "refused"]),
  segments: z.array(
    z.object({ text: z.string(), citations: z.array(citationSchema) }),
  ),
  dropped: z.array(z.object({ text: z.string(), reason: z.string() })),
});

export const chatEventSchema = z.discriminatedUnion("event", [
  z.object({
    event: z.literal("progress"),
    data: z.object({
      kind: z.string(),
      chat_id: z.string().optional(),
      name: z.string().optional(),
    }),
  }),
  z.object({
    event: z.literal("answer"),
    data: z.object({ chat_id: z.string(), result: answerResultSchema }),
  }),
  z.object({ event: z.literal("error"), data: z.object({ code: z.string() }) }),
]);

export type Citation = z.infer<typeof citationSchema>;
export type AnswerResult = z.infer<typeof answerResultSchema>;
export type ChatEvent = z.infer<typeof chatEventSchema>;

export const proposalSchema = z.object({
  front: z.string(),
  back: z.string(),
  chunk_id: z.string(),
  quote: z.string(),
  page: z.number().nullable(),
  slug: z.string(),
  title: z.string(),
  duplicate: z.boolean(),
});

export const rejectedSchema = z.object({
  front: z.string(),
  back: z.string(),
  chunk_id: z.string(),
  quote: z.string(),
  reason: z.string(),
});

export const generatedSchema = z.object({
  proposals: z.array(proposalSchema),
  rejected: z.array(rejectedSchema),
});

export const cardRecordSchema = z.object({
  id: z.string().nullable(),
  course: z.string(),
  deck: z.string(),
  front: z.string(),
  back: z.string(),
  source: z
    .object({
      slug: z.string(),
      title: z.string(),
      page: z.number(),
      quote: z.string(),
    })
    .nullable(),
});

export const ankiStatusSchema = z.object({ synced_at: z.string().nullable() });

export const acceptedSchema = z.object({
  added: z.array(cardRecordSchema),
  rejected: z.array(rejectedSchema),
});

export type Proposal = z.infer<typeof proposalSchema>;
export type Rejected = z.infer<typeof rejectedSchema>;
export type Generated = z.infer<typeof generatedSchema>;
export type CardRecord = z.infer<typeof cardRecordSchema>;

export const deadlineSchema = z.object({
  title: z.string(),
  days_left: z.number(),
});

export const repoEntrySchema = z.object({
  repo: z.string(),
  url: z.string(),
  default_branch: z.string().nullable().optional(),
  last_commit: z
    .object({
      sha: z.string(),
      message: z.string(),
      date: z.string().nullable().optional(),
    })
    .nullable()
    .optional(),
  open_issues: z.number(),
  open_prs: z.number(),
  ci: z.enum(["success", "failure", "none"]).catch("none"),
  deadline: deadlineSchema.nullable().optional(),
  error: z.string().nullable().optional(),
});

export const mineEntrySchema = z.object({
  repo: z.string(),
  description: z.string().nullable().optional(),
  is_private: z.boolean(),
  is_archived: z.boolean(),
  updated_at: z.string(),
  url: z.string(),
  suggested: z.boolean(),
});

export const repoEntriesSchema = z.array(repoEntrySchema);
export const mineEntriesSchema = z.array(mineEntrySchema);

export type RepoEntry = z.infer<typeof repoEntrySchema>;
export type MineEntry = z.infer<typeof mineEntrySchema>;

export const REPO_NAME =
  /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})\/(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}$/;

const partError = z.string().nullable();

export const overviewSchema = z.object({
  course: z.string(),
  title: z.string(),
  sources: z.object({
    count: z.number(),
    recent: z.array(sourceSchema),
    error: partError,
  }),
  chats: z.object({
    recent: z.array(
      z.object({ title: z.string(), date: z.string(), path: z.string() }),
    ),
    error: partError,
  }),
  cards: z.object({
    total: z.number(),
    decks: z.record(z.string(), z.number()),
    synced_at: z.string().nullable(),
    error: partError,
  }),
  deadlines: z.object({
    next: z.array(calendarDeadlineSchema),
    error: partError,
  }),
  repos: z.object({ entries: z.array(repoEntrySchema), error: partError }),
});

export type Overview = z.infer<typeof overviewSchema>;
