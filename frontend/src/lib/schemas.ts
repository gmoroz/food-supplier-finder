import { z } from "zod";

export const searchSchema = z.object({
  category: z
    .string()
    .trim()
    .min(2, "Категория: от 2 до 120 символов")
    .max(120, "Категория: от 2 до 120 символов"),
  region: z
    .string()
    .trim()
    .min(2, "Регион: от 2 до 80 символов")
    .max(80, "Регион: от 2 до 80 символов"),
});
