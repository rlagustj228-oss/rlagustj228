import { PrismaClient } from "@/generated/prisma/client";
import { PrismaPg } from "@prisma/adapter-pg";

// Prisma 7부터 PostgreSQL 연결은 driver adapter를 통해서만 이루어진다.
// https://pris.ly/d/driver-adapters
declare global {
  var __prisma: PrismaClient | undefined;
}

function createPrismaClient() {
  const adapter = new PrismaPg({ connectionString: process.env.DATABASE_URL });
  return new PrismaClient({ adapter });
}

// Next.js dev 모드의 HMR로 인해 매 요청마다 새 PrismaClient가 생성되어
// 커넥션 풀이 고갈되는 것을 방지하기 위한 싱글턴 패턴.
export const prisma = globalThis.__prisma ?? createPrismaClient();

if (process.env.NODE_ENV !== "production") {
  globalThis.__prisma = prisma;
}
