import { createHmac, timingSafeEqual } from "node:crypto";
import { cookies } from "next/headers";

const COOKIE_NAME = "sajutalk_admin_session";
const SESSION_TTL_SECONDS = 60 * 60 * 8; // 8시간

interface SessionPayload {
  adminId: string;
  exp: number; // epoch ms
}

function getSecret(): string {
  const secret = process.env.ADMIN_SESSION_SECRET;
  if (!secret) {
    throw new Error("ADMIN_SESSION_SECRET 환경변수가 설정되지 않았습니다.");
  }
  return secret;
}

function sign(encodedPayload: string): string {
  return createHmac("sha256", getSecret()).update(encodedPayload).digest("base64url");
}

function safeEqual(a: string, b: string): boolean {
  const bufA = Buffer.from(a);
  const bufB = Buffer.from(b);
  if (bufA.length !== bufB.length) return false;
  return timingSafeEqual(bufA, bufB);
}

/** 관리자 로그인 성공 시, httpOnly 서명 쿠키로 세션을 발급한다. */
export async function createAdminSession(adminId: string): Promise<void> {
  const payload: SessionPayload = { adminId, exp: Date.now() + SESSION_TTL_SECONDS * 1000 };
  const encoded = Buffer.from(JSON.stringify(payload)).toString("base64url");
  const signature = sign(encoded);

  const store = await cookies();
  store.set(COOKIE_NAME, `${encoded}.${signature}`, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    maxAge: SESSION_TTL_SECONDS,
    path: "/",
  });
}

export async function destroyAdminSession(): Promise<void> {
  const store = await cookies();
  store.delete(COOKIE_NAME);
}

/** 쿠키를 읽어 서명을 검증하고, 유효하면 관리자 ID를 반환한다. */
export async function getAdminSession(): Promise<{ adminId: string } | null> {
  const store = await cookies();
  const raw = store.get(COOKIE_NAME)?.value;
  if (!raw) return null;

  const separatorIndex = raw.lastIndexOf(".");
  if (separatorIndex === -1) return null;
  const encoded = raw.slice(0, separatorIndex);
  const signature = raw.slice(separatorIndex + 1);

  if (!safeEqual(sign(encoded), signature)) return null;

  let payload: SessionPayload;
  try {
    payload = JSON.parse(Buffer.from(encoded, "base64url").toString());
  } catch {
    return null;
  }
  if (typeof payload.adminId !== "string" || typeof payload.exp !== "number") return null;
  if (payload.exp < Date.now()) return null;

  return { adminId: payload.adminId };
}
