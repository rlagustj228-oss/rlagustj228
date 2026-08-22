// lunar-javascript는 한자(간체) 문자열로 결과를 반환한다. 한국 사용자에게는
// 한글 표기가 필요하므로, 여기서 한 번만 변환 테이블을 정의해 재사용한다.
// 천간/지지 한자는 간체/번체 구분이 없는 글자들이라 그대로 매핑 가능하다.

export const OHAENG_LIST = ["목", "화", "토", "금", "수"] as const;
export type Ohaeng = (typeof OHAENG_LIST)[number];

export const CHEONGAN_MAP: Record<string, { hangul: string; ohaeng: Ohaeng }> = {
  甲: { hangul: "갑", ohaeng: "목" },
  乙: { hangul: "을", ohaeng: "목" },
  丙: { hangul: "병", ohaeng: "화" },
  丁: { hangul: "정", ohaeng: "화" },
  戊: { hangul: "무", ohaeng: "토" },
  己: { hangul: "기", ohaeng: "토" },
  庚: { hangul: "경", ohaeng: "금" },
  辛: { hangul: "신", ohaeng: "금" },
  壬: { hangul: "임", ohaeng: "수" },
  癸: { hangul: "계", ohaeng: "수" },
};

export const JIJI_MAP: Record<string, { hangul: string; ohaeng: Ohaeng; animal: string }> = {
  子: { hangul: "자", ohaeng: "수", animal: "쥐" },
  丑: { hangul: "축", ohaeng: "토", animal: "소" },
  寅: { hangul: "인", ohaeng: "목", animal: "호랑이" },
  卯: { hangul: "묘", ohaeng: "목", animal: "토끼" },
  辰: { hangul: "진", ohaeng: "토", animal: "용" },
  巳: { hangul: "사", ohaeng: "화", animal: "뱀" },
  午: { hangul: "오", ohaeng: "화", animal: "말" },
  未: { hangul: "미", ohaeng: "토", animal: "양" },
  申: { hangul: "신", ohaeng: "금", animal: "원숭이" },
  酉: { hangul: "유", ohaeng: "금", animal: "닭" },
  戌: { hangul: "술", ohaeng: "토", animal: "개" },
  亥: { hangul: "해", ohaeng: "수", animal: "돼지" },
};

// 십신(十神) 명칭. lunar-javascript 기본 언어(zh_CN, 간체)가 반환하는 문자열 기준.
// 七杀(칠살)은 현대 한국 명리학에서 통상 "편관"으로 더 널리 통용되므로 편관으로 표기하고
// 괄호로 원래 용어(칠살)를 병기한다.
export const SIPSIN_MAP: Record<string, string> = {
  比肩: "비견",
  劫财: "겁재",
  食神: "식신",
  伤官: "상관",
  偏财: "편재",
  正财: "정재",
  七杀: "편관(칠살)",
  正官: "정관",
  偏印: "편인",
  正印: "정인",
};

export function ganToHangul(hanja: string): string {
  const entry = CHEONGAN_MAP[hanja];
  if (!entry) throw new Error(`알 수 없는 천간 한자: ${hanja}`);
  return entry.hangul;
}

export function zhiToHangul(hanja: string): string {
  const entry = JIJI_MAP[hanja];
  if (!entry) throw new Error(`알 수 없는 지지 한자: ${hanja}`);
  return entry.hangul;
}

export function ganOhaeng(hanja: string): Ohaeng {
  const entry = CHEONGAN_MAP[hanja];
  if (!entry) throw new Error(`알 수 없는 천간 한자: ${hanja}`);
  return entry.ohaeng;
}

export function zhiOhaeng(hanja: string): Ohaeng {
  const entry = JIJI_MAP[hanja];
  if (!entry) throw new Error(`알 수 없는 지지 한자: ${hanja}`);
  return entry.ohaeng;
}

export function sipsinToHangul(hanja: string): string {
  const entry = SIPSIN_MAP[hanja];
  if (!entry) throw new Error(`알 수 없는 십신 한자: ${hanja}`);
  return entry;
}
