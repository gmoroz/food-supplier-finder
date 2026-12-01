import { z } from "zod";

export const itemFormSchema = z.object({
  title: z.string().trim().min(1, "Обязательное поле").max(200, "Не более 200 символов"),
});
