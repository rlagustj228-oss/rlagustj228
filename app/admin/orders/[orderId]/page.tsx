import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { requireAdminPage } from "@/lib/admin/guard";
import { getOrderDetail } from "@/lib/admin/orders";
import { AdminNav } from "@/components/admin/AdminNav";
import { RefundButton } from "@/components/admin/RefundButton";
import type { OrderStatus } from "@/generated/prisma/client";

export const metadata: Metadata = {
  title: "주문 상세 | 사주톡 관리자",
  robots: { index: false },
};

const STATUS_LABEL: Record<OrderStatus, string> = {
  READY: "결제대기",
  PAID: "결제완료",
  FAILED: "결제실패",
  CANCELLED: "취소",
  REFUNDED: "환불",
};

function formatKrw(amount: number) {
  return `${amount.toLocaleString("ko-KR")}원`;
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between border-b border-zinc-100 py-3 text-sm last:border-0 dark:border-zinc-800">
      <span className="text-zinc-400">{label}</span>
      <span className="font-medium text-zinc-800 dark:text-zinc-100">{value}</span>
    </div>
  );
}

export default async function AdminOrderDetailPage({
  params,
}: PageProps<"/admin/orders/[orderId]">) {
  await requireAdminPage();
  const { orderId } = await params;

  const order = await getOrderDetail(orderId);
  if (!order) notFound();

  const isRefunded = order.status === "REFUNDED";
  const hasRefundLog = (order.payment?.refundLogs.length ?? 0) > 0;

  return (
    <div className="flex flex-1 flex-col bg-zinc-50 dark:bg-zinc-950">
      <AdminNav />
      <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 px-6 py-8">
        <h1 className="text-lg font-bold text-zinc-900 dark:text-zinc-50">주문 상세</h1>

        <div className="rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
          <Row label="주문번호" value={order.orderId} />
          <Row label="상품" value={order.product.name} />
          <Row label="결제금액" value={formatKrw(order.amount)} />
          <Row label="결제상태" value={STATUS_LABEL[order.status]} />
          <Row
            label="결제일"
            value={
              order.paidAt
                ? order.paidAt.toISOString().slice(0, 19).replace("T", " ")
                : "-"
            }
          />
          <Row label="paymentKey" value={order.payment?.paymentKey ?? "-"} />
          <Row label="환불 여부" value={isRefunded || hasRefundLog ? "환불됨" : "-"} />
        </div>

        {order.status === "PAID" && (
          <div className="rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
            <h2 className="mb-3 text-sm font-semibold text-zinc-500">환불</h2>
            <RefundButton orderId={order.orderId} />
          </div>
        )}
      </div>
    </div>
  );
}
