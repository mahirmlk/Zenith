import { SkeletonCard } from '@/components/SkeletonCard';

export default function FeedLoading() {
  return (
    <main className="page-shell max-w-4xl">
      <div className="mb-6 h-12 w-48 animate-pulse rounded bg-neutral-200" />
      <div className="mb-6 h-10 w-full animate-pulse rounded-xl bg-neutral-100" />
      <div className="space-y-4">
        {Array.from({ length: 5 }).map((_, i) => (
          <SkeletonCard key={i} />
        ))}
      </div>
    </main>
  );
}
