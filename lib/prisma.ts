import { Pool } from "pg";
import { attachDatabasePool } from "@vercel/functions";
import { PrismaClient } from "@/generated/prisma/client";
import { PrismaPg } from "@prisma/adapter-pg";

// Prisma 7부터 PostgreSQL 연결은 driver adapter를 통해서만 이루어진다.
// https://pris.ly/d/driver-adapters
declare global {
  var __prisma: PrismaClient | undefined;
}

function createPrismaClient() {
  const pool = new Pool({ connectionString: process.env.DATABASE_URL });
  // Vercel 서버리스 함수에서 유휴 커넥션이 함수 인스턴스가 얼어붙기 전에 정상적으로
  // 정리되도록 등록한다. Vercel 환경이 아니면(VERCEL_URL 미설정) 사실상 아무 동작도
  // 하지 않으므로 로컬 개발에서도 안전하게 항상 호출한다.
  attachDatabasePool(pool);
  const adapter = new PrismaPg(pool);
  return new PrismaClient({ adapter });
}

// Next.js dev 모드의 HMR로 인해 매 요청마다 새 PrismaClient가 생성되어
// 커넥션 풀이 고갈되는 것을 방지하기 위한 싱글턴 패턴.
export const prisma = globalThis.__prisma ?? createPrismaClient();

if (process.env.NODE_ENV !== "production") {
  globalThis.__prisma = prisma;
}
