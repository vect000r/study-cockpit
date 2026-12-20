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

export const submittedSchema = z.object({ job_ids: z.array(z.string()) });

export const IMPORT_EXTENSIONS = ["pdf", "docx", "pptx", "html", "htm", "md"];
