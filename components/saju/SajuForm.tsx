"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

const COUNTRIES = [
  { code: "KR", label: "대한민국" },
  { code: "US", label: "미국" },
  { code: "CN", label: "중국" },
  { code: "JP", label: "일본" },
  { code: "OTHER", label: "기타" },
];

const today = new Date().toISOString().slice(0, 10);

export function SajuForm() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [gender, setGender] = useState<"MALE" | "FEMALE">("FEMALE");
  const [calendarType, setCalendarType] = useState<"SOLAR" | "LUNAR">("SOLAR");
  const [isLeapMonth, setIsLeapMonth] = useState(false);
  const [birthDate, setBirthDate] = useState("");
  const [birthTime, setBirthTime] = useState("");
  const [isTimeUnknown, setIsTimeUnknown] = useState(false);
  const [birthCountry, setBirthCountry] = useState("KR");
  const [birthRegion, setBirthRegion] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (!birthDate) {
      setError("생년월일을 입력해주세요.");
      return;
    }
    if (!isTimeUnknown && !birthTime) {
      setError("출생시간을 입력하거나 '출생시간을 몰라요'를 선택해주세요.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await fetch("/api/saju/calculate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name || undefined,
          gender,
          calendarType,
          isLeapMonth: calendarType === "LUNAR" ? isLeapMonth : false,
          birthDate,
          birthTime: isTimeUnknown ? null : birthTime,
          isTimeUnknown,
          birthCountry,
          birthRegion: birthRegion || null,
        }),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => null);
        setError(data?.error ?? "사주 계산 중 문제가 발생했습니다. 다시 시도해주세요.");
        setSubmitting(false);
        return;
      }

      const data = (await res.json()) as { birthProfileId: string };
      router.push(`/saju/free/${data.birthProfileId}`);
    } catch {
      setError("네트워크 오류가 발생했습니다. 다시 시도해주세요.");
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex w-full flex-col gap-6">
      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">
          이름 <span className="text-zinc-400">(선택)</span>
        </label>
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={20}
          placeholder="입력하지 않아도 괜찮아요"
          className="h-12 rounded-xl border border-zinc-200 px-4 text-base focus:border-indigo-500 focus:outline-none dark:border-zinc-800 dark:bg-zinc-900"
        />
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">성별</label>
        <div className="grid grid-cols-2 gap-2">
          {(["FEMALE", "MALE"] as const).map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => setGender(g)}
              className={`h-12 rounded-xl border text-base font-medium transition-colors ${
                gender === g
                  ? "border-indigo-600 bg-indigo-600 text-white"
                  : "border-zinc-200 text-zinc-600 dark:border-zinc-800 dark:text-zinc-300"
              }`}
            >
              {g === "FEMALE" ? "여성" : "남성"}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">양력 / 음력</label>
        <div className="grid grid-cols-2 gap-2">
          {(["SOLAR", "LUNAR"] as const).map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setCalendarType(c)}
              className={`h-12 rounded-xl border text-base font-medium transition-colors ${
                calendarType === c
                  ? "border-indigo-600 bg-indigo-600 text-white"
                  : "border-zinc-200 text-zinc-600 dark:border-zinc-800 dark:text-zinc-300"
              }`}
            >
              {c === "SOLAR" ? "양력" : "음력"}
            </button>
          ))}
        </div>
        {calendarType === "LUNAR" && (
          <label className="mt-1 flex items-center gap-2 text-sm text-zinc-600 dark:text-zinc-300">
            <input
              type="checkbox"
              checked={isLeapMonth}
              onChange={(e) => setIsLeapMonth(e.target.checked)}
              className="h-4 w-4 rounded border-zinc-300"
            />
            윤달이에요
          </label>
        )}
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">생년월일</label>
        <input
          type="date"
          value={birthDate}
          onChange={(e) => setBirthDate(e.target.value)}
          required
          min="1900-01-01"
          max={today}
          className="h-12 rounded-xl border border-zinc-200 px-4 text-base focus:border-indigo-500 focus:outline-none dark:border-zinc-800 dark:bg-zinc-900"
        />
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">출생시간</label>
        <input
          type="time"
          value={birthTime}
          onChange={(e) => setBirthTime(e.target.value)}
          disabled={isTimeUnknown}
          className="h-12 rounded-xl border border-zinc-200 px-4 text-base focus:border-indigo-500 focus:outline-none disabled:bg-zinc-100 disabled:text-zinc-400 dark:border-zinc-800 dark:bg-zinc-900 dark:disabled:bg-zinc-800"
        />
        <label className="flex items-center gap-2 text-sm text-zinc-600 dark:text-zinc-300">
          <input
            type="checkbox"
            checked={isTimeUnknown}
            onChange={(e) => setIsTimeUnknown(e.target.checked)}
            className="h-4 w-4 rounded border-zinc-300"
          />
          출생시간을 몰라요
        </label>
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">출생국가</label>
        <select
          value={birthCountry}
          onChange={(e) => setBirthCountry(e.target.value)}
          className="h-12 rounded-xl border border-zinc-200 px-4 text-base focus:border-indigo-500 focus:outline-none dark:border-zinc-800 dark:bg-zinc-900"
        >
          {COUNTRIES.map((c) => (
            <option key={c.code} value={c.code}>
              {c.label}
            </option>
          ))}
        </select>
        {birthCountry !== "KR" && (
          <p className="text-xs text-zinc-400">
            해외 출생은 한국 시간(KST) 기준으로 변환한 시각을 입력해야 더 정확해요.
          </p>
        )}
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">
          출생지역 <span className="text-zinc-400">(선택)</span>
        </label>
        <input
          type="text"
          value={birthRegion}
          onChange={(e) => setBirthRegion(e.target.value)}
          maxLength={50}
          placeholder="예: 서울특별시"
          className="h-12 rounded-xl border border-zinc-200 px-4 text-base focus:border-indigo-500 focus:outline-none dark:border-zinc-800 dark:bg-zinc-900"
        />
      </div>

      {error && (
        <p className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-600 dark:bg-red-500/10 dark:text-red-400">
          {error}
        </p>
      )}

      <button
        type="submit"
        disabled={submitting}
        className="h-14 rounded-2xl bg-indigo-600 text-base font-semibold text-white shadow-lg shadow-indigo-600/20 transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {submitting ? "계산 중..." : "무료로 내 사주 보기"}
      </button>
    </form>
  );
}
