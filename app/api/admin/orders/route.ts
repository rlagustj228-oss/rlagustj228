import { NextResponse, type NextRequest } from "next/server";
import { getAdminFromSession } from "@/lib/admin/guard";
import { searchOrders } from "@/lib/admin/orders";
import type { OrderStatus } from "@/generated/prisma/client";

const VALID_STATUSES: OrderStatus[] = ["READY", "PAID", "FAILED", "CANCELLED", "REFUNDED"];

export async function GET(request: NextRequest) {
  const admin = await getAdminFromSession();
  if (!admin) return NextResponse.json({ error: "인증이 필요합니다." }, { status: 401 });

  const params = request.nextUrl.searchParams;
  const statusParam = params.get("status");
  const status = VALID_STATUSES.includes(statusParam as OrderStatus)
    ? (statusParam as OrderStatus)
    : undefined;
  const amountParam = params.get("amount");

  const result = await searchOrders({
    orderId: params.get("orderId") ?? undefined,
    status,
    dateFrom: params.get("dateFrom") ?? undefined,
    dateTo: params.get("dateTo") ?? undefined,
    amount: amountParam ? Number(amountParam) : undefined,
    page: params.get("page") ? Number(params.get("page")) : undefined,
  });

  return NextResponse.json(result);
}
