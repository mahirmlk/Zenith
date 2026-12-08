'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import type { Route } from 'next';
import { supabase } from '@/lib/supabase';
import { signOut } from '@/lib/auth';

function ArrowUpRight({ className }: { className?: string }) {
  return (
    <svg className={className} width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M4 12 12 4M6 4h6v6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

const navLinks: { href: Route; label: string }[] = [
  { href: '/', label: 'Discover' },
  { href: '/feed', label: 'Feed' },
  { href: '/saved', label: 'Saved' },
  { href: '/projects', label: 'Projects' },
];

export function Navbar() {
  const [session, setSession] = useState<import('@supabase/supabase-js').Session | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const pathname = usePathname();
  const heroGlass = pathname === '/' && !scrolled;

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data: listener } = supabase.auth.onAuthStateChange((_event, newSession) => setSession(newSession));
    const handleScroll = () => setScrolled(window.scrollY > 8);
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => {
      listener.subscription.unsubscribe();
      window.removeEventListener('scroll', handleScroll);
    };
  }, []);

  useEffect(() => setMobileOpen(false), [pathname]);

  const handleSignOut = async () => {
    try {
      await signOut();
      window.location.href = '/';
    } catch {
      // Keep the current page visible if sign out fails.
    }
  };

  const isActive = (href: string) => href === '/' ? pathname === '/' : pathname === href || pathname.startsWith(`${href}/`);

  return (
    <nav
      aria-label="Main navigation"
      className={`${pathname === '/login' ? 'relative z-50' : 'fixed inset-x-0 top-0 z-50'} border-b transition-colors duration-200 ${
        heroGlass
          ? 'border-transparent bg-transparent text-white'
          : 'border-black/[0.07] bg-white text-neutral-900 shadow-[0_4px_24px_rgba(20,20,20,0.04)]'
      }`}
    >
      <div className="relative mx-auto flex h-[68px] max-w-7xl items-center justify-end px-5 sm:px-8 lg:px-10">
        <div className={`absolute left-1/2 hidden -translate-x-1/2 items-center gap-1 rounded-full border p-1 md:flex ${heroGlass ? 'border-white/25 bg-neutral-950/80 shadow-[0_8px_24px_rgba(0,0,0,0.22)]' : 'border-black/[0.055] bg-[#f7f7f7]'}`}>
          {navLinks.map((link) => (
            <Link
              key={link.label}
              href={link.href}
              aria-current={isActive(link.href) ? 'page' : undefined}
              className={`rounded-full px-4 py-2 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 ${
                heroGlass
                  ? `focus-visible:ring-white focus-visible:ring-offset-neutral-900 ${isActive(link.href) ? 'bg-white text-neutral-950 shadow-sm' : 'text-white hover:bg-white/15'}`
                  : `focus-visible:ring-neutral-500 ${isActive(link.href) ? 'bg-white text-[#171717] shadow-[0_1px_4px_rgba(20,20,20,0.10)]' : 'text-[#666666] hover:text-[#171717]'}`
              }`}
            >
              {link.label}
            </Link>
          ))}
        </div>

        <div className="hidden min-w-[128px] justify-end md:flex">
          {session?.user ? (
            <div className="flex items-center gap-3">
              <span className={`max-w-36 truncate text-xs ${heroGlass ? 'text-white/85' : 'text-[#737373]'}`} title={session.user.email ?? undefined}>{session.user.email}</span>
              <button onClick={handleSignOut} className={`rounded-full px-4 py-2 text-xs font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 ${heroGlass ? 'border border-white/35 text-white hover:bg-white/10 focus-visible:ring-white focus-visible:ring-offset-neutral-900' : 'border border-black/10 text-[#282828] hover:border-black/20 hover:bg-black/[0.035] focus-visible:ring-neutral-500'}`}>
                Sign out
              </button>
            </div>
          ) : (
            <Link href="/login" className={`group inline-flex min-h-10 items-center gap-1.5 rounded-full px-4 text-[13px] font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 ${heroGlass ? 'border border-white bg-white text-neutral-950 hover:bg-neutral-200 focus-visible:ring-white focus-visible:ring-offset-neutral-900' : 'bg-[#171717] text-white hover:bg-[#303030] focus-visible:ring-neutral-500'}`}>
              Sign in <ArrowUpRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
            </Link>
          )}
        </div>

        <button
          type="button"
          className={`flex h-11 w-11 items-center justify-center rounded-full transition focus-visible:outline-none focus-visible:ring-2 md:hidden ${heroGlass ? 'text-white hover:bg-white/10 focus-visible:ring-white' : 'text-[#292929] hover:bg-black/[0.045] focus-visible:ring-neutral-500'}`}
          onClick={() => setMobileOpen((open) => !open)}
          aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={mobileOpen}
          aria-controls="mobile-navigation"
        >
          {mobileOpen ? (
            <svg className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.7" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" d="m6 6 12 12M18 6 6 18" /></svg>
          ) : (
            <svg className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.7" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" d="M4 7h16M4 12h16M4 17h16" /></svg>
          )}
        </button>
      </div>

      {mobileOpen && (
        <div id="mobile-navigation" className={`border-t px-5 pb-5 pt-3 md:hidden ${heroGlass ? 'border-white/15 bg-neutral-950 text-white' : 'border-black/[0.07] bg-white text-neutral-900'}`}>
          <div className="mx-auto flex max-w-7xl flex-col gap-1">
            {navLinks.map((link) => (
              <Link key={link.label} href={link.href} aria-current={isActive(link.href) ? 'page' : undefined} className={`flex min-h-12 items-center rounded-xl px-4 text-[15px] font-medium transition focus-visible:outline-none focus-visible:ring-2 ${heroGlass ? `focus-visible:ring-white ${isActive(link.href) ? 'bg-white text-neutral-950' : 'text-white hover:bg-white/15'}` : `focus-visible:ring-neutral-500 ${isActive(link.href) ? 'bg-neutral-50 text-neutral-800' : 'text-[#4a4a4a] hover:bg-black/[0.035]'}`} `}>
                {link.label}
              </Link>
            ))}
            <div className={`mt-2 border-t pt-4 ${heroGlass ? 'border-white/15' : 'border-black/[0.07]'}`}>
              {session?.user ? (
                <div className="flex items-center justify-between gap-3">
                  <span className={`truncate text-xs ${heroGlass ? 'text-white/85' : 'text-[#737373]'}`}>{session.user.email}</span>
                  <button onClick={handleSignOut} className={`min-h-11 shrink-0 rounded-full border px-4 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 ${heroGlass ? 'border-white/35 text-white focus-visible:ring-white' : 'border-black/10 text-[#292929] focus-visible:ring-neutral-500'}`}>Sign out</button>
                </div>
              ) : (
                <Link href="/login" className={`inline-flex min-h-11 items-center gap-1 rounded-full px-5 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 ${heroGlass ? 'bg-white text-neutral-950 focus-visible:ring-white' : 'bg-[#171717] text-white focus-visible:ring-neutral-500 focus-visible:ring-offset-2'}`}>
                  Sign in <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              )}
            </div>
          </div>
        </div>
      )}
    </nav>
  );
}
