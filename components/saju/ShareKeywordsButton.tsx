"use client";

import { useState } from "react";

/**
 * 핵심 키워드만 공유한다 - 이름/생년월일 등 개인정보는 절대 포함하지 않는다 (요구사항 29).
 */
export function ShareKeywordsButton({
  dayPillarGanZhi,
  keywords,
}: {
  dayPillarGanZhi: string;
  keywords: string[];
}) {
  const [copied, setCopied] = useState(false);

  const shareText = `나의 사주 핵심 키워드: ${keywords.join(", ")} (${dayPillarGanZhi} 일주) — 사주톡에서 무료로 확인해보세요.`;
  const shareUrl = typeof window !== "undefined" ? window.location.origin : "";

  async function handleShare() {
    const nav = navigator as Navigator & { share?: (data: ShareData) => Promise<void> };

    if (nav.share) {
      try {
        await nav.share({ text: shareText, url: shareUrl });
      } catch {
        // 사용자가 공유를 취소한 경우 등 - 클립보드 복사로 대체하지 않고 조용히 종료한다.
      }
      return;
    }

    try {
      await nav.clipboard.writeText(`${shareText} ${shareUrl}`);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // 클립보드 접근이 막힌 환경 - 아무 것도 하지 않는다.
    }
  }

  return (
    <button
      type="button"
      onClick={handleShare}
      className="flex h-11 w-full items-center justify-center rounded-xl border border-zinc-200 text-sm font-medium text-zinc-600 transition-colors hover:bg-zinc-50 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-800"
    >
      {copied ? "복사되었어요!" : "내 사주 핵심 키워드 공유하기"}
    </button>
  );
}
