import { randomUUID } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";
import { z } from "zod";
import { prisma } from "@/lib/prisma";
import { getOrCreateSessionId } from "@/lib/session";
import { getClientIp, rateLimit } from "@/lib/rateLimit";

const createOrderSchema = z.object({
  birthProfileId: z.string().min(1),
  // 현재 상품이 하나뿐이지만, 확장을 대비해 코드로 받는다. 기본값은 유일한 유료 상품.
  productCode: z.string().min(1).default("SAJU_DETAIL"),
});

export async function POST(request: NextRequest) {
  const ip = getClientIp(request);
  const { ok } = rateLimit(`orders:create:${ip}`, 10, 60_000);
  if (!ok) {
    return NextResponse.json({ error: "요청이 너무 많습니다. 잠시 후 다시 시도해주세요." }, { status: 429 });
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "잘못된 요청 본문입니다." }, { status: 400 });
  }

  const parsed = createOrderSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json({ error: "입력값이 올바르지 않습니다." }, { status: 400 });
  }

  const sessionId = await getOrCreateSessionId();

  const birthProfile = await prisma.birthProfile.findUnique({
    where: { id: parsed.data.birthProfileId },
  });
  // 본인 세션 소유의 사주 정보에 대해서만 주문을 만들 수 있다.
  if (!birthProfile || birthProfile.sessionId !== sessionId) {
    return NextResponse.json({ error: "사주 정보를 찾을 수 없습니다." }, { status: 404 });
  }

  // 가격은 반드시 서버가 DB에서 조회한 값을 사용한다. 클라이언트가 보낸 금액은 없다 —
  // 애초에 요청 바디에 amount 필드 자체가 없다(요구사항 2, 21).
  const product = await prisma.product.findUnique({ where: { code: parsed.data.productCode } });
  if (!product || !product.isActive) {
    return NextResponse.json({ error: "판매 중인 상품이 아닙니다." }, { status: 404 });
  }

  const order = await prisma.order.create({
    data: {
      orderId: randomUUID(),
      sessionId,
      productId: product.id,
      birthProfileId: birthProfile.id,
      amount: product.price,
      status: "READY",
    },
  });

  return NextResponse.json(
    {
      orderId: order.orderId,
      amount: order.amount,
      orderName: product.name,
    },
    { status: 201 },
  );
}
