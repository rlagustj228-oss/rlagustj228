import { prisma } from "@/lib/prisma";
import { AiGenerationError, DEFAULT_SAJU_MODEL, generateSajuPaidReport } from "@/lib/ai";
import type { SajuCalculationResult } from "@/types/saju";
import type { SajuReport } from "@/generated/prisma/client";
import type { Prisma } from "@/generated/prisma/client";

/**
 * 결제가 확인된(PAID) 주문에 대해 유료 사주 리포트를 생성한다. 이미 생성되어 있으면
 * AI를 다시 호출하지 않고 기존 결과를 그대로 반환한다 (요구사항 15/16: 동일 결제 건에서
 * AI API를 반복 호출하지 않는다). `SajuReport.orderId`의 UNIQUE 제약이 최종 방어선이다.
 *
 * 결제 승인 직후(성공 페이지)와, 결과 페이지에서 아직 리포트가 없을 때의 지연 생성
 * 양쪽에서 안전하게 재사용할 수 있도록 멱등적으로 작성했다.
 */
export async function ensureSajuReport(orderId: string): Promise<SajuReport> {
  const existing = await prisma.sajuReport.findUnique({ where: { orderId } });
  if (existing) return existing;

  const order = await prisma.order.findUnique({
    where: { orderId },
    include: { birthProfile: { include: { sajuCalculation: true } } },
  });
  if (!order || order.status !== "PAID") {
    throw new Error("결제가 확인된 주문에 대해서만 리포트를 생성할 수 있습니다.");
  }
  const sajuCalculation = order.birthProfile.sajuCalculation;
  if (!sajuCalculation) {
    throw new Error("사주 계산 결과를 찾을 수 없습니다.");
  }

  const calculation = sajuCalculation.rawResult as unknown as SajuCalculationResult;
  const thisYear = new Date().getFullYear();
  const years = [thisYear, thisYear + 1];

  try {
    const result = await generateSajuPaidReport(calculation, years);

    await prisma.aiGenerationLog.create({
      data: {
        orderId,
        model: result.model,
        promptTokens: result.promptTokens,
        completionTokens: result.completionTokens,
        costEstimate: result.costEstimateUsd,
        status: "SUCCESS",
      },
    });

    try {
      return await prisma.sajuReport.create({
        data: {
          sajuCalculationId: sajuCalculation.id,
          orderId,
          tier: "PAID",
          content: result.content as unknown as Prisma.InputJsonValue,
          aiModel: result.model,
        },
      });
    } catch {
      // orderId UNIQUE 제약 위반 - 동시 요청이 먼저 저장을 끝냈다. 그 결과를 그대로 쓴다.
      const race = await prisma.sajuReport.findUnique({ where: { orderId } });
      if (race) return race;
      throw new Error("사주 리포트 저장에 실패했습니다.");
    }
  } catch (error) {
    const message = error instanceof AiGenerationError ? error.message : "AI 리포트 생성에 실패했습니다.";
    await prisma.aiGenerationLog.create({
      data: { orderId, model: DEFAULT_SAJU_MODEL, status: "FAILED", errorMessage: message },
    });
    throw error;
  }
}
