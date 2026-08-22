import { NextResponse, type NextRequest } from "next/server";
import { z } from "zod";
import { getAdminFromSession } from "@/lib/admin/guard";
import { refundOrder } from "@/lib/payments/refundOrder";

const refundSchema = z.object({
  reason: z.string().trim().min(1).max(200),
});

export async function POST(
  request: NextRequest,
  { params }: RouteContext<"/api/admin/orders/[orderId]/refund">,
) {
  const admin = await getAdminFromSession();
  if (!admin) return NextResponse.json({ error: "인증이 필요합니다." }, { status: 401 });

  const { orderId } = await params;

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "잘못된 요청 본문입니다." }, { status: 400 });
  }
  const parsed = refundSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json({ error: "환불 사유를 입력해주세요." }, { status: 400 });
  }

  const result = await refundOrder(orderId, parsed.data.reason, admin.email);

  if (result.outcome === "NOT_FOUND") {
    return NextResponse.json({ error: "주문을 찾을 수 없습니다." }, { status: 404 });
  }
  if (result.outcome === "NOT_PAID") {
    return NextResponse.json({ error: "결제 완료 상태의 주문만 환불할 수 있습니다." }, { status: 409 });
  }
  if (result.outcome === "REFUND_FAILED") {
    return NextResponse.json({ error: result.message }, { status: 502 });
  }

  return NextResponse.json({ ok: true });
}
