import Link from "next/link";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { prisma } from "@/lib/prisma";
import { getSessionId } from "@/lib/session";
import { generateFreeInsights } from "@/lib/saju";
import type { SajuCalculationResult } from "@/types/saju";
import { OhaengChart } from "@/components/saju/OhaengChart";
import { ShareKeywordsButton } from "@/components/saju/ShareKeywordsButton";

export const metadata: Metadata = {
  title: "무료 사주 결과 | 사주톡",
  description: "내 사주의 핵심 키워드와 오행 분포를 무료로 확인해보세요.",
};

async function loadFreeResult(birthProfileId: string) {
  const sessionId = await getSessionId();

  const birthProfile = await prisma.birthProfile.findUnique({
    where: { id: birthProfileId },
    include: { sajuCalculation: true },
  });

  if (!birthProfile || !birthProfile.sajuCalculation) return null;
  // 개인 생년월일 등이 담긴 정보이므로, 발급받은 세션 소유자에게만 노출한다.
  if (birthProfile.sessionId !== sessionId) return null;

  const calculation = birthProfile.sajuCalculation.rawResult as unknown as SajuCalculationResult;
  const insights = generateFreeInsights(calculation);

  return { birthProfile, calculation, insights };
}

export default async function SajuFreeResultPage({
  params,
}: PageProps<"/saju/free/[birthProfileId]">) {
  const { birthProfileId } = await params;
  const data = await loadFreeResult(birthProfileId);
  if (!data) notFound();

  const { birthProfile, calculation, insights } = data;

  return (
    <div className="flex flex-1 flex-col items-center bg-gradient-to-b from-indigo-50 via-white to-white px-6 py-12 dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <div className="flex w-full max-w-md flex-col gap-6">
        <div className="flex flex-col gap-1 text-center">
          <span className="text-sm text-zinc-400">
            {birthProfile.name ? `${birthProfile.name}님의 사주` : "나의 사주"}
          </span>
          <h1 className="text-2xl font-bold text-zinc-900 dark:text-zinc-50">
            {calculation.pillars.day.ganZhi} 일주
          </h1>
        </div>

        <section className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
          <h2 className="mb-3 text-sm font-semibold text-zinc-500">나의 사주 핵심 키워드</h2>
          <div className="flex flex-wrap gap-2">
            {insights.keywords.map((keyword) => (
              <span
                key={keyword}
                className="rounded-full bg-indigo-100 px-3 py-1 text-sm font-medium text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-300"
              >
                {keyword}
              </span>
            ))}
          </div>
          <div className="mt-4">
            <ShareKeywordsButton
              dayPillarGanZhi={calculation.pillars.day.ganZhi}
              keywords={insights.keywords}
            />
          </div>
        </section>

        <section className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
          <h2 className="mb-4 text-sm font-semibold text-zinc-500">오행 분포</h2>
          <OhaengChart distribution={calculation.ohaengDistribution} />
        </section>

        <section className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
          <h2 className="mb-2 text-sm font-semibold text-zinc-500">기본 성향</h2>
          <p className="text-sm leading-6 text-zinc-700 dark:text-zinc-300">
            {insights.personality}
          </p>
          <p className="mt-2 text-sm leading-6 text-zinc-500 dark:text-zinc-400">
            {insights.ohaengComment}
          </p>
        </section>

        <section className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
          <h2 className="mb-2 text-sm font-semibold text-zinc-500">
            {insights.yearFortune.year}년 무료 운세
          </h2>
          <p className="text-sm leading-6 text-zinc-700 dark:text-zinc-300">
            올해는 <strong>{insights.yearFortune.yearGanZhi}년</strong>이에요.{" "}
            {insights.yearFortune.comment}
          </p>
        </section>

        <section className="relative overflow-hidden rounded-2xl border border-indigo-200 bg-indigo-50 p-6 dark:border-indigo-500/30 dark:bg-indigo-500/10">
          <h2 className="mb-2 text-base font-bold text-indigo-900 dark:text-indigo-200">
            나의 사주에는 어떤 재물운과 연애운이 있을까요?
          </h2>
          <p className="mb-4 text-sm leading-6 text-indigo-800/80 dark:text-indigo-200/70">
            성격·재물운·직업운·연애운·결혼운·인간관계, 그리고{" "}
            {insights.yearFortune.year}년과 내년의 월별 운세까지 —
            AI 사주 상세 분석에서 전체 결과를 확인해보세요.
          </p>
          <Link
            href={`/checkout/${birthProfile.id}`}
            className="flex h-14 w-full items-center justify-center rounded-2xl bg-indigo-600 text-base font-semibold text-white shadow-lg shadow-indigo-600/20 transition-colors hover:bg-indigo-700"
          >
            1,900원으로 전체 결과 보기
          </Link>
        </section>

        <p className="text-center text-xs text-zinc-400">
          사주 결과는 오락 및 자기이해를 위한 콘텐츠이며, 의료·법률·투자 등 중요한
          의사결정의 근거로 사용하지 마세요.
        </p>
      </div>
    </div>
  );
}
