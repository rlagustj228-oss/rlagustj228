import Link from "next/link";
import type { Metadata } from "next";
import { confirmOrder } from "@/lib/payments/confirmOrder";
import { ensureSajuReport } from "@/lib/payments/ensureSajuReport";

export const metadata: Metadata = {
  title: "결제 처리 중 | 사주톡",
  robots: { index: false },
};

function ErrorScreen({ title, description }: { title: string; description: string }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center bg-gradient-to-b from-indigo-50 via-white to-white px-6 py-12 dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <div className="flex w-full max-w-md flex-col items-center gap-4 text-center">
        <span className="text-4xl">😥</span>
        <h1 className="text-xl font-bold text-zinc-900 dark:text-zinc-50">{title}</h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400">{description}</p>
        <Link
          href="/saju"
          className="mt-2 flex h-12 w-full items-center justify-center rounded-2xl bg-indigo-600 px-6 text-sm font-semibold text-white transition-colors hover:bg-indigo-700"
        >
          처음으로
        </Link>
      </div>
    </div>
  );
}

export default async function PaymentSuccessPage({
  searchParams,
}: PageProps<"/payment/success">) {
  const params = await searchParams;
  const orderId = typeof params.orderId === "string" ? params.orderId : undefined;
  const paymentKey = typeof params.paymentKey === "string" ? params.paymentKey : undefined;
  const amountRaw = typeof params.amount === "string" ? params.amount : undefined;
  const amount = amountRaw ? Number(amountRaw) : NaN;

  if (!orderId || !paymentKey || !Number.isFinite(amount)) {
    return (
      <ErrorScreen
        title="잘못된 접근이에요"
        description="결제 정보가 올바르지 않습니다. 처음부터 다시 시도해주세요."
      />
    );
  }

  const result = await confirmOrder(orderId, paymentKey, amount);

  if (result.outcome === "NOT_FOUND") {
    return <ErrorScreen title="주문을 찾을 수 없어요" description="다시 시도해주세요." />;
  }
  if (result.outcome === "AMOUNT_MISMATCH") {
    return (
      <ErrorScreen
        title="결제 금액을 확인할 수 없어요"
        description="결제 금액 정보가 일치하지 않습니다. 고객센터로 문의해주세요."
      />
    );
  }
  if (result.outcome === "CONFIRM_FAILED") {
    return <ErrorScreen title="결제 승인에 실패했어요" description={result.message} />;
  }
  if (result.outcome === "INVALID_STATE") {
    return (
      <ErrorScreen
        title="이미 처리된 주문이에요"
        description="이 주문은 결제 대기 상태가 아닙니다."
      />
    );
  }

  // PAID 또는 ALREADY_PAID - 결제는 확인됐다. 리포트 생성은 최선의 노력으로 시도하되,
  // 실패해도 결제 완료 안내는 보여준다. /result 페이지에서 다시 시도(지연 생성)한다.
  await ensureSajuReport(result.order.orderId).catch(() => undefined);

  return (
    <div className="flex flex-1 flex-col items-center justify-center bg-gradient-to-b from-indigo-50 via-white to-white px-6 py-12 dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <div className="flex w-full max-w-md flex-col items-center gap-4 text-center">
        <span className="text-4xl">🎉</span>
        <h1 className="text-xl font-bold text-zinc-900 dark:text-zinc-50">
          결제가 완료되었습니다
        </h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400">
          이제 AI가 분석한 상세 사주 결과를 확인할 수 있어요.
        </p>
        <Link
          href={`/result/${result.order.orderId}`}
          className="mt-2 flex h-14 w-full items-center justify-center rounded-2xl bg-indigo-600 px-6 text-base font-semibold text-white shadow-lg shadow-indigo-600/20 transition-colors hover:bg-indigo-700"
        >
          내 사주 결과 보기
        </Link>
      </div>
    </div>
  );
}
