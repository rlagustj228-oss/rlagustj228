import { prisma } from "@/lib/prisma";
import { TossApiError, cancelPayment, confirmPayment } from "@/lib/toss/client";
import type { Order, Payment } from "@/generated/prisma/client";
import type { Prisma } from "@/generated/prisma/client";

export type ConfirmOrderResult =
  | { outcome: "NOT_FOUND" }
  | { outcome: "ALREADY_PAID"; order: Order; payment: Payment | null }
  | { outcome: "INVALID_STATE"; order: Order }
  | { outcome: "AMOUNT_MISMATCH"; order: Order }
  | { outcome: "CONFIRM_FAILED"; order: Order; message: string }
  | { outcome: "PAID"; order: Order; payment: Payment };

/**
 * Toss 결제 승인 API를 호출하고, 3중 검증(금액/상태/중복)을 거쳐 Order/Payment를
 * PAID로 확정한다. "success URL 도달 = 결제 완료"로 간주하지 않고, 반드시 이 함수를
 * 통해 서버가 직접 PG 승인 여부를 확인한다 (요구사항 4).
 *
 * `queryAmount`는 브라우저 리다이렉트 쿼리 파라미터에서 온 값으로, 신뢰하지 않는다 —
 * 오직 사전 이상 징후 감지용으로만 비교하고, 실제로 Toss confirm API에 보내는 금액과
 * DB Payment.amount에 기록하는 값은 항상 DB의 Order.amount(서버 원본)를 사용한다.
 */
export async function confirmOrder(
  orderId: string,
  paymentKey: string,
  queryAmount: number,
): Promise<ConfirmOrderResult> {
  const order = await prisma.order.findUnique({ where: { orderId }, include: { payment: true } });
  if (!order) return { outcome: "NOT_FOUND" };

  if (order.status === "PAID") {
    return { outcome: "ALREADY_PAID", order, payment: order.payment };
  }
  if (order.status !== "READY") {
    return { outcome: "INVALID_STATE", order };
  }
  if (queryAmount !== order.amount) {
    // 클라이언트가 URL을 조작했을 가능성. Toss confirm API를 아예 호출하지 않는다.
    return { outcome: "AMOUNT_MISMATCH", order };
  }

  let tossPayment;
  try {
    // amount는 반드시 서버 원본(order.amount)을 보낸다. queryAmount는 이미 위에서
    // order.amount와 같음을 확인했지만, 명시적으로 신뢰 가능한 값만 사용한다.
    tossPayment = await confirmPayment({ paymentKey, orderId, amount: order.amount });
  } catch (error) {
    const message = error instanceof TossApiError ? error.message : "결제 승인 요청이 실패했습니다.";
    await prisma.order.updateMany({
      where: { orderId, status: "READY" },
      data: { status: "FAILED" },
    });
    return { outcome: "CONFIRM_FAILED", order, message };
  }

  // 승인 응답 사후 검증: 상태와 금액이 우리가 기대한 값과 정확히 일치하는지 다시 확인한다.
  // 여기서 어긋난다면 이미 카드 승인이 나갔을 수 있으므로, 즉시 취소를 시도한다.
  if (tossPayment.status !== "DONE" || tossPayment.totalAmount !== order.amount) {
    await cancelPayment(paymentKey, {
      cancelReason: "서버 금액/상태 검증 실패로 인한 자동 취소",
    }).catch(() => undefined);
    await prisma.order.updateMany({
      where: { orderId, status: "READY" },
      data: { status: "FAILED" },
    });
    return { outcome: "CONFIRM_FAILED", order, message: "결제 승인 응답 검증에 실패했습니다." };
  }

  const claim = await prisma.order.updateMany({
    where: { orderId, status: "READY" },
    data: { status: "PAID", paidAt: new Date() },
  });

  if (claim.count === 0) {
    // 동시 요청(새로고침, 중복 콜백 등)이 먼저 처리를 끝냈다. 중복 승인/중복 저장하지 않는다.
    const latest = await prisma.order.findUnique({ where: { orderId }, include: { payment: true } });
    if (latest?.status === "PAID") {
      return { outcome: "ALREADY_PAID", order: latest, payment: latest.payment };
    }
    return { outcome: "INVALID_STATE", order: order };
  }

  let payment: Payment;
  try {
    payment = await prisma.payment.create({
      data: {
        orderId,
        paymentKey,
        provider: "TOSS",
        method: tossPayment.method,
        amount: tossPayment.totalAmount,
        status: "PAID",
        approvedAt: tossPayment.approvedAt ? new Date(tossPayment.approvedAt) : new Date(),
        rawResponse: tossPayment as unknown as Prisma.InputJsonValue,
      },
    });
  } catch {
    // paymentKey/orderId UNIQUE 제약 위반 - 이미 다른 요청이 Payment를 만들어 둔 경우.
    const existing = await prisma.payment.findUnique({ where: { orderId } });
    const refreshed = await prisma.order.findUniqueOrThrow({ where: { orderId } });
    if (existing) return { outcome: "ALREADY_PAID", order: refreshed, payment: existing };
    throw new Error("결제 승인 후 Payment 저장에 실패했습니다.");
  }

  const paidOrder = await prisma.order.findUniqueOrThrow({ where: { orderId } });
  return { outcome: "PAID", order: paidOrder, payment };
}
