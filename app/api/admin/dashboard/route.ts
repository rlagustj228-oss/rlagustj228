import { NextResponse } from "next/server";
import { getAdminFromSession } from "@/lib/admin/guard";
import { getDashboardStats } from "@/lib/admin/stats";

export async function GET() {
  const admin = await getAdminFromSession();
  if (!admin) return NextResponse.json({ error: "인증이 필요합니다." }, { status: 401 });

  const stats = await getDashboardStats();
  return NextResponse.json(stats);
}
