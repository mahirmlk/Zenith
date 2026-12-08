import Link from 'next/link';
import Image from 'next/image';
import { PaperCarousel } from '@/components/PaperCarousel';
import { RotatingHeadline } from '@/components/RotatingHeadline';

export default function Home() {
  return (
    <main className="overflow-hidden bg-white text-neutral-900">
      <section className="relative isolate flex min-h-[max(100svh,62.5vw)] items-center justify-center bg-neutral-950 px-6 py-28 text-center sm:px-10 sm:py-32">
        <Image
          src="/hero-canopy.jpg"
          alt=""
          fill
          priority
          sizes="100vw"
          className="-z-20 object-contain object-center"
        />
        <div className="pointer-events-none absolute inset-0 -z-10 bg-black/55" aria-hidden="true" />
        <div className="pointer-events-none absolute inset-0 -z-[9] bg-gradient-to-b from-black/25 via-transparent to-black/45" aria-hidden="true" />

        <div className="relative z-10 mx-auto w-full max-w-6xl">
          <h1 className="mx-auto max-w-[18ch] text-balance text-[clamp(2.7rem,7.6vw,6.5rem)] font-semibold leading-[0.98] tracking-[-0.075em] text-white [text-shadow:0_2px_24px_rgba(0,0,0,0.25)]">
            <span aria-hidden="true" className="block">Research papers,</span>
            <RotatingHeadline />
            <span className="sr-only">Research papers, without the reading pile.</span>
          </h1>
          <p className="mx-auto mt-7 max-w-2xl text-pretty text-base leading-7 text-white/90 drop-shadow-[0_1px_10px_rgba(0,0,0,0.5)] sm:text-lg sm:leading-8">
            Discover research, understand its main ideas, and keep useful papers close.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link href="/feed" className="inline-flex min-h-12 items-center justify-center rounded-full bg-white px-6 text-sm font-medium text-neutral-950 transition hover:bg-neutral-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-neutral-950">
              Browse research <span className="ml-2" aria-hidden="true">↗</span>
            </Link>
            <Link href="/projects" className="inline-flex min-h-12 items-center justify-center rounded-full border border-white/65 bg-black/15 px-6 text-sm font-medium text-white transition hover:bg-white/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-neutral-950">
              View projects
            </Link>
          </div>
        </div>
      </section>

      <PaperCarousel />

      <section className="bg-[#f2f2f0] px-6 py-20 sm:px-10 sm:py-28 lg:px-16" aria-labelledby="capabilities-heading">
        <div className="mx-auto max-w-7xl">
          <header className="grid gap-6 border-b border-neutral-300 pb-10 lg:grid-cols-[1.1fr_0.9fr] lg:items-end lg:pb-12">
            <h2 id="capabilities-heading" className="max-w-3xl text-balance text-4xl font-semibold leading-[1.02] tracking-[-0.065em] text-neutral-950 sm:text-5xl lg:text-6xl">
              Get the gist. Keep the source.
            </h2>
            <p className="max-w-xl pb-1 text-base leading-7 text-neutral-600 sm:text-lg sm:leading-8">
              Start with a plain-language view of the paper, then open the original whenever you want to go deeper.
            </p>
          </header>

          <div className="grid gap-12 pt-10 lg:grid-cols-[1.15fr_0.85fr] lg:gap-20 lg:pt-14">
            <article className="relative min-w-0 border-y border-neutral-300 bg-[#f8f8f6] px-6 py-7 sm:px-10 sm:py-9 lg:px-12 lg:py-11">
              <div className="flex items-center justify-between gap-4 border-b border-neutral-200 pb-4 text-xs text-neutral-500">
                <span>arXiv · 2017</span>
                <span>Research paper</span>
              </div>
              <h3 className="mt-7 max-w-2xl text-3xl font-semibold leading-[1.04] tracking-[-0.055em] text-neutral-950 sm:text-4xl lg:text-[2.75rem]">
                Attention Is All You Need
              </h3>
              <p className="mt-4 text-sm text-neutral-500">Ashish Vaswani and colleagues</p>
              <div className="mt-8 grid gap-6 border-t border-neutral-200 pt-6 sm:grid-cols-[1fr_auto] sm:items-end">
                <p className="max-w-xl text-sm leading-6 text-neutral-700 sm:text-base sm:leading-7">
                  The Transformer models dependencies with attention alone, replacing recurrence with a more parallel approach.
                </p>
                <Link href="https://arxiv.org/abs/1706.03762" target="_blank" rel="noreferrer" className="inline-flex min-h-10 items-center gap-2 text-sm font-semibold text-neutral-950 underline decoration-neutral-400 underline-offset-4 transition hover:decoration-neutral-950 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-500">
                  Read the paper <span aria-hidden="true">↗</span>
                </Link>
              </div>
            </article>

            <div className="flex flex-col justify-center">
              <article className="border-b border-neutral-300 pb-6">
                <h3 className="text-xl font-semibold tracking-[-0.03em] text-neutral-950">Explore arXiv and Hugging Face.</h3>
                <p className="mt-2 max-w-lg text-sm leading-6 text-neutral-600">Get a plain-language starting point, then open the source directly.</p>
              </article>
              <article className="border-b border-neutral-300 py-6">
                <h3 className="text-xl font-semibold tracking-[-0.03em] text-neutral-950">Let your reading shape the feed.</h3>
                <p className="mt-2 max-w-lg text-sm leading-6 text-neutral-600">Saved papers stay in your library and help tune what you see next.</p>
              </article>
              <article className="border-b border-neutral-300 py-6">
                <h3 className="text-xl font-semibold tracking-[-0.03em] text-neutral-950">Keep the thread going.</h3>
                <p className="mt-2 max-w-lg text-sm leading-6 text-neutral-600">Build project notes, trace citations, or watch topics, authors, and benchmark results.</p>
              </article>
              <Link href="/graph" className="mt-6 inline-flex min-h-10 w-fit items-center gap-2 text-sm font-semibold text-neutral-950 transition hover:text-neutral-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-500">
                Follow a citation trail <span aria-hidden="true">↗</span>
              </Link>
            </div>
          </div>
        </div>
      </section>

      <section className="overflow-hidden bg-neutral-950 px-6 py-20 text-white sm:px-10 sm:py-28 lg:px-16" aria-labelledby="project-research-heading">
        <div className="mx-auto grid max-w-7xl gap-12 lg:grid-cols-[0.9fr_1.1fr] lg:items-center lg:gap-20">
          <div>
            <h2 id="project-research-heading" className="max-w-xl text-balance text-4xl font-semibold leading-[1.02] tracking-[-0.065em] sm:text-5xl lg:text-6xl">
              Keep the evidence next to the idea.
            </h2>
            <p className="mt-6 max-w-lg text-base leading-7 text-white/70 sm:text-lg sm:leading-8">
              Search, compare studies, and map evidence inside a project, with source sentences close to every claim.
            </p>
            <Link href="/projects" className="mt-8 inline-flex min-h-12 items-center justify-center gap-2 rounded-full bg-white px-6 text-sm font-medium text-neutral-950 transition hover:bg-neutral-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-neutral-950">
              Explore project research <span aria-hidden="true">↗</span>
            </Link>
          </div>

          <figure className="relative mx-auto w-full max-w-2xl pb-9 pl-5 sm:pl-10">
            <div className="relative z-10 bg-[#f2f2f0] p-6 text-neutral-950 shadow-[0_32px_80px_rgba(0,0,0,0.35)] sm:p-9 lg:p-10">
              <div className="flex items-center justify-between gap-4 border-b border-neutral-300 pb-4 text-xs text-neutral-500">
                <span>arXiv · 1706.03762</span>
                <span>Vaswani et al.</span>
              </div>
              <h3 className="mt-7 max-w-lg text-2xl font-semibold leading-tight tracking-[-0.04em] sm:text-3xl">
                Attention Is All You Need
              </h3>
              <p className="mt-5 max-w-xl text-sm leading-7 text-neutral-600 sm:text-base sm:leading-8">
                The Transformer allows for significantly more parallelization and can reach a new state of the art.
              </p>
              <div className="mt-7 border-l-2 border-neutral-950 pl-4 sm:pl-5">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-neutral-500">Source sentence</p>
                <blockquote className="mt-2 max-w-lg text-sm leading-6 text-neutral-800 sm:text-base sm:leading-7">
                  “The Transformer allows for significantly more parallelization.”
                </blockquote>
              </div>
            </div>
            <figcaption className="absolute bottom-0 right-0 z-20 max-w-[250px] border border-white/20 bg-[#202020] px-5 py-4 text-sm leading-6 text-white/75 shadow-xl sm:max-w-[290px] sm:px-6">
              A project keeps the source beside the evidence and the notes built around it.
            </figcaption>
          </figure>
        </div>
      </section>

      <section className="border-t border-neutral-200 bg-neutral-50 px-6 py-20 text-center sm:px-10 sm:py-24">
        <h2 className="mx-auto max-w-2xl text-balance text-3xl font-semibold tracking-[-0.055em] text-neutral-950 sm:text-4xl">
          Start with the question you cannot stop thinking about.
        </h2>
        <p className="mx-auto mt-4 max-w-lg text-base leading-7 text-neutral-600">
          Find your next useful paper, then follow where it leads.
        </p>
        <Link href="/feed" className="mt-8 inline-flex min-h-12 items-center justify-center rounded-full bg-neutral-950 px-6 text-sm font-medium text-white transition hover:bg-neutral-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-500 focus-visible:ring-offset-2">
          Browse research <span className="ml-2" aria-hidden="true">↗</span>
        </Link>
      </section>
    </main>
  );
}
