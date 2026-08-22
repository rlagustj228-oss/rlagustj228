import { redirect } from "next/navigation";
import { prisma } from "@/lib/prisma";
import { getAdminSession } from "./session";

/** Server Component(페이지)에서 사용. 세션이 없으면 로그인 페이지로 리다이렉트한다. */
export async function requireAdminPage() {
  const session = await getAdminSession();
  if (!session) redirect("/admin");

  const admin = await prisma.adminUser.findUnique({ where: { id: session.adminId } });
  if (!admin) redirect("/admin");

  return admin;
}

/** Route Handler에서 사용. 세션이 없으면 null을 반환한다(호출부에서 401 처리). */
export async function getAdminFromSession() {
  const session = await getAdminSession();
  if (!session) return null;
  return prisma.adminUser.findUnique({ where: { id: session.adminId } });
}
