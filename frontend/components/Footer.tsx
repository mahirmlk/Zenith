import Image from 'next/image';
import Link from 'next/link';
import type { Route } from 'next';

const columns = [
  {
    title: 'Product',
    links: [
      { label: 'Discover', href: '/' },
      { label: 'Research feed', href: '/feed' },
      { label: 'Saved papers', href: '/saved' },
    ],
  },
  {
    title: 'Library',
    links: [
      { label: 'Projects', href: '/projects' },
      { label: 'Watchlists', href: '/watchlists' },
      { label: 'Citation graph', href: '/graph' },
    ],
  },
  {
    title: 'Explore',
    links: [
      { label: 'Notifications', href: '/notifications' },
      { label: 'Your settings', href: '/settings' },
    ],
  },
  {
    title: 'Account',
    links: [{ label: 'Sign in', href: '/login' }],
  },
];

export function Footer() {
  return (
    <footer className="relative isolate min-h-[1080px] overflow-hidden bg-neutral-300 text-neutral-950 sm:min-h-[950px] lg:min-h-[860px]">
      <Image
        src="/footer-landscape.jpg"
        alt=""
        fill
        sizes="100vw"
        className="-z-20 object-cover object-[center_42%]"
      />

      <div className="relative z-10 mx-auto grid max-w-7xl gap-x-8 gap-y-10 px-6 pb-8 pt-12 sm:grid-cols-2 sm:px-10 sm:pt-14 lg:grid-cols-[minmax(250px,1.7fr)_repeat(4,minmax(110px,1fr))] lg:gap-x-10 lg:px-16 lg:pt-16">
        <div className="max-w-xs">
          <h2 className="text-xl font-semibold tracking-[-0.055em] text-neutral-950">Zenith</h2>
          <p className="mt-3 text-sm leading-6 text-neutral-800 [text-shadow:0_1px_10px_rgba(255,255,255,0.7)]">
            Discover papers, follow ideas, and keep useful research together.
          </p>
          <Link
            href="/feed"
            className="mt-5 inline-flex min-h-10 items-center gap-2 text-sm font-medium text-neutral-950 transition hover:text-neutral-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2 focus-visible:ring-offset-white"
          >
            Browse the feed <span aria-hidden="true">↗</span>
          </Link>
        </div>

        {columns.map((column) => (
          <nav key={column.title} aria-label={`Footer ${column.title}`}>
            <h3 className="text-[13px] font-semibold text-neutral-950 [text-shadow:0_1px_8px_rgba(255,255,255,0.7)]">
              {column.title}
            </h3>
            <ul className="mt-4 space-y-3">
              {column.links.map((link) => (
                <li key={link.href}>
                  <Link
                    href={link.href as Route}
                    className="text-[13px] leading-5 text-neutral-800 [text-shadow:0_1px_8px_rgba(255,255,255,0.75)] transition hover:text-neutral-950 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2 focus-visible:ring-offset-white"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>

      <div className="relative z-10 mx-auto max-w-7xl px-6 pb-12 sm:px-10 lg:px-16">
        <p className="inline-block border-t border-black/20 pt-4 text-xs font-medium text-neutral-900 [text-shadow:0_1px_10px_rgba(255,255,255,0.85)]">
          © {new Date().getFullYear()} Zenith. Research, kept in context.
        </p>
      </div>

      <div className="pointer-events-none absolute inset-x-0 bottom-0 z-0 flex h-[300px] items-end justify-center overflow-hidden sm:h-[380px] lg:h-[480px]" aria-hidden="true">
        <span className="mb-[-0.09em] select-none whitespace-nowrap text-[clamp(7rem,25vw,22rem)] font-semibold leading-[0.78] tracking-[-0.095em] text-white/95 [text-shadow:0_3px_35px_rgba(0,0,0,0.2)]">
          Zenith
        </span>
      </div>
    </footer>
  );
}
