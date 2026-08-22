import { NextResponse, type NextRequest } from "next/server";
import { prisma } from "@/lib/prisma";
import { confirmOrder } from "@/lib/payments/confirmOrder";
import { ensureSajuReport } from "@/lib/payments/ensureSajuReport";

// Toss 웹훅 수신 엔드포인트. 결제 승인은 이미 /payment/success 페이지에서
// 서버가 Toss 승인 API로 직접 검증하지만(요구사항 4), 결제 후 브라우저가 성공 URL로
// 돌아오지 못하는 경우(네트워크 오류, 브라우저 강제 종료 등)를 대비한 보완 경로다.
//
// 이 엔드포인트는 웹훅 payload의 내용을 그대로 신뢰하지 않는다. payload에서
// orderId/paymentKey만 꺼내 confirmOrder()를 다시 호출하며, confirmOrder는 매번
// Toss 승인 API를 우리 시크릿 키로 직접 호출해 실제 결제 상태를 재확인한다 — 따라서
// 위조된 웹훅 요청이 와도 실제 결제가 없다면 confirmOrder가 실패해 PAID로 바뀌지 않는다.
//
// 참고: Toss가 대시보드에서 웹훅 서명(시크릿) 검증 기능을 제공한다면, 배포 전
// 최신 공식 문서(webhook 가이드)를 확인해 서명 검증을 추가로 적용하는 것을 권장한다.
// 여기서는 위와 같이 "webhook은 트리거일 뿐, 검증은 항상 서버가 Toss에 재확인"하는
// 구조로 서명 검증 없이도 안전하도록 설계했다.
export async function POST(request: NextRequest) {
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ error: "invalid body" }, { status: 400 });
  }

  const data = extractPaymentRef(payload);
  if (!data) {
    // 우리가 처리할 수 있는 이벤트가 아니면 그냥 200으로 응답해 재전송을 막는다.
    return NextResponse.json({ received: true });
  }

  const eventId = `${data.paymentKey}:${data.eventType ?? "unknown"}`;
  const alreadyProcessed = await prisma.webhookEvent.findUnique({ where: { eventId } });
  if (alreadyProcessed) {
    return NextResponse.json({ received: true, duplicate: true });
  }

  try {
    const result = await confirmOrder(data.orderId, data.paymentKey, data.amount);
    if (result.outcome === "PAID" || result.outcome === "ALREADY_PAID") {
      await ensureSajuReport(result.order.orderId).catch(() => undefined);
    }
  } finally {
    await prisma.webhookEvent
      .create({
        data: {
          eventId,
          type: data.eventType ?? "unknown",
          payload: payload as object,
        },
      })
      .catch(() => undefined); // 중복 eventId면 무시(동시 웹훅 재전송 등)
  }

  return NextResponse.json({ received: true });
}

interface PaymentRef {
  orderId: string;
  paymentKey: string;
  amount: number;
  eventType?: string;
}

/** Toss 웹훅의 일반적인 형태({ eventType, data: { orderId, paymentKey, totalAmount } })에서
 * 필요한 필드만 방어적으로 추출한다. 알 수 없는 형태면 null을 반환한다. */
function extractPaymentRef(payload: unknown): PaymentRef | null {
  if (typeof payload !== "object" || payload === null) return null;
  const record = payload as Record<string, unknown>;
  const data = (record.data ?? record) as Record<string, unknown> | undefined;
  if (!data || typeof data !== "object") return null;

  const orderId = data.orderId;
  const paymentKey = data.paymentKey;
  const amount = data.totalAmount ?? data.amount;
  if (typeof orderId !== "string" || typeof paymentKey !== "string" || typeof amount !== "number") {
    return null;
  }

  return {
    orderId,
    paymentKey,
    amount,
    eventType: typeof record.eventType === "string" ? record.eventType : undefined,
  };
}
