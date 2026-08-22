import { NextResponse, type NextRequest } from "next/server";
import { calculateSaju, SajuInputError } from "@/lib/saju";
import { prisma } from "@/lib/prisma";
import { getClientIp, rateLimit } from "@/lib/rateLimit";
import { getOrCreateSessionId } from "@/lib/session";
import { sajuFormSchema } from "@/lib/validation/saju";
import type { Prisma } from "@/generated/prisma/client";

export async function POST(request: NextRequest) {
  const ip = getClientIp(request);
  const { ok } = rateLimit(`saju:calculate:${ip}`, 20, 60_000);
  if (!ok) {
    return NextResponse.json({ error: "요청이 너무 많습니다. 잠시 후 다시 시도해주세요." }, { status: 429 });
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "잘못된 요청 본문입니다." }, { status: 400 });
  }

  const parsed = sajuFormSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json(
      { error: "입력값이 올바르지 않습니다.", issues: parsed.error.issues },
      { status: 400 },
    );
  }
  const input = parsed.data;

  let calculation;
  try {
    calculation = calculateSaju({
      gender: input.gender,
      calendarType: input.calendarType,
      isLeapMonth: input.isLeapMonth,
      birthDate: input.birthDate,
      birthTime: input.birthTime,
      isTimeUnknown: input.isTimeUnknown,
      birthCountry: input.birthCountry,
      birthRegion: input.birthRegion,
    });
  } catch (error) {
    if (error instanceof SajuInputError) {
      return NextResponse.json({ error: error.message }, { status: 400 });
    }
    throw error;
  }

  const sessionId = await getOrCreateSessionId();

  const sipsinSummary = {
    year: { gan: calculation.pillars.year.ganSipsin, zhi: calculation.pillars.year.zhiSipsin },
    month: { gan: calculation.pillars.month.ganSipsin, zhi: calculation.pillars.month.zhiSipsin },
    day: { zhi: calculation.pillars.day.zhiSipsin },
    time: calculation.pillars.time
      ? { gan: calculation.pillars.time.ganSipsin, zhi: calculation.pillars.time.zhiSipsin }
      : null,
  };

  const birthProfile = await prisma.birthProfile.create({
    data: {
      sessionId,
      name: input.name ?? null,
      gender: input.gender,
      calendarType: input.calendarType,
      isLeapMonth: input.isLeapMonth,
      birthDate: new Date(`${input.birthDate}T00:00:00.000Z`),
      birthTime: input.birthTime,
      isTimeUnknown: input.isTimeUnknown,
      birthCountry: input.birthCountry,
      birthRegion: input.birthRegion,
      sajuCalculation: {
        create: {
          yearPillar: calculation.pillars.year.ganZhi,
          monthPillar: calculation.pillars.month.ganZhi,
          dayPillar: calculation.pillars.day.ganZhi,
          hourPillar: calculation.pillars.time?.ganZhi ?? null,
          ohaeng: calculation.ohaengDistribution as unknown as Prisma.InputJsonValue,
          sipsin: sipsinSummary as unknown as Prisma.InputJsonValue,
          rawResult: calculation as unknown as Prisma.InputJsonValue,
          engineVersion: calculation.engineVersion,
        },
      },
    },
    select: { id: true },
  });

  return NextResponse.json({ birthProfileId: birthProfile.id }, { status: 201 });
}
