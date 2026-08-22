import Link from "next/link";
import type { Metadata } from "next";
import { prisma } from "@/lib/prisma";
import { getSessionId } from "@/lib/session";

export const metadata: Metadata = {
  title: "결제 실패 | 사주톡",
  robots: { index: false },
};

const ERROR_MESSAGES: Record<string, string> = {
  PAY_PROCESS_CANCELED: "결제가 취소되었습니다.",
  PAY_PROCESS_ABORTED: "결제 진행 중 문제가 발생했습니다.",
  REJECT_CARD_COMPANY: "카드사에서 결제를 거절했습니다.",
};

export default async function PaymentFailPage({
  searchParams,
}: PageProps<"/payment/fail">) {
  const params = await searchParams;
  const code = typeof params.code === "string" ? params.code : undefined;
  const message = typeof params.message === "string" ? params.message : undefined;
  const orderId = typeof params.orderId === "string" ? params.orderId : undefined;

  if (orderId) {
    const sessionId = await getSessionId();
    // 실패 처리는 상태를 안전한 방향(FAILED)으로만 옮기므로 위조되어도 위험하지 않다.
    // READY 상태인 본인 세션 소유 주문만 대상으로 한다.
    await prisma.order
      .updateMany({
        where: { orderId, sessionId: sessionId ?? undefined, status: "READY" },
        data: { status: "FAILED" },
      })
      .catch(() => undefined);
  }

  const friendlyMessage = (code && ERROR_MESSAGES[code]) || message || "결제가 완료되지 않았습니다.";

  return (
    <div className="flex flex-1 flex-col items-center justify-center bg-gradient-to-b from-indigo-50 via-white to-white px-6 py-12 dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <div className="flex w-full max-w-md flex-col items-center gap-4 text-center">
        <span className="text-4xl">😥</span>
        <h1 className="text-xl font-bold text-zinc-900 dark:text-zinc-50">
          결제가 완료되지 않았어요
        </h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400">{friendlyMessage}</p>
        <Link
          href="/saju"
          className="mt-2 flex h-12 w-full items-center justify-center rounded-2xl bg-indigo-600 px-6 text-sm font-semibold text-white transition-colors hover:bg-indigo-700"
        >
          다시 시도하기
        </Link>
      </div>
    </div>
  );
}
