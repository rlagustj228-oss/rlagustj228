import { redirect } from "next/navigation";
import type { Metadata } from "next";
import { getAdminSession } from "@/lib/admin/session";
import { LoginForm } from "@/components/admin/LoginForm";

export const metadata: Metadata = {
  title: "관리자 로그인 | 사주톡",
  robots: { index: false },
};

export default async function AdminLoginPage() {
  const session = await getAdminSession();
  if (session) redirect("/admin/dashboard");

  return (
    <div className="flex flex-1 flex-col items-center justify-center bg-zinc-50 px-6 py-12 dark:bg-zinc-950">
      <div className="flex w-full max-w-sm flex-col gap-6">
        <h1 className="text-center text-xl font-bold text-zinc-900 dark:text-zinc-50">
          사주톡 관리자
        </h1>
        <LoginForm />
      </div>
    </div>
  );
}
