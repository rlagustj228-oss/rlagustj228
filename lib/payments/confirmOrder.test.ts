import { randomUUID } from "node:crypto";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { prisma } from "@/lib/prisma";
import { confirmOrder } from "./confirmOrder";
import { TossApiError } from "@/lib/toss/client";

const confirmPaymentMock = vi.fn();
const cancelPaymentMock = vi.fn();

vi.mock("@/lib/toss/client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/toss/client")>("@/lib/toss/client");
  return {
    ...actual,
    confirmPayment: (...args: unknown[]) => confirmPaymentMock(...args),
    cancelPayment: (...args: unknown[]) => cancelPaymentMock(...args),
    TossApiError: actual.TossApiError,
  };
});

let productId: string;
const createdOrderIds: string[] = [];
const createdBirthProfileIds: string[] = [];

beforeAll(async () => {
  const product = await prisma.product.create({
    data: { code: `TEST_${randomUUID()}`, name: "테스트 상품", price: 1900, isActive: true },
  });
  productId = product.id;
});

afterAll(async () => {
  await prisma.product.delete({ where: { id: productId } }).catch(() => undefined);
});

afterEach(async () => {
  confirmPaymentMock.mockReset();
  cancelPaymentMock.mockReset();

  for (const orderId of createdOrderIds.splice(0)) {
    await prisma.payment.deleteMany({ where: { orderId } });
    await prisma.refundLog.deleteMany({ where: { payment: { orderId } } });
    await prisma.aiGenerationLog.deleteMany({ where: { orderId } });
    await prisma.sajuReport.deleteMany({ where: { orderId } });
    await prisma.order.deleteMany({ where: { orderId } });
  }
  for (const birthProfileId of createdBirthProfileIds.splice(0)) {
    await prisma.sajuCalculation.deleteMany({ where: { birthProfileId } });
    await prisma.birthProfile.deleteMany({ where: { id: birthProfileId } });
  }
});

async function createReadyOrder(amount = 1900) {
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
      status: "READY",
    },
  });
  createdOrderIds.push(order.orderId);
  return order;
}

describe("confirmOrder", () => {
  it("정상 승인: 상태/금액이 일치하면 PAID로 전환하고 Payment를 만든다", async () => {
    const order = await createReadyOrder(1900);
    confirmPaymentMock.mockResolvedValue({
      paymentKey: "pk_test_1",
      orderId: order.orderId,
      status: "DONE",
      totalAmount: 1900,
      method: "카드",
      approvedAt: new Date().toISOString(),
      requestedAt: new Date().toISOString(),
    });

    const result = await confirmOrder(order.orderId, "pk_test_1", 1900);

    expect(result.outcome).toBe("PAID");
    expect(confirmPaymentMock).toHaveBeenCalledWith({
      paymentKey: "pk_test_1",
      orderId: order.orderId,
      amount: 1900,
    });

    const dbOrder = await prisma.order.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(dbOrder.status).toBe("PAID");
    expect(dbOrder.paidAt).not.toBeNull();

    const payment = await prisma.payment.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(payment.status).toBe("PAID");
    expect(payment.amount).toBe(1900);
  });

  it("중복 호출: 이미 PAID인 주문은 Toss를 다시 호출하지 않고 idempotent하게 반환한다", async () => {
    const order = await createReadyOrder(1900);
    confirmPaymentMock.mockResolvedValue({
      paymentKey: "pk_test_2",
      orderId: order.orderId,
      status: "DONE",
      totalAmount: 1900,
      method: "카드",
      approvedAt: new Date().toISOString(),
      requestedAt: new Date().toISOString(),
    });

    const first = await confirmOrder(order.orderId, "pk_test_2", 1900);
    expect(first.outcome).toBe("PAID");
    expect(confirmPaymentMock).toHaveBeenCalledTimes(1);

    const second = await confirmOrder(order.orderId, "pk_test_2", 1900);
    expect(second.outcome).toBe("ALREADY_PAID");
    // 두 번째 호출은 Toss confirm API를 다시 부르지 않는다 (호출 횟수 그대로 1).
    expect(confirmPaymentMock).toHaveBeenCalledTimes(1);

    const payments = await prisma.payment.findMany({ where: { orderId: order.orderId } });
    expect(payments).toHaveLength(1);
  });

  it("금액 조작 감지: 쿼리 금액이 서버 금액과 다르면 Toss를 호출하지 않는다", async () => {
    const order = await createReadyOrder(1900);

    const result = await confirmOrder(order.orderId, "pk_test_3", 100);

    expect(result.outcome).toBe("AMOUNT_MISMATCH");
    expect(confirmPaymentMock).not.toHaveBeenCalled();

    const dbOrder = await prisma.order.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(dbOrder.status).toBe("READY");
  });

  it("Toss 승인 API가 실패하면 주문을 FAILED로 바꾼다", async () => {
    const order = await createReadyOrder(1900);
    confirmPaymentMock.mockRejectedValue(new TossApiError("카드 승인 거절", "REJECT_CARD", 400));

    const result = await confirmOrder(order.orderId, "pk_test_4", 1900);

    expect(result.outcome).toBe("CONFIRM_FAILED");
    const dbOrder = await prisma.order.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(dbOrder.status).toBe("FAILED");
  });

  it("승인 응답 금액이 서버 금액과 다르면 즉시 취소하고 FAILED로 바꾼다", async () => {
    const order = await createReadyOrder(1900);
    confirmPaymentMock.mockResolvedValue({
      paymentKey: "pk_test_5",
      orderId: order.orderId,
      status: "DONE",
      totalAmount: 999999, // 서버가 보낸 금액과 다른 값 (이상 응답 시나리오)
      method: "카드",
      approvedAt: new Date().toISOString(),
      requestedAt: new Date().toISOString(),
    });
    cancelPaymentMock.mockResolvedValue({});

    const result = await confirmOrder(order.orderId, "pk_test_5", 1900);

    expect(result.outcome).toBe("CONFIRM_FAILED");
    expect(cancelPaymentMock).toHaveBeenCalledWith(
      "pk_test_5",
      expect.objectContaining({ cancelReason: expect.any(String) }),
    );
    const dbOrder = await prisma.order.findUniqueOrThrow({ where: { orderId: order.orderId } });
    expect(dbOrder.status).toBe("FAILED");
  });

  it("존재하지 않는 주문이면 NOT_FOUND를 반환한다", async () => {
    const result = await confirmOrder("no-such-order", "pk_test_6", 1900);
    expect(result.outcome).toBe("NOT_FOUND");
    expect(confirmPaymentMock).not.toHaveBeenCalled();
  });
});
