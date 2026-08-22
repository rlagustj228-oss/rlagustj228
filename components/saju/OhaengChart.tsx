import type { OhaengDistribution } from "@/types/saju";

const OHAENG_COLOR: Record<keyof OhaengDistribution, string> = {
  목: "bg-emerald-500",
  화: "bg-red-500",
  토: "bg-amber-500",
  금: "bg-zinc-400",
  수: "bg-blue-500",
};

const OHAENG_ORDER: (keyof OhaengDistribution)[] = ["목", "화", "토", "금", "수"];

export function OhaengChart({ distribution }: { distribution: OhaengDistribution }) {
  const max = Math.max(1, ...Object.values(distribution));

  return (
    <div className="flex flex-col gap-3">
      {OHAENG_ORDER.map((key) => {
        const value = distribution[key];
        const widthPercent = (value / max) * 100;
        return (
          <div key={key} className="flex items-center gap-3">
            <span className="w-4 text-sm font-medium text-zinc-600 dark:text-zinc-300">
              {key}
            </span>
            <div className="h-3 flex-1 overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
              <div
                className={`h-full rounded-full ${OHAENG_COLOR[key]} transition-[width]`}
                style={{ width: `${widthPercent}%` }}
              />
            </div>
            <span className="w-4 text-right text-sm text-zinc-400">{value}</span>
          </div>
        );
      })}
    </div>
  );
}
