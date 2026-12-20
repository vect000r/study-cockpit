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

export const IMPORT_EXTENSIONS = ["pdf", "docx", "pptx", "html", "htm", "md"];

export const syncReportSchema = z.object({
  added: z.number(),
  updated: z.number(),
  unchanged: z.number(),
  orphans: z.array(z.string()),
  errors: z.array(z.string()),
  synced_at: z.string().nullable(),
});

export const exportResultSchema = z.object({ path: z.string(), notes: z.number() });
