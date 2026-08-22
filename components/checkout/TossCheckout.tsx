"use client";

import { useEffect, useRef, useState } from "react";

type OrderInfo = { orderId: string; amount: number; orderName: string };

const clientKey = process.env.NEXT_PUBLIC_TOSS_CLIENT_KEY;

export function TossCheckout({ birthProfileId }: { birthProfileId: string }) {
  const [order, setOrder] = useState<OrderInfo | null>(null);
  const [error, setError] = useState<string | null>(
    clientKey ? null : "결제 설정(NEXT_PUBLIC_TOSS_CLIENT_KEY)이 되어 있지 않습니다.",
  );
  const [widgetsReady, setWidgetsReady] = useState(false);
  const [paying, setPaying] = useState(false);
  const widgetsRef = useRef<Awaited<ReturnType<typeof createWidgets>> | null>(null);

  // 1) 서버에서 주문 생성 (금액은 서버가 Product 테이블 조회로 확정)
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch("/api/orders", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ birthProfileId, productCode: "SAJU_DETAIL" }),
        });
        if (!res.ok) {
          const data = await res.json().catch(() => null);
          throw new Error(data?.error ?? "주문 생성에 실패했습니다.");
        }
        const data = (await res.json()) as OrderInfo;
        if (!cancelled) setOrder(data);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "주문 생성에 실패했습니다.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [birthProfileId]);

  // 2) 주문이 만들어지면 Toss 결제위젯 렌더링
  useEffect(() => {
    if (!order || !clientKey) return;

    let cancelled = false;
    (async () => {
      try {
        const widgets = await createWidgets(clientKey, order.amount);
        if (cancelled) return;
        widgetsRef.current = widgets;
        await widgets.renderPaymentMethods({ selector: "#toss-payment-method" });
        await widgets.renderAgreement({ selector: "#toss-agreement" });
        if (!cancelled) setWidgetsReady(true);
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "결제 UI를 불러오지 못했습니다.");
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [order]);

  async function handlePay() {
    if (!order || !widgetsRef.current) return;
    setPaying(true);
    setError(null);
    try {
      const appUrl = window.location.origin;
      await widgetsRef.current.requestPayment({
        orderId: order.orderId,
        orderName: order.orderName,
        successUrl: `${appUrl}/payment/success`,
        failUrl: `${appUrl}/payment/fail`,
      });
      // requestPayment는 성공 시 successUrl로 리다이렉트되므로 이 아래 코드는 보통 실행되지 않는다.
    } catch (e) {
      setPaying(false);
      setError(e instanceof Error ? e.message : "결제 요청 중 문제가 발생했습니다.");
    }
  }

  return (
    <div className="flex w-full flex-col gap-6">
      <div className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center justify-between">
          <span className="text-base font-medium text-zinc-700 dark:text-zinc-200">
            AI 사주 상세 분석
          </span>
          <span className="text-xl font-bold text-zinc-900 dark:text-zinc-50">1,900원</span>
        </div>
      </div>

      <div id="toss-payment-method" />
      <div id="toss-agreement" />

      {error && (
        <p className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-600 dark:bg-red-500/10 dark:text-red-400">
          {error}
        </p>
      )}

      <button
        type="button"
        onClick={handlePay}
        disabled={!widgetsReady || paying}
        className="h-14 rounded-2xl bg-indigo-600 text-base font-semibold text-white shadow-lg shadow-indigo-600/20 transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {paying ? "결제 진행 중..." : "1,900원 결제하고 전체 결과 보기"}
      </button>
    </div>
  );
}

async function createWidgets(key: string, amount: number) {
  const { loadTossPayments, ANONYMOUS } = await import("@tosspayments/tosspayments-sdk");
  const tossPayments = await loadTossPayments(key);
  const widgets = tossPayments.widgets({ customerKey: ANONYMOUS });
  await widgets.setAmount({ currency: "KRW", value: amount });
  return widgets;
}
