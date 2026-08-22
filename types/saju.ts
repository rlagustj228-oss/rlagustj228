import type { Ohaeng } from "@/lib/saju/hanja";

export type Gender = "MALE" | "FEMALE";
export type CalendarType = "SOLAR" | "LUNAR";

/** 사주 계산 엔진에 넣는 입력값. 회원가입 없이도 받을 수 있는 최소 정보. */
export interface SajuInput {
  gender: Gender;
  calendarType: CalendarType;
  isLeapMonth: boolean; // calendarType === "LUNAR"일 때만 의미 있음
  /** "YYYY-MM-DD" (양력/음력 여부는 calendarType로 구분) */
  birthDate: string;
  /** "HH:mm" (24시간제). isTimeUnknown이 true면 무시된다. */
  birthTime: string | null;
  isTimeUnknown: boolean;
  birthCountry: string; // ISO 3166-1 alpha-2, 기본 "KR"
  birthRegion: string | null;
}

export interface Pillar {
  /** 한글 표기, 예: "갑자" */
  ganZhi: string;
  gan: string; // 한글 (예: "갑")
  zhi: string; // 한글 (예: "자")
  ganHanja: string; // 원본 한자 (예: "甲")
  zhiHanja: string;
  ganOhaeng: Ohaeng;
  zhiOhaeng: Ohaeng;
  /** 일간 기준 이 기둥 천간의 십신. 일주 본인은 "일간"(일주 자신) */
  ganSipsin: string;
  /** 지장간 각각에 대한 십신 목록 */
  zhiSipsin: string[];
  animal: string; // 지지 띠, 예: "쥐"
}

export interface OhaengDistribution {
  목: number;
  화: number;
  토: number;
  금: number;
  수: number;
}

export interface SajuCalculationResult {
  /** 계산 기준 버전. docs/SAJU_RULES.md의 확정 버전과 매칭된다. */
  engineVersion: string;
  input: SajuInput;
  /** 계산에 실제 사용된 KST 기준 양력 일시 (자시 등 경계 검증용) */
  resolvedSolar: {
    year: number;
    month: number;
    day: number;
    hour: number;
    minute: number;
  };
  pillars: {
    year: Pillar;
    month: Pillar;
    day: Pillar;
    time: Pillar | null; // 출생시간 모름이면 null
  };
  dayMaster: {
    gan: string;
    ohaeng: Ohaeng;
  };
  ohaengDistribution: OhaengDistribution;
  meta: {
    isTimeUnknown: boolean;
    /** true면 시간 미상으로 인해 정오(12:00)를 가정해 연/월주를 계산했음을 의미 */
    assumedNoonForUnknownTime: boolean;
    /** 채택한 자시 경계 기준. docs/SAJU_RULES.md 참고. 1 = 23시 기준, 2 = 자정 기준 */
    daySect: 1 | 2;
  };
}
