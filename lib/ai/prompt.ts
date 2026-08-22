import { getMonthPillars } from "@/lib/saju";
import type { SajuCalculationResult } from "@/types/saju";

// 개인정보 최소화: 이름/생년월일/출생시간/출생국가·지역 등 원본 PII는 절대 프롬프트에
// 포함하지 않는다. AI에는 이미 계산된 간지/오행/십신 같은 "추상화된 사주 데이터"만
// 전달한다 (요구사항 15, 36의 "민감정보 최소 저장/전송" 원칙).

export interface SajuPromptOptions {
  /** 분석해줄 연도 목록. 순서대로 응답에 매칭된다. 예: [2026, 2027] */
  years: number[];
}

const SYSTEM_INSTRUCTIONS = `당신은 한국 사주명리(四柱命理)를 알기 쉽게 풀어 설명하는 해석가입니다.

중요한 규칙:
1. 사주 자체(간지, 오행, 십신)는 이미 정확하게 계산되어 입력으로 제공됩니다. 당신은 이 계산된 데이터를
   "해석"만 하며, 절대 스스로 간지나 오행을 다시 계산하거나 추측하지 않습니다.
2. 사주는 오락 및 자기이해를 돕기 위한 콘텐츠입니다. 의료, 법률, 투자 등 중요한 의사결정을
   사주 결과에 의존하도록 유도하는 표현을 쓰지 않습니다(예: 특정 질병 진단, 소송 결과 예측,
   특정 종목 투자 권유 등은 절대 언급하지 않습니다).
3. 공포심이나 불안감을 조성해 특정 행동을 강요하는 표현을 쓰지 않습니다. "큰 재앙", "반드시 실패"
   같은 단정적·위협적 표현 대신, 균형 잡히고 건설적인 톤을 유지합니다.
4. 따뜻하고 자연스러운 한국어 존댓말로, 구체적이고 개인화된 느낌을 주도록 작성합니다. 뻔한 일반론보다는
   입력된 오행 분포와 십신 구성을 실제로 반영한 해석을 씁니다.
5. 요청된 JSON 스키마의 모든 필드를 빠짐없이 채웁니다.`;

function formatPillar(label: string, pillar: SajuCalculationResult["pillars"]["year"] | null) {
  if (!pillar) return `${label}: 정보 없음`;
  return `${label}: ${pillar.ganZhi} (천간 ${pillar.gan}/${pillar.ganOhaeng}, 지지 ${pillar.zhi}/${pillar.zhiOhaeng}, 천간 십신 ${pillar.ganSipsin}, 지지 십신 ${pillar.zhiSipsin.join("·") || "없음"})`;
}

export function buildSajuPaidReportPrompt(
  calculation: SajuCalculationResult,
  options: SajuPromptOptions,
): { instructions: string; input: string } {
  const { pillars, dayMaster, ohaengDistribution, meta } = calculation;

  const pillarLines = [
    formatPillar("년주", pillars.year),
    formatPillar("월주", pillars.month),
    formatPillar("일주(일간이 본인)", pillars.day),
    pillars.time ? formatPillar("시주", pillars.time) : "시주: 출생시간을 몰라 계산하지 않음",
  ].join("\n");

  const ohaengLine = (Object.entries(ohaengDistribution) as [string, number][])
    .map(([k, v]) => `${k}(${v})`)
    .join(", ");

  const yearSections = options.years
    .map((year) => `- ${year}년`)
    .join("\n");

  const monthSections = getMonthPillars(options.years[0] ?? new Date().getFullYear())
    .map((m) => `${m.month}월: ${m.ganZhi}(${m.ganOhaeng}/${m.zhiOhaeng})`)
    .join(", ");

  const input = `[계산된 사주 데이터]
일간(본인의 기준 오행): ${dayMaster.gan}(${dayMaster.ohaeng})
${pillarLines}
오행 분포: ${ohaengLine}
출생시간 정보: ${meta.isTimeUnknown ? "모름(시주 해석 제외)" : "있음"}

[요청 사항]
아래 항목을 모두 채워 상세 사주 분석을 작성해주세요.
- ohaengDetail, personality, wealth, career, love, marriage, relationships, overall 각 1개씩
- yearlyFortune: 다음 연도들에 대해 순서대로 각 1개씩
${yearSections}
- monthlyFortune: ${options.years[0]}년 1~12월 각 1개씩 (참고용 월별 간지: ${monthSections})`;

  return { instructions: SYSTEM_INSTRUCTIONS, input };
}
