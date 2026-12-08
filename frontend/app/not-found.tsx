import Link from 'next/link';

export default function NotFound() {
  return (
    <main className="flex min-h-[70vh] flex-col items-center justify-center bg-neutral-50 px-5 text-neutral-950">
      <div className="text-center">
        <h1 className="mb-3 text-5xl font-semibold tracking-[-0.06em]">Page not found</h1>
        <p className="mb-6 text-base text-neutral-600">This page does not exist.</p>
        <Link href="/feed" className="inline-flex rounded-full bg-neutral-950 px-5 py-3 text-sm font-medium text-white transition-colors hover:bg-neutral-800">
          Go to Feed
        </Link>
      </div>
    </main>
  );
}
