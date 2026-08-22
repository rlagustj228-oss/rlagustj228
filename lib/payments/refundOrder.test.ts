import { randomUUID } from "node:crypto";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { prisma } from "@/lib/prisma";
import { refundOrder } from "./refundOrder";
import { TossApiError } from "@/lib/toss/client";

const cancelPaymentMock = vi.fn();

vi.mock("@/lib/toss/client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/toss/client")>("@/lib/toss/client");
  return {
    ...actual,
    cancelPayment: (...args: unknown[]) => cancelPaymentMock(...args),
    TossApiError: actual.TossApiError,
  };
});

let productId: string;
const createdOrderIds: string[] = [];
const createdBirthProfileIds: string[] = [];

beforeAll(async () => {
  const product = await prisma.product.create({
    data: { code: `TEST_REFUND_${randomUUID()}`, name: "테스트 상품", price: 1900, isActive: true },
  });
  productId = product.id;
});

afterAll(async () => {
  await prisma.product.delete({ where: { id: productId } }).catch(() => undefined);
});

afterEach(async () => {
  cancelPaymentMock.mockReset();

  for (const orderId of createdOrderIds.splice(0)) {
    await prisma.refundLog.deleteMany({ where: { payment: { orderId } } });
    await prisma.payment.deleteMany({ where: { orderId } });
    await prisma.order.deleteMany({ where: { orderId } });
  }
  for (const birthProfileId of createdBirthProfileIds.splice(0)) {
    await prisma.sajuCalculation.deleteMany({ where: { birthProfileId } });
    await prisma.birthProfile.deleteMany({ where: { id: birthProfileId } });
  }
});

async function createPaidOrder(amount = 1900) {
  const birthProfile = await prisma.birthProfile.create({
    data: {
      sessionId: `test-session-${randomUUID()}`,
      gender: "MALE",
      calendarType: "SOLAR",
      birthDate: new Date("2000-01-01T00:00:00.000Z"),
      birthTime: "12:00",
      birthCountry: "KR",
    },
  });
  createdBirthProfileIds.push(birthProfile.id);

  const order = await prisma.order.create({
    data: {
      orderId: `order-${randomUUID()}`,
      sessionId: birthProfile.sessionId,
      productId,
      birthProfileId: birthProfile.id,
      amount,
      status: "PAID",
      paidAt: new Date(),
    },
  });
  createdOrderIds.push(order.orderId);

  await prisma.payment.create({
    data: {
      orderId: order.orderId,
      paymentKey: `pk-${randomUUID()}`,
      provider: "TOSS",
      amount,
      status: "PAID",
      approvedAt: new Date(),
    },
  });

  return order;
}

describe("refundOrder", () => {
  it("Toss 취소가 성공하면 Order/Payment를 REFUNDED로 바꾸고 RefundLog를 남긴다", async () => {
    const order = await createPaidOrder(1900);
    cancelPaymentMock.mockResolvedValue({
      paymentKey: "pk",
      orderId: order.orderId,
      status: "CANCELED",
      totalAmount: 1900,
      method: "카드",
      approvedAt: new Date().toISOString(),
      requestedAt: new Date().toISOString(),
    });

    const result = await refundOrder(order.orderId, "고객 요청", "admin@sajutalk.test");

    expect(result.outcome).toBe("REFUNDED");
    const dbOrder = await prisma.order.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(dbOrder.status).toBe("REFUNDED");
    expect(dbOrder.cancelledAt).not.toBeNull();

    const payment = await prisma.payment.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(payment.status).toBe("CANCELLED");

    const refundLogs = await prisma.refundLog.findMany({ where: { paymentId: payment.id } });
    expect(refundLogs).toHaveLength(1);
    expect(refundLogs[0].status).toBe("SUCCESS");
    expect(refundLogs[0].requestedBy).toBe("admin@sajutalk.test");
  });

  it("Toss 취소가 실패하면 상태를 바꾸지 않는다", async () => {
    const order = await createPaidOrder(1900);
    cancelPaymentMock.mockRejectedValue(new TossApiError("이미 취소된 결제", "ALREADY_CANCELED", 400));

    const result = await refundOrder(order.orderId, "고객 요청", "admin@sajutalk.test");

    expect(result.outcome).toBe("REFUND_FAILED");
    const dbOrder = await prisma.order.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(dbOrder.status).toBe("PAID");
    const payment = await prisma.payment.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(payment.status).toBe("PAID");

    const refundLogs = await prisma.refundLog.findMany({ where: { paymentId: payment.id } });
    expect(refundLogs).toHaveLength(1);
    expect(refundLogs[0].status).toBe("FAILED");
  });

  it("PAID 상태가 아닌 주문은 환불할 수 없다", async () => {
    const order = await createPaidOrder(1900);
    await prisma.order.update({ where: { orderId: order.orderId }, data: { status: "REFUNDED" } });

    const result = await refundOrder(order.orderId, "고객 요청", "admin@sajutalk.test");

    expect(result.outcome).toBe("NOT_PAID");
    expect(cancelPaymentMock).not.toHaveBeenCalled();
  });

  it("존재하지 않는 주문은 NOT_FOUND를 반환한다", async () => {
    const result = await refundOrder("no-such-order", "사유", "admin@sajutalk.test");
    expect(result.outcome).toBe("NOT_FOUND");
  });
});
