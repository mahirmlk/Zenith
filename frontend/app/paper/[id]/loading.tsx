export default function PaperLoading() {
  return (
    <main className="page-shell max-w-3xl">
      <div className="surface-card p-6 sm:p-8">
        <div className="mb-4 h-9 w-3/4 animate-pulse rounded bg-neutral-200" />
        <div className="mb-6 h-4 w-1/2 animate-pulse rounded bg-neutral-100" />
        <div className="mb-6 h-20 w-full animate-pulse rounded-xl bg-neutral-100" />
        <div className="mb-4 h-32 w-full animate-pulse rounded-xl bg-neutral-100" />
        <div className="h-10 w-32 animate-pulse rounded-full bg-neutral-200" />
      </div>
    </main>
  );
}
