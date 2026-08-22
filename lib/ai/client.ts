import OpenAI from "openai";

let client: OpenAI | null = null;

/** OPENAI_API_KEY가 없으면 즉시 명확한 에러를 던진다(호출 시점까지 조용히 미루지 않는다). */
export function getOpenAiClient(): OpenAI {
  if (client) return client;
  const apiKey = process.env.OPENAI_API_KEY;
  if (!apiKey) {
    throw new Error("OPENAI_API_KEY 환경변수가 설정되지 않았습니다.");
  }
  client = new OpenAI({ apiKey });
  return client;
}

// 기본 모델. 2026-08 기준 OpenAI GPT-5.6 계열 중 비용 효율이 가장 높은 티어(Luna)를
// 기본값으로 사용한다 — 상품가가 1,900원이므로 리포트 1건당 AI 비용을 최소화해야 한다
// (요구사항 16). 정확한 단가는 배포 전 OpenAI 공식 가격 페이지에서 재확인할 것.
export const DEFAULT_SAJU_MODEL = process.env.OPENAI_MODEL || "gpt-5.6-luna";

// USD / 1M tokens. 대략치이며, 실제 정산 전 반드시 OpenAI 공식 가격 페이지와 대조해
// 갱신해야 한다. 관리자 대시보드의 "AI 비용 추정치"에도 이 값이 쓰인다.
export const MODEL_PRICING_USD_PER_1M: Record<string, { input: number; output: number }> = {
  "gpt-5.6-luna": { input: 1, output: 6 },
  "gpt-5.6-terra": { input: 2.5, output: 15 },
  "gpt-5.6-sol": { input: 5, output: 30 },
};

export function estimateCostUsd(model: string, inputTokens: number, outputTokens: number): number {
  const pricing = MODEL_PRICING_USD_PER_1M[model];
  if (!pricing) return 0;
  return (inputTokens / 1_000_000) * pricing.input + (outputTokens / 1_000_000) * pricing.output;
}
