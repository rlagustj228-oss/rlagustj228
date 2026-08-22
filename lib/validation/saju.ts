import { z } from "zod";

export const sajuFormSchema = z
  .object({
    name: z
      .string()
      .trim()
      .max(20)
      .optional()
      .transform((v) => (v ? v : undefined)),
    gender: z.enum(["MALE", "FEMALE"]),
    calendarType: z.enum(["SOLAR", "LUNAR"]),
    isLeapMonth: z.boolean(),
    birthDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "생년월일 형식이 올바르지 않습니다."),
    birthTime: z
      .string()
      .regex(/^\d{2}:\d{2}$/, "출생시간 형식이 올바르지 않습니다.")
      .nullable(),
    isTimeUnknown: z.boolean(),
    birthCountry: z.string().trim().min(1).max(50).default("KR"),
    birthRegion: z
      .string()
      .trim()
      .max(50)
      .nullable()
      .optional()
      .transform((v) => (v ? v : null)),
  })
  .refine((data) => data.isTimeUnknown || data.birthTime !== null, {
    message: "출생시간을 입력하거나 '출생시간 모름'을 선택하세요.",
    path: ["birthTime"],
  });

export type SajuFormInput = z.infer<typeof sajuFormSchema>;
