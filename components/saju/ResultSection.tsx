export function ResultSection({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
      <h2 className="mb-2 text-sm font-semibold text-zinc-500">{title}</h2>
      <div className="text-sm leading-6 text-zinc-700 dark:text-zinc-300">{children}</div>
    </section>
  );
}
