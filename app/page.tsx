import Link from "next/link";

const keywords = ["재물운", "연애운", "직업운", "2027년 운세"];

export default function Home() {
  return (
    <div className="flex flex-1 flex-col items-center bg-gradient-to-b from-indigo-50 via-white to-white dark:from-zinc-950 dark:via-zinc-950 dark:to-black">
      <main className="flex w-full max-w-md flex-1 flex-col justify-center gap-10 px-6 py-20">
        <div className="flex flex-col items-center gap-4 text-center">
          <span className="rounded-full bg-indigo-100 px-4 py-1 text-sm font-medium text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-300">
            사주톡
          </span>
          <h1 className="text-3xl font-bold leading-tight tracking-tight text-zinc-900 dark:text-zinc-50">
            생년월일로 알아보는
            <br />
            나만의 사주
          </h1>
          <p className="text-base leading-7 text-zinc-500 dark:text-zinc-400">
            복잡한 명리학을 쉽게 풀어드려요.
          </p>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-2">
          {keywords.map((keyword) => (
            <span
              key={keyword}
              className="rounded-full border border-zinc-200 px-3 py-1 text-sm text-zinc-600 dark:border-zinc-800 dark:text-zinc-300"
            >
              {keyword}
            </span>
          ))}
        </div>

        <div className="flex flex-col items-center gap-3">
          <Link
            href="/saju"
            className="flex h-14 w-full items-center justify-center rounded-2xl bg-indigo-600 px-6 text-base font-semibold text-white shadow-lg shadow-indigo-600/20 transition-colors hover:bg-indigo-700"
          >
            무료로 내 사주 보기
          </Link>
          <p className="text-xs text-zinc-400 dark:text-zinc-500">
            회원가입 없이 바로 시작할 수 있어요.
          </p>
        </div>
      </main>

      <footer className="flex w-full max-w-md flex-wrap justify-center gap-x-4 gap-y-1 px-6 pb-8 text-xs text-zinc-400 dark:text-zinc-500">
        <Link href="/terms">이용약관</Link>
        <Link href="/privacy">개인정보처리방침</Link>
        <Link href="/refund">환불정책</Link>
      </footer>
    </div>
  );
}
