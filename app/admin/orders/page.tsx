import Link from "next/link";
import type { Metadata } from "next";
import { requireAdminPage } from "@/lib/admin/guard";
import { searchOrders } from "@/lib/admin/orders";
import { AdminNav } from "@/components/admin/AdminNav";
import type { OrderStatus } from "@/generated/prisma/client";

export const metadata: Metadata = {
  title: "주문 관리 | 사주톡 관리자",
  robots: { index: false },
};

const STATUS_LABEL: Record<OrderStatus, string> = {
  READY: "결제대기",
  PAID: "결제완료",
  FAILED: "결제실패",
  CANCELLED: "취소",
  REFUNDED: "환불",
};

const STATUS_OPTIONS: OrderStatus[] = ["READY", "PAID", "FAILED", "CANCELLED", "REFUNDED"];

function formatKrw(amount: number) {
  return `${amount.toLocaleString("ko-KR")}원`;
}

export default async function AdminOrdersPage({
  searchParams,
}: PageProps<"/admin/orders">) {
  await requireAdminPage();
  const params = await searchParams;

  const orderId = typeof params.orderId === "string" ? params.orderId : "";
  const status = typeof params.status === "string" ? params.status : "";
  const dateFrom = typeof params.dateFrom === "string" ? params.dateFrom : "";
  const dateTo = typeof params.dateTo === "string" ? params.dateTo : "";
  const amount = typeof params.amount === "string" ? params.amount : "";
  const page = typeof params.page === "string" ? Number(params.page) : 1;

  const result = await searchOrders({
    orderId: orderId || undefined,
    status: STATUS_OPTIONS.includes(status as OrderStatus) ? (status as OrderStatus) : undefined,
    dateFrom: dateFrom || undefined,
    dateTo: dateTo || undefined,
    amount: amount ? Number(amount) : undefined,
    page,
  });

  return (
    <div className="flex flex-1 flex-col bg-zinc-50 dark:bg-zinc-950">
      <AdminNav />
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-6 py-8">
        <form className="grid grid-cols-2 gap-3 rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900 sm:grid-cols-5">
          <input
            name="orderId"
            defaultValue={orderId}
            placeholder="주문번호"
            className="col-span-2 h-10 rounded-lg border border-zinc-200 px-3 text-sm dark:border-zinc-700 dark:bg-zinc-800 sm:col-span-1"
          />
          <select
            name="status"
            defaultValue={status}
            className="h-10 rounded-lg border border-zinc-200 px-3 text-sm dark:border-zinc-700 dark:bg-zinc-800"
          >
            <option value="">전체 상태</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </select>
          <input
            type="date"
            name="dateFrom"
            defaultValue={dateFrom}
            className="h-10 rounded-lg border border-zinc-200 px-3 text-sm dark:border-zinc-700 dark:bg-zinc-800"
          />
          <input
            type="date"
            name="dateTo"
            defaultValue={dateTo}
            className="h-10 rounded-lg border border-zinc-200 px-3 text-sm dark:border-zinc-700 dark:bg-zinc-800"
          />
          <input
            type="number"
            name="amount"
            defaultValue={amount}
            placeholder="결제금액"
            className="h-10 rounded-lg border border-zinc-200 px-3 text-sm dark:border-zinc-700 dark:bg-zinc-800"
          />
          <button
            type="submit"
            className="col-span-2 h-10 rounded-lg bg-indigo-600 text-sm font-semibold text-white sm:col-span-1"
          >
            검색
          </button>
        </form>

        <div className="overflow-x-auto rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-zinc-200 text-xs text-zinc-400 dark:border-zinc-800">
              <tr>
                <th className="px-4 py-3">주문번호</th>
                <th className="px-4 py-3">상품</th>
                <th className="px-4 py-3">금액</th>
                <th className="px-4 py-3">상태</th>
                <th className="px-4 py-3">생성일</th>
              </tr>
            </thead>
            <tbody>
              {result.orders.map((order) => (
                <tr
                  key={order.id}
                  className="border-b border-zinc-100 last:border-0 dark:border-zinc-800"
                >
                  <td className="px-4 py-3">
                    <Link
                      href={`/admin/orders/${order.orderId}`}
                      className="text-indigo-600 hover:underline dark:text-indigo-400"
                    >
                      {order.orderId.slice(0, 8)}...
                    </Link>
                  </td>
                  <td className="px-4 py-3">{order.product.name}</td>
                  <td className="px-4 py-3">{formatKrw(order.amount)}</td>
                  <td className="px-4 py-3">{STATUS_LABEL[order.status]}</td>
                  <td className="px-4 py-3 text-zinc-400">
                    {order.createdAt.toISOString().slice(0, 16).replace("T", " ")}
                  </td>
                </tr>
              ))}
              {result.orders.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-zinc-400">
                    조건에 맞는 주문이 없어요.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="text-center text-xs text-zinc-400">
          총 {result.total.toLocaleString("ko-KR")}건 · {result.page} / {Math.max(1, result.totalPages)} 페이지
        </div>
      </div>
    </div>
  );
}
