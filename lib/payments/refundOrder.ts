import { prisma } from "@/lib/prisma";
import { TossApiError, cancelPayment } from "@/lib/toss/client";

export type RefundOrderResult =
  | { outcome: "NOT_FOUND" }
  | { outcome: "NOT_PAID" }
  | { outcome: "REFUND_FAILED"; message: string }
  | { outcome: "REFUNDED" };

/**
 * 관리자 환불 처리. Toss 취소 API 호출이 성공했을 때만 DB 상태를 REFUNDED로 옮긴다 -
 * 실패하면 상태를 바꾸지 않는다 (요구사항 23).
 */
export async function refundOrder(
  orderId: string,
  reason: string,
  requestedBy: string,
): Promise<RefundOrderResult> {
  const order = await prisma.order.findUnique({ where: { orderId }, include: { payment: true } });
  if (!order || !order.payment) return { outcome: "NOT_FOUND" };
  if (order.status !== "PAID" || order.payment.status !== "PAID") {
    return { outcome: "NOT_PAID" };
  }

  let tossResult;
  try {
    tossResult = await cancelPayment(order.payment.paymentKey, { cancelReason: reason });
  } catch (error) {
    const message = error instanceof TossApiError ? error.message : "환불 요청이 실패했습니다.";
    await prisma.refundLog.create({
      data: {
        paymentId: order.payment.id,
        reason,
        amount: order.amount,
        status: "FAILED",
        requestedBy,
      },
    });
    return { outcome: "REFUND_FAILED", message };
  }

  await prisma.$transaction([
    prisma.payment.update({
      where: { id: order.payment.id },
      data: {
        status: "CANCELLED",
        rawResponse: tossResult as unknown as object,
      },
    }),
    prisma.order.update({
      where: { orderId },
      data: { status: "REFUNDED", cancelledAt: new Date() },
    }),
    prisma.refundLog.create({
      data: {
        paymentId: order.payment.id,
        reason,
        amount: order.amount,
        status: "SUCCESS",
        requestedBy,
        rawResponse: tossResult as unknown as object,
      },
    }),
  ]);

  return { outcome: "REFUNDED" };
}
