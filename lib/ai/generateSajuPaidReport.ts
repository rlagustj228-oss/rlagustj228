import { zodTextFormat } from "openai/helpers/zod";
import { DEFAULT_SAJU_MODEL, estimateCostUsd, getOpenAiClient } from "./client";
import { buildSajuPaidReportPrompt } from "./prompt";
import { sajuPaidReportSchema, type SajuPaidReportContent } from "./schema";
import type { SajuCalculationResult } from "@/types/saju";

export class AiGenerationError extends Error {}

export interface GenerateSajuPaidReportResult {
  content: SajuPaidReportContent;
  model: string;
  promptTokens: number;
  completionTokens: number;
  costEstimateUsd: number;
}

/**
 * 계산된 사주 JSON을 해석해 유료 상세 리포트를 생성한다. 이 함수는 순수하게
 * "AI 호출 1회"만 책임진다 — DB에 SajuReport/AiGenerationLog를 저장하는 것은
 * 호출하는 쪽(결제 검증 플로우, PHASE 7)의 책임이다. 그래야 "같은 주문에서 AI를
 * 반복 호출하지 않는다"는 요구사항을 호출부의 캐시 확인 로직 한 곳에서 강제할 수 있다.
 */
export async function generateSajuPaidReport(
  calculation: SajuCalculationResult,
  years: number[],
): Promise<GenerateSajuPaidReportResult> {
  const client = getOpenAiClient();
  const { instructions, input } = buildSajuPaidReportPrompt(calculation, { years });

  const response = await client.responses.parse({
    model: DEFAULT_SAJU_MODEL,
    instructions,
    input,
    store: false, // 개인 사주 데이터를 OpenAI 측에 불필요하게 보관하지 않는다.
    text: { format: zodTextFormat(sajuPaidReportSchema, "saju_paid_report") },
  });

  if (!response.output_parsed) {
    throw new AiGenerationError("AI 응답을 구조화된 형식으로 파싱하지 못했습니다.");
  }

  const promptTokens = response.usage?.input_tokens ?? 0;
  const completionTokens = response.usage?.output_tokens ?? 0;

  return {
    content: response.output_parsed,
    model: DEFAULT_SAJU_MODEL,
    promptTokens,
    completionTokens,
    costEstimateUsd: estimateCostUsd(DEFAULT_SAJU_MODEL, promptTokens, completionTokens),
  };
}
