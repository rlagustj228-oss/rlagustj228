import { z } from "zod";

// 유료 상세 분석(요구사항 14)의 구조화 출력 스키마. AI는 이 스키마에 맞는 JSON만
// 생성하며, 사주 계산(간지/오행/십신) 자체는 절대 다시 계산하지 않는다 — 이미 계산된
// 값을 프롬프트로 받아 "해석"만 담당한다.
export const sajuPaidReportSchema = z.object({
  ohaengDetail: z.string().describe("오행 분포에 대한 상세 해석, 3~5문장"),
  personality: z.string().describe("성격 상세 분석, 4~6문장"),
  wealth: z.string().describe("재물운 상세 분석, 4~6문장"),
  career: z.string().describe("직업운 상세 분석, 4~6문장"),
  love: z.string().describe("연애운 상세 분석, 4~6문장"),
  marriage: z.string().describe("결혼운 상세 분석, 3~5문장"),
  relationships: z.string().describe("인간관계 상세 분석, 3~5문장"),
  yearlyFortune: z
    .array(
      z.object({
        year: z.number().int(),
        summary: z.string().describe("해당 연도 운세, 3~5문장"),
      }),
    )
    .describe("요청받은 연도 수만큼, 요청 순서 그대로"),
  monthlyFortune: z
    .array(
      z.object({
        month: z.number().int().min(1).max(12),
        summary: z.string().describe("해당 월 운세, 1~2문장"),
      }),
    )
    .describe("1월부터 12월까지 정확히 12개"),
  overall: z.string().describe("종합 분석, 5~8문장"),
});

export type SajuPaidReportContent = z.infer<typeof sajuPaidReportSchema>;
