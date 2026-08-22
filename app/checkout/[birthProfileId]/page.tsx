import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { prisma } from "@/lib/prisma";
import { getSessionId } from "@/lib/session";
import { TossCheckout } from "@/components/checkout/TossCheckout";

export const metadata: Metadata = {
  title: "결제 | 사주톡",
  description: "1,900원으로 AI 사주 상세 분석 전체 결과를 확인하세요.",
};

export default async function CheckoutPage({
  params,
}: PageProps<"/checkout/[birthProfileId]">) {
  const { birthProfileId } = await params;
  const sessionId = await getSessionId();

  const birthProfile = await prisma.birthProfile.findUnique({
    where: { id: birthProfileId },
  });
  if (!birthProfile || birthProfile.sessionId !== sessionId) notFound();

  return (
    <div className="flex flex-1 flex-col items-center bg-gradient-to-b from-indigo-50 via-white to-white px-6 py-12 dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <div className="flex w-full max-w-md flex-col gap-6">
        <div className="flex flex-col gap-1 text-center">
          <h1 className="text-2xl font-bold text-zinc-900 dark:text-zinc-50">
            AI 사주 상세 분석 결제
          </h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            결제가 확인되면 바로 상세 결과를 볼 수 있어요.
          </p>
        </div>
        <TossCheckout birthProfileId={birthProfile.id} />
      </div>
    </div>
  );
}
