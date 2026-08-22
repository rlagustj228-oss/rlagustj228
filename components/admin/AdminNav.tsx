"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

const links = [
  { href: "/admin/dashboard", label: "대시보드" },
  { href: "/admin/orders", label: "주문 관리" },
];

export function AdminNav() {
  const pathname = usePathname();
  const router = useRouter();

  async function handleLogout() {
    await fetch("/api/admin/logout", { method: "POST" });
    router.push("/admin");
    router.refresh();
  }

  return (
    <nav className="flex items-center justify-between border-b border-zinc-200 bg-white px-6 py-4 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex items-center gap-6">
        <span className="font-bold text-zinc-900 dark:text-zinc-50">사주톡 관리자</span>
        {links.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            className={`text-sm font-medium ${
              pathname.startsWith(link.href)
                ? "text-indigo-600 dark:text-indigo-400"
                : "text-zinc-500 dark:text-zinc-400"
            }`}
          >
            {link.label}
          </Link>
        ))}
      </div>
      <button
        type="button"
        onClick={handleLogout}
        className="text-sm text-zinc-400 hover:text-zinc-600 dark:hover:text-zinc-200"
      >
        로그아웃
      </button>
    </nav>
  );
}
