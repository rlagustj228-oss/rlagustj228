import { prisma } from "@/lib/prisma";
import type { OrderStatus, Prisma } from "@/generated/prisma/client";

export interface OrderSearchFilters {
  orderId?: string;
  status?: OrderStatus;
  dateFrom?: string; // YYYY-MM-DD, Order.createdAt 기준
  dateTo?: string;
  amount?: number;
  page?: number;
}

const PAGE_SIZE = 20;

export async function searchOrders(filters: OrderSearchFilters) {
  const where: Prisma.OrderWhereInput = {};

  if (filters.orderId) {
    where.orderId = { contains: filters.orderId, mode: "insensitive" };
  }
  if (filters.status) {
    where.status = filters.status;
  }
  if (filters.amount !== undefined) {
    where.amount = filters.amount;
  }
  if (filters.dateFrom || filters.dateTo) {
    where.createdAt = {
      ...(filters.dateFrom ? { gte: new Date(`${filters.dateFrom}T00:00:00.000Z`) } : {}),
      ...(filters.dateTo ? { lte: new Date(`${filters.dateTo}T23:59:59.999Z`) } : {}),
    };
  }

  const page = Math.max(1, filters.page ?? 1);

  const [orders, total] = await Promise.all([
    prisma.order.findMany({
      where,
      include: { product: true, payment: true },
      orderBy: { createdAt: "desc" },
      skip: (page - 1) * PAGE_SIZE,
      take: PAGE_SIZE,
    }),
    prisma.order.count({ where }),
  ]);

  return { orders, total, page, pageSize: PAGE_SIZE, totalPages: Math.ceil(total / PAGE_SIZE) };
}

export function getOrderDetail(orderId: string) {
  return prisma.order.findUnique({
    where: { orderId },
    include: {
      product: true,
      payment: { include: { refundLogs: true } },
      birthProfile: true,
    },
  });
}
