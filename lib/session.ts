import { randomUUID } from "node:crypto";
import { cookies } from "next/headers";
import { prisma } from "@/lib/prisma";
import { startOfTodayKst } from "@/utils/kstDate";

const SESSION_COOKIE = "sajutalk_sid";
const SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 180; // 180일

/** 관리자 대시보드의 "오늘 방문자"용 카운터. 신규 세션이 발급될 때만 1 증가한다
 * (같은 방문자의 반복 요청은 세지 않는다) - 실패해도 본 흐름을 막지 않는다. */
function trackNewVisitor() {
  const date = startOfTodayKst();
  prisma.dailyStat
    .upsert({
      where: { date },
      create: { date, visitCount: 1 },
      update: { visitCount: { increment: 1 } },
    })
    .catch(() => undefined);
}

/**
 * 회원가입 없이도 주문/사주 결과를 연결할 수 있는 익명 세션 식별자.
 * Route Handler/Server Action 등 쓰기가 허용되는 컨텍스트에서만 호출한다
 * (Server Component 렌더 중에는 쿠키를 쓸 수 없다).
 */
export async function getOrCreateSessionId(): Promise<string> {
  const store = await cookies();
  const existing = store.get(SESSION_COOKIE)?.value;
  if (existing) return existing;

  const sessionId = randomUUID();
  store.set(SESSION_COOKIE, sessionId, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    maxAge: SESSION_MAX_AGE_SECONDS,
    path: "/",
  });
  trackNewVisitor();
  return sessionId;
}

/** 읽기 전용 컨텍스트(Server Component)에서 세션을 확인만 할 때 사용한다. */
export async function getSessionId(): Promise<string | null> {
  const store = await cookies();
  return store.get(SESSION_COOKIE)?.value ?? null;
}
