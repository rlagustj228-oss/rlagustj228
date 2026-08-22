import Link from "next/link";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { prisma } from "@/lib/prisma";
import { getSessionId } from "@/lib/session";
import { ensureSajuReport } from "@/lib/payments/ensureSajuReport";
import { OhaengChart } from "@/components/saju/OhaengChart";
import { ResultSection } from "@/components/saju/ResultSection";
import type { SajuCalculationResult } from "@/types/saju";
import type { SajuPaidReportContent } from "@/types/report";

export const metadata: Metadata = {
  title: "AI 사주 상세 분석 결과 | 사주톡",
  robots: { index: false },
};

function CenteredMessage({
  emoji,
  title,
  description,
  href,
  linkLabel,
}: {
  emoji: string;
  title: string;
  description: string;
  href?: string;
  linkLabel?: string;
}) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center bg-gradient-to-b from-indigo-50 via-white to-white px-6 py-12 dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <div className="flex w-full max-w-md flex-col items-center gap-4 text-center">
        <span className="text-4xl">{emoji}</span>
        <h1 className="text-xl font-bold text-zinc-900 dark:text-zinc-50">{title}</h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400">{description}</p>
        {href && linkLabel && (
          <Link
            href={href}
            className="mt-2 flex h-12 w-full items-center justify-center rounded-2xl bg-indigo-600 px-6 text-sm font-semibold text-white transition-colors hover:bg-indigo-700"
          >
            {linkLabel}
          </Link>
        )}
      </div>
    </div>
  );
}

export default async function SajuResultPage({ params }: PageProps<"/result/[orderId]">) {
  const { orderId } = await params;
  const sessionId = await getSessionId();

  const order = await prisma.order.findUnique({
    where: { orderId },
    include: {
      birthProfile: { include: { sajuCalculation: true } },
      sajuReport: true,
    },
  });

  // 존재하지 않거나 다른 세션 소유면 정보 노출 없이 404로 응답한다.
  if (!order || order.sessionId !== sessionId) notFound();

  if (order.status !== "PAID") {
    return (
      <CenteredMessage
        emoji="🔒"
        title="아직 결제가 완료되지 않았어요"
        description="결제를 완료하면 상세 분석 결과를 볼 수 있어요."
        href={`/checkout/${order.birthProfileId}`}
        linkLabel="결제하러 가기"
      />
    );
  }

  const calculation = order.birthProfile.sajuCalculation
    ?.rawResult as unknown as SajuCalculationResult | undefined;
  if (!calculation) {
    return (
      <CenteredMessage
        emoji="😥"
        title="사주 계산 정보를 찾을 수 없어요"
        description="고객센터로 문의해주세요."
      />
    );
  }

  let report = order.sajuReport;
  if (!report) {
    // 결제 승인 직후 리포트 생성이 실패했을 수 있다 - 결과 페이지 접근 시 한 번 더 시도한다.
    try {
      report = await ensureSajuReport(order.orderId);
    } catch {
      return (
        <CenteredMessage
          emoji="⏳"
          title="결과를 준비하고 있어요"
          description="분석 생성 중 문제가 발생했어요. 잠시 후 새로고침해주세요."
        />
      );
    }
  }

  const content = report.content as unknown as SajuPaidReportContent;
  const { pillars } = calculation;

  return (
    <div className="flex flex-1 flex-col items-center bg-gradient-to-b from-indigo-50 via-white to-white px-6 py-12 dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <div className="flex w-full max-w-md flex-col gap-6">
        <div className="flex flex-col gap-1 text-center">
          <span className="text-sm text-zinc-400">
            {order.birthProfile.name ? `${order.birthProfile.name}님의 사주` : "나의 사주"}
          </span>
          <h1 className="text-2xl font-bold text-zinc-900 dark:text-zinc-50">
            AI 사주 상세 분석
          </h1>
        </div>

        <ResultSection title="기본 사주">
          <div className="grid grid-cols-4 gap-2 text-center">
            {[
              { label: "년주", pillar: pillars.year },
              { label: "월주", pillar: pillars.month },
              { label: "일주", pillar: pillars.day },
              { label: "시주", pillar: pillars.time },
            ].map(({ label, pillar }) => (
              <div key={label} className="rounded-xl bg-zinc-50 p-3 dark:bg-zinc-800">
                <div className="text-xs text-zinc-400">{label}</div>
                <div className="mt-1 font-semibold text-zinc-800 dark:text-zinc-100">
                  {pillar?.ganZhi ?? "-"}
                </div>
              </div>
            ))}
          </div>
        </ResultSection>

        <ResultSection title="오행 분포">
          <OhaengChart distribution={calculation.ohaengDistribution} />
          <p className="mt-4">{content.ohaengDetail}</p>
        </ResultSection>

        <ResultSection title="성격">{content.personality}</ResultSection>
        <ResultSection title="재물운">{content.wealth}</ResultSection>
        <ResultSection title="직업운">{content.career}</ResultSection>
        <ResultSection title="연애운">{content.love}</ResultSection>
        <ResultSection title="결혼운">{content.marriage}</ResultSection>
        <ResultSection title="인간관계">{content.relationships}</ResultSection>

        <ResultSection title="연도별 운세">
          <div className="flex flex-col gap-4">
            {content.yearlyFortune.map((y) => (
              <div key={y.year}>
                <div className="mb-1 font-semibold text-zinc-800 dark:text-zinc-100">
                  {y.year}년
                </div>
                <p>{y.summary}</p>
              </div>
            ))}
          </div>
        </ResultSection>

        <ResultSection title="월별 운세">
          <div className="grid grid-cols-1 gap-3">
            {content.monthlyFortune
              .slice()
              .sort((a, b) => a.month - b.month)
              .map((m) => (
                <div key={m.month} className="flex gap-3">
                  <span className="w-10 shrink-0 font-semibold text-indigo-600 dark:text-indigo-400">
                    {m.month}월
                  </span>
                  <span>{m.summary}</span>
                </div>
              ))}
          </div>
        </ResultSection>

        <ResultSection title="종합 분석">{content.overall}</ResultSection>

        <p className="text-center text-xs text-zinc-400">
          이 결과는 오락 및 자기이해를 위한 콘텐츠이며, 의료·법률·투자 등 중요한
          의사결정의 근거로 사용하지 마세요.
        </p>
      </div>
    </div>
  );
}
