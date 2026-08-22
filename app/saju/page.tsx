import type { Metadata } from "next";
import { SajuForm } from "@/components/saju/SajuForm";

export const metadata: Metadata = {
  title: "사주 정보 입력 | 사주톡",
  description: "생년월일과 출생시간을 입력하고 무료로 내 사주 핵심 키워드를 확인해보세요.",
};

export default function SajuInputPage() {
  return (
    <div className="flex flex-1 flex-col items-center bg-gradient-to-b from-indigo-50 via-white to-white px-6 py-12 dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <div className="flex w-full max-w-md flex-col gap-6">
        <div className="flex flex-col gap-2 text-center">
          <h1 className="text-2xl font-bold text-zinc-900 dark:text-zinc-50">
            사주 정보 입력
          </h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            입력한 정보는 사주 계산에만 사용되며, 회원가입 없이 바로 결과를 볼 수 있어요.
          </p>
        </div>
        <SajuForm />
      </div>
    </div>
  );
}
