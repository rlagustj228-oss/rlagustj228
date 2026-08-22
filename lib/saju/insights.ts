// 무료 결과에 쓰이는 규칙 기반(rule-based) 해석 문구.
// PHASE 5(AI 분석) 이전 단계이며, 의도적으로 AI를 호출하지 않는다 — 계산값에서
// 결정론적으로 파생되는 짧은 문구만 사용해 무료 사용자에 대한 AI 비용을 원천 차단한다
// (요구사항 16: "무료 사용자에게 긴 AI 분석을 생성하지 않는다").
import type { Ohaeng } from "./hanja";
import { getYearPillar } from "./engine";
import type { OhaengDistribution, SajuCalculationResult } from "@/types/saju";

const OHAENG_KEYWORDS: Record<Ohaeng, string[]> = {
  목: ["성장", "추진력", "유연함", "새로운 시작"],
  화: ["표현력", "열정", "활력", "사교성"],
  토: ["안정감", "신뢰", "꾸준함", "포용력"],
  금: ["결단력", "원칙", "완성도", "책임감"],
  수: ["통찰력", "적응력", "사고력", "지혜"],
};

const OHAENG_PERSONALITY: Record<Ohaeng, string> = {
  목: "새로운 것을 시작하는 힘과 성장 지향적인 에너지가 강합니다. 유연하면서도 곧게 뻗어나가려는 기질이 있어, 스스로 방향을 정하고 나아가는 것을 좋아합니다.",
  화: "표현력이 풍부하고 주변에 활력을 불어넣는 기운을 타고났습니다. 감정 표현이 솔직하고 열정적이어서, 사람들 사이에서 존재감이 뚜렷한 편입니다.",
  토: "묵묵히 중심을 지키는 안정감이 특징입니다. 신뢰를 바탕으로 관계를 쌓아가는 힘이 있고, 급하게 움직이기보다는 꾸준함으로 성과를 만들어내는 편입니다.",
  금: "원칙과 기준이 뚜렷하고, 맺고 끊음이 분명한 결단력을 가지고 있습니다. 완성도를 중요하게 여기며, 스스로 정한 기준에 도달하려는 의지가 강한 편입니다.",
  수: "상황을 유연하게 받아들이고 깊이 사고하는 힘이 있습니다. 겉으로 드러내지 않아도 속으로 많은 것을 헤아리며, 지혜롭게 흐름을 타는 재주가 있습니다.",
};

const OHAENG_DOMINANT_COMMENT: Record<Ohaeng, string> = {
  목: "오행 중 목(木)의 기운이 두드러져, 성장과 확장의 에너지가 강하게 흐릅니다.",
  화: "오행 중 화(火)의 기운이 두드러져, 활동적이고 표현이 풍부한 흐름이 이어집니다.",
  토: "오행 중 토(土)의 기운이 두드러져, 안정과 중심을 다지는 흐름이 강하게 나타납니다.",
  금: "오행 중 금(金)의 기운이 두드러져, 결단력과 정리의 에너지가 강하게 작용합니다.",
  수: "오행 중 수(水)의 기운이 두드러져, 사고와 지혜, 유연한 대응력이 강하게 흐릅니다.",
};

// 오행 상생(도움)/상극(조율 필요) 관계. 상극이어도 부정적 표현 대신 "조율/도전" 톤을 쓴다
// (요구사항 17: 공포심·불안감을 조성해 결제를 유도하지 않는다).
const SAENG: Record<Ohaeng, Ohaeng> = { 목: "화", 화: "토", 토: "금", 금: "수", 수: "목" };
const KEUK: Record<Ohaeng, Ohaeng> = { 목: "토", 토: "수", 수: "화", 화: "금", 금: "목" };

function relationComment(from: Ohaeng, to: Ohaeng): string {
  if (from === to) return "당신의 기운과 비슷한 흐름이 이어지는 해로, 익숙한 리듬을 유지하기 좋습니다.";
  if (SAENG[from] === to) return "당신의 기운을 북돋아주는 흐름이 이어지는 해입니다.";
  if (SAENG[to] === from) return "당신이 주변에 힘을 보태는 흐름이 강한 해입니다.";
  if (KEUK[from] === to || KEUK[to] === from) {
    return "평소와는 다른 자극이 있는 해로, 새로운 균형을 맞춰가기 좋은 시기입니다.";
  }
  return "무난하게 흘러가는 흐름의 해입니다.";
}

function dominantOhaeng(distribution: OhaengDistribution): Ohaeng {
  const entries = Object.entries(distribution) as [Ohaeng, number][];
  return entries.reduce((max, cur) => (cur[1] > max[1] ? cur : max))[0];
}

function isBalanced(distribution: OhaengDistribution): boolean {
  const values = Object.values(distribution);
  return Math.max(...values) - Math.min(...values) <= 1;
}

export interface FreeInsights {
  keywords: string[];
  personality: string;
  ohaengComment: string;
  yearFortune: {
    year: number;
    yearGanZhi: string;
    comment: string;
  };
}

export function generateFreeInsights(
  result: SajuCalculationResult,
  referenceDate: Date = new Date(),
): FreeInsights {
  const dayMasterOhaeng = result.dayMaster.ohaeng;
  const dominant = dominantOhaeng(result.ohaengDistribution);
  const balanced = isBalanced(result.ohaengDistribution);

  const keywordSet = new Set<string>(OHAENG_KEYWORDS[dayMasterOhaeng].slice(0, 3));
  if (dominant !== dayMasterOhaeng) {
    for (const k of OHAENG_KEYWORDS[dominant]) {
      if (keywordSet.size >= 5) break;
      keywordSet.add(k);
    }
  }
  while (keywordSet.size < 3) {
    keywordSet.add(OHAENG_KEYWORDS[dayMasterOhaeng][keywordSet.size]);
  }

  const ohaengComment = balanced
    ? "오행이 비교적 고르게 분포되어 있어, 균형 잡힌 기운을 가지고 있습니다."
    : OHAENG_DOMINANT_COMMENT[dominant];

  const year = referenceDate.getFullYear();
  const yearPillar = getYearPillar(year);

  return {
    keywords: Array.from(keywordSet).slice(0, 5),
    personality: OHAENG_PERSONALITY[dayMasterOhaeng],
    ohaengComment,
    yearFortune: {
      year,
      yearGanZhi: yearPillar.ganZhi,
      comment: relationComment(dayMasterOhaeng, yearPillar.zhiOhaeng),
    },
  };
}
