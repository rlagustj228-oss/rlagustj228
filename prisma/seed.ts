import "dotenv/config";
import { PrismaClient } from "../generated/prisma/client";
import { PrismaPg } from "@prisma/adapter-pg";

const adapter = new PrismaPg({ connectionString: process.env.DATABASE_URL });
const prisma = new PrismaClient({ adapter });

async function main() {
  const product = await prisma.product.upsert({
    where: { code: "SAJU_DETAIL" },
    update: { name: "AI 사주 상세 분석", price: 1900, isActive: true },
    create: {
      code: "SAJU_DETAIL",
      name: "AI 사주 상세 분석",
      price: 1900,
      isActive: true,
    },
  });

  console.log("Seeded product:", product);
}

main()
  .catch((error) => {
    console.error(error);
    process.exitCode = 1;
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
