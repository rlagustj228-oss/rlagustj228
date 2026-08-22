import type { Metadata } from "next";
import { requireAdminPage } from "@/lib/admin/guard";
import { getDashboardStats } from "@/lib/admin/stats";
import { AdminNav } from "@/components/admin/AdminNav";

export const metadata: Metadata = {
  title: "관리자 대시보드 | 사주톡",
  robots: { index: false },
};

function StatCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="text-xs text-zinc-400">{label}</div>
      <div className="mt-1 text-2xl font-bold text-zinc-900 dark:text-zinc-50">{value}</div>
      {hint && <div className="mt-1 text-xs text-zinc-400">{hint}</div>}
    </div>
  );
}

function formatKrw(amount: number) {
  return `${amount.toLocaleString("ko-KR")}원`;
}

export default async function AdminDashboardPage() {
  await requireAdminPage();
  const stats = await getDashboardStats();

  return (
    <div className="flex flex-1 flex-col bg-zinc-50 dark:bg-zinc-950">
      <AdminNav />
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-8 px-6 py-8">
        <section>
          <h2 className="mb-3 text-sm font-semibold text-zinc-500">오늘</h2>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <StatCard label="방문자" value={stats.today.visitors.toLocaleString("ko-KR")} />
            <StatCard
              label="사주 분석"
              value={stats.today.sajuCalculations.toLocaleString("ko-KR")}
            />
            <StatCard label="결제 건수" value={stats.today.payments.toLocaleString("ko-KR")} />
            <StatCard label="매출" value={formatKrw(stats.today.revenue)} />
          </div>
        </section>

        <section>
          <h2 className="mb-3 text-sm font-semibold text-zinc-500">전체</h2>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <StatCard label="전체 주문" value={stats.total.orders.toLocaleString("ko-KR")} />
            <StatCard label="전체 매출" value={formatKrw(stats.total.revenue)} />
            <StatCard label="환불 금액" value={formatKrw(stats.total.refundAmount)} />
            <StatCard
              label="결제 전환율"
              value={`${(stats.total.conversionRate * 100).toFixed(1)}%`}
            />
          </div>
        </section>

        <section>
          <h2 className="mb-3 text-sm font-semibold text-zinc-500">정산 (예상)</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatCard label="총 결제금액" value={formatKrw(stats.total.revenue)} />
            <StatCard
              label="PG 수수료 (예상)"
              value={formatKrw(stats.total.estimatedPgFee)}
              hint="실제 계약 수수료율과 다를 수 있어요"
            />
            <StatCard
              label="예상 정산금액"
              value={formatKrw(stats.total.estimatedSettlementAmount)}
              hint="PG 수수료·세금 등에 따라 실제 금액과 다를 수 있어요"
            />
          </div>
        </section>
      </div>
    </div>
  );
}
