import { prisma } from "@/lib/prisma";
import { startOfTodayKst } from "@/utils/kstDate";

// PG 수수료 추정 비율. 실제 계약 수수료율(카드/간편결제 등 수단별로 다름)과 다를 수 있으므로
// "예상" 값으로만 사용한다 - 대시보드 UI에도 반드시 "예상"이라는 표현을 함께 노출한다
// (요구사항 25). 배포 전 실제 토스페이먼츠 계약 수수료율로 교체할 것.
export const ESTIMATED_PG_FEE_RATE = 0.033;

export interface DashboardStats {
  today: {
    visitors: number;
    sajuCalculations: number;
    payments: number;
    revenue: number;
  };
  total: {
    orders: number;
    paidOrders: number;
    revenue: number;
    refundAmount: number;
    estimatedPgFee: number;
    estimatedSettlementAmount: number;
    conversionRate: number; // 0~1
  };
}

export async function getDashboardStats(): Promise<DashboardStats> {
  const todayStart = startOfTodayKst();

  const [
    todayVisitStat,
    todaySajuCount,
    todayPaidAgg,
    totalOrders,
    totalPaidAgg,
    refundedAgg,
  ] = await Promise.all([
    prisma.dailyStat.findUnique({ where: { date: todayStart } }),
    prisma.sajuCalculation.count({ where: { createdAt: { gte: todayStart } } }),
    prisma.order.aggregate({
      where: { status: "PAID", paidAt: { gte: todayStart } },
      _count: true,
      _sum: { amount: true },
    }),
    prisma.order.count(),
    prisma.order.aggregate({ where: { status: "PAID" }, _count: true, _sum: { amount: true } }),
    prisma.order.aggregate({ where: { status: "REFUNDED" }, _sum: { amount: true } }),
  ]);

  const totalRevenue = totalPaidAgg._sum.amount ?? 0;
  const totalRefundAmount = refundedAgg._sum.amount ?? 0;
  const estimatedPgFee = Math.round(totalRevenue * ESTIMATED_PG_FEE_RATE);
  const totalPaidOrders = totalPaidAgg._count;

  return {
    today: {
      visitors: todayVisitStat?.visitCount ?? 0,
      sajuCalculations: todaySajuCount,
      payments: todayPaidAgg._count,
      revenue: todayPaidAgg._sum.amount ?? 0,
    },
    total: {
      orders: totalOrders,
      paidOrders: totalPaidOrders,
      revenue: totalRevenue,
      refundAmount: totalRefundAmount,
      estimatedPgFee,
      estimatedSettlementAmount: totalRevenue - estimatedPgFee - totalRefundAmount,
      conversionRate: totalOrders > 0 ? totalPaidOrders / totalOrders : 0,
    },
  };
}
