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

      <div className="loop-marquee-viewport overflow-hidden border-b border-neutral-950 bg-neutral-950 py-3.5" aria-hidden="true">
        <div className="loop-marquee-track flex w-max items-center gap-10 pr-10 font-mono text-[11px] font-semibold uppercase tracking-[0.22em] text-white/80">
          {[0, 1].map((copy) => (
            <span key={copy} className="flex items-center gap-10">
              {['Pin the claim', 'Freeze the rule', 'Measure locally', 'Decide honestly', 'Reopen on new evidence'].map((phrase) => (
                <span key={phrase} className="flex items-center gap-10">
                  <span>{phrase}</span>
                  <span className="text-white/35">✦</span>
                </span>
              ))}
            </span>
          ))}
        </div>
      </div>
      <p className="sr-only">
        Zenith workflow: pin the claim, freeze the rule, measure locally, decide honestly, and reopen on new evidence.
      </p>

      <section className="bg-[#f2f2f0] px-6 py-20 sm:px-10 sm:py-28 lg:px-16" aria-labelledby="capabilities-heading">
        <div className="mx-auto max-w-7xl">
          <header className="grid gap-6 border-b border-neutral-300 pb-10 lg:grid-cols-[1.1fr_0.9fr] lg:items-end lg:pb-12">
            <div>
              <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.18em] text-neutral-500">
                The decision loop
              </p>
              <h2 id="capabilities-heading" className="mt-3 max-w-3xl text-balance text-4xl font-semibold leading-[1.02] tracking-[-0.065em] text-neutral-950 sm:text-5xl lg:text-6xl">
                Get the gist. Keep the source.
              </h2>
            </div>
            <p className="max-w-xl pb-1 text-base leading-7 text-neutral-600 sm:text-lg sm:leading-8">
              One saved question, pinned evidence, and a frozen success rule — so the decision comes from your measurements, not the abstract.
            </p>
          </header>

          <div className="grid gap-12 pt-10 lg:grid-cols-[1.15fr_0.85fr] lg:gap-20 lg:pt-14">
            <article className="relative min-w-0 border-2 border-neutral-950 bg-white px-6 py-7 shadow-[14px_14px_0_0_#171717] transition-all duration-300 hover:-translate-y-1 hover:shadow-[20px_20px_0_0_#171717] sm:px-10 sm:py-9 lg:px-12 lg:py-11">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-200 pb-4">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-neutral-500">
                  Synthetic demo · Recall@10
                </span>
                <span className="rounded-full bg-amber-100 px-3 py-1 text-[11px] font-semibold text-amber-900">
                  Illustrative data
                </span>
              </div>

              <h3 className="mt-6 max-w-2xl text-2xl font-semibold leading-[1.12] tracking-[-0.045em] text-neutral-950 sm:text-3xl lg:text-[2.1rem]">
                Should BM25 be replaced by a dense retriever on a 16&nbsp;GB laptop?
              </h3>
              <p className="mt-3 max-w-xl text-sm leading-6 text-neutral-600 sm:text-base sm:leading-7">
                One saved question. Three papers. Only results under matched
                conditions are allowed to win.
              </p>

              <div className="mt-7 overflow-x-auto border border-neutral-200">
                <table className="w-full min-w-[520px] text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-neutral-200 bg-[#f8f8f6] text-neutral-500">
                      <th className="px-4 py-2.5 font-semibold">Method</th>
                      <th className="px-4 py-2.5 font-semibold">Split</th>
                      <th className="px-4 py-2.5 font-semibold">Result</th>
                      <th className="px-4 py-2.5 font-semibold">Verdict</th>
                    </tr>
                  </thead>
                  <tbody className="text-neutral-800">
                    <tr className="border-b border-neutral-100">
                      <td className="px-4 py-3 font-medium text-neutral-950">BM25</td>
                      <td className="px-4 py-3 font-mono">S</td>
                      <td className="px-4 py-3 font-mono font-semibold text-neutral-950">0.68</td>
                      <td className="px-4 py-3 text-neutral-500">baseline</td>
                    </tr>
                    <tr className="border-b border-neutral-100">
                      <td className="px-4 py-3 font-medium text-neutral-950">Dense retriever</td>
                      <td className="px-4 py-3 font-mono">S</td>
                      <td className="px-4 py-3 font-mono font-semibold text-neutral-950">0.72</td>
                      <td className="px-4 py-3">
                        <span className="rounded-full bg-neutral-950 px-2.5 py-1 text-[11px] font-semibold text-white">+0.04 on paper</span>
                      </td>
                    </tr>
                    <tr>
                      <td className="px-4 py-3 font-medium text-neutral-950">Reranked pipeline</td>
                      <td className="px-4 py-3 font-mono">T</td>
                      <td className="px-4 py-3 font-mono font-semibold text-neutral-950">0.81</td>
                      <td className="px-4 py-3">
                        <span className="rounded-full bg-amber-100 px-2.5 py-1 text-[11px] font-semibold text-amber-900">not comparable</span>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="mt-6 bg-neutral-950 px-5 py-4 text-white sm:px-6">
                <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-white/60">
                  Frozen rule — decided before measuring
                </p>
                <p className="mt-1.5 text-sm leading-6 sm:text-base">
                  Adopt only if the local gain is at least <strong>+0.02</strong> and peak RAM stays below <strong>12&nbsp;GB</strong>.
                </p>
              </div>

              <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t border-neutral-200 pt-5">
                <p className="max-w-md text-sm leading-6 text-neutral-700">
                  <span className="font-semibold text-red-800">Local proxy trial: +0.01 at 9&nbsp;GB.</span>{' '}
                  It misses the frozen gain rule — so the honest verdict is <strong className="text-neutral-950">keep BM25 for now</strong>.
                </p>
                <Link href="/projects" className="inline-flex min-h-10 items-center gap-2 text-sm font-semibold text-neutral-950 underline decoration-neutral-400 underline-offset-4 transition hover:decoration-neutral-950 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-500">
                  Try the demo in a project <span aria-hidden="true">↗</span>
                </Link>
              </div>
            </article>

            <div className="flex flex-col justify-center">
              <article className="border-b border-neutral-300 pb-6">
                <h3 className="text-xl font-semibold tracking-[-0.03em] text-neutral-950">Pin the claim, not the headline.</h3>
                <p className="mt-2 max-w-lg text-sm leading-6 text-neutral-600">Every value keeps its exact source sentence, split and dataset version. Mismatched setups sit side by side — they are never ranked as winners.</p>
              </article>
              <article className="border-b border-neutral-300 py-6">
                <h3 className="text-xl font-semibold tracking-[-0.03em] text-neutral-950">Freeze the test before you run it.</h3>
                <p className="mt-2 max-w-lg text-sm leading-6 text-neutral-600">The success rule, substitutions and unknowns lock into an immutable plan revision you can export as Markdown or JSON.</p>
              </article>
              <article className="border-b border-neutral-300 py-6">
                <h3 className="text-xl font-semibold tracking-[-0.03em] text-neutral-950">Measure locally. Decide honestly.</h3>
                <p className="mt-2 max-w-lg text-sm leading-6 text-neutral-600">Import your own measurements for a deterministic pass, fail, or inconclusive — then record adopt, defer, or reject with your reason.</p>
              </article>
              <Link href="/graph" className="mt-6 inline-flex min-h-10 w-fit items-center gap-2 text-sm font-semibold text-neutral-950 transition hover:text-neutral-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-500">
                Follow a citation trail <span aria-hidden="true">↗</span>
              </Link>
            </div>
          </div>
        </div>
      </section>

      <section id="how-it-works" className="bg-white px-6 py-20 sm:px-10 sm:py-28 lg:px-16" aria-labelledby="loop-heading">
        <div className="mx-auto max-w-7xl">
          <header className="flex flex-wrap items-end justify-between gap-6">
            <h2 id="loop-heading" className="max-w-2xl text-balance text-4xl font-semibold leading-[1.02] tracking-[-0.065em] text-neutral-950 sm:text-5xl">
              From a paper to a tested result.
            </h2>
            <p className="max-w-md pb-1 text-base leading-7 text-neutral-600">
              The feed finds candidates. A saved question turns one of them into a
              decision your team can inspect, revise, and repeat.
            </p>
          </header>

          <ol className="mt-12 grid gap-px overflow-hidden border border-neutral-950 bg-neutral-950 sm:grid-cols-2 lg:grid-cols-4">
            {([
              ['Discover & attach', 'Search arXiv and Hugging Face, add papers to a project — even ones found only in live search — and watch topics, authors, and official benchmarks for changes.'],
              ['Pin exact evidence', 'Open any value at its source sentence, page, or table cell. “Abstract only”, “not reported”, and “extraction failed” stay labelled instead of being filled in.'],
              ['Freeze the smallest useful test', 'Published setup beside your local proxy test, substitutions declared up front, and the success rule locked before any result exists.'],
              ['Measure, then decide', 'Import local measurements for a scored pass, fail, or inconclusive — then record adopt, defer, or reject with your reason. New evidence reopens review; it never rewrites the decision.'],
            ] as const).map(([title, body]) => (
              <li key={title} className="group bg-white p-6 transition-colors duration-300 hover:bg-neutral-950 focus-within:bg-neutral-950 sm:p-8">
                <span aria-hidden="true" className="block h-2.5 w-2.5 rotate-45 bg-neutral-950 transition-colors duration-300 group-hover:bg-white group-focus-within:bg-white" />
                <h3 className="mt-5 text-lg font-semibold tracking-[-0.03em] text-neutral-950 transition-colors duration-300 group-hover:text-white group-focus-within:text-white">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-neutral-600 transition-colors duration-300 group-hover:text-white/65 group-focus-within:text-white/65">{body}</p>
              </li>
            ))}
          </ol>

          <ul className="mt-0 grid grid-cols-2 border-x border-b border-neutral-950 lg:grid-cols-4" aria-label="Guarantees">
            {[
              'Immutable plan revisions',
              'Duplicate imports rejected',
              'Zero fabricated citations',
              'Decisions never rewritten',
            ].map((item) => (
              <li key={item} className="border-neutral-200 px-5 py-3.5 text-center font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-neutral-700 odd:border-r lg:border-r lg:last:border-r-0">
                {item}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section aria-labelledby="artifacts-heading" className="border-t border-neutral-200 bg-[#f2f2f0] px-6 py-20 sm:px-10 sm:py-28 lg:px-16">
        <h2 id="artifacts-heading" className="sr-only">
          What Zenith produces: a frozen plan, a scored measurement, and a recorded decision
        </h2>
        <div className="mx-auto max-w-7xl">
          <div className="relative grid gap-6 lg:grid-cols-3">
            <span aria-hidden="true" className="absolute left-1/3 top-10 z-10 hidden -translate-x-1/2 font-mono text-xl text-neutral-400 lg:block">→</span>
            <span aria-hidden="true" className="absolute left-2/3 top-10 z-10 hidden -translate-x-1/2 font-mono text-xl text-neutral-400 lg:block">→</span>

            <article className="border-2 border-neutral-950 bg-white p-6 shadow-[10px_10px_0_0_#171717] transition-transform duration-300 hover:-translate-y-1 lg:mt-12">
              <div className="flex items-center justify-between gap-3">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-neutral-500">Frozen plan · plan-v1</span>
                <span className="rounded-full bg-neutral-950 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-white">Frozen</span>
              </div>
              <p className="mt-5 text-sm leading-6 text-neutral-800">
                “The dense retriever reaches Recall@10 of 0.72 against 0.68 for BM25.”
              </p>
              <dl className="mt-5 space-y-2 border-t border-neutral-200 pt-4 font-mono text-[12px] text-neutral-700">
                <div className="flex justify-between"><dt>min_absolute_gain</dt><dd className="font-semibold text-neutral-950">≥ +0.02</dd></div>
                <div className="flex justify-between"><dt>peak_ram_gb</dt><dd className="font-semibold text-neutral-950">&lt; 12 GB</dd></div>
                <div className="flex justify-between"><dt>mode</dt><dd className="font-semibold text-neutral-950">proxy</dd></div>
              </dl>
              <p className="mt-5 border-t border-neutral-200 pt-4 text-[12px] leading-5 text-neutral-500">
                Unknowns kept visible: published split conditions, local dataset revision, peak RAM in the paper.
              </p>
            </article>

            <article className="bg-neutral-950 p-6 text-white shadow-[0_32px_70px_rgba(0,0,0,0.35)] transition-transform duration-300 hover:-translate-y-1">
              <div className="flex items-center justify-between gap-3">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-white/50">Local import · proxy trial</span>
                <span className="rounded-full border border-red-400/40 bg-red-500/15 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-red-300">Fail</span>
              </div>
              <dl className="mt-5 space-y-2 font-mono text-[12px] text-white/75">
                <div className="flex justify-between"><dt>candidate</dt><dd className="font-semibold text-white">0.70</dd></div>
                <div className="flex justify-between"><dt>baseline</dt><dd className="font-semibold text-white">0.69</dd></div>
                <div className="flex justify-between"><dt>peak RAM</dt><dd className="font-semibold text-white">9 GB</dd></div>
              </dl>
              <div className="mt-6">
                <div className="flex justify-between font-mono text-[11px] text-white/50">
                  <span>mean gain +0.01</span>
                  <span>threshold +0.02</span>
                </div>
                <div className="relative mt-2 h-2 overflow-hidden rounded-full bg-white/15">
                  <div className="h-full w-1/2 rounded-full bg-red-400" />
                  <span aria-hidden="true" className="absolute right-0 top-0 h-full w-0.5 bg-white" />
                </div>
              </div>
              <ul className="mt-5 space-y-1.5 border-t border-white/15 pt-4 font-mono text-[12px]">
                <li className="flex justify-between"><span className="text-white/60">min_absolute_gain</span><span className="font-semibold text-red-300">missed</span></li>
                <li className="flex justify-between"><span className="text-white/60">peak_ram_gb</span><span className="font-semibold text-emerald-300">within limit</span></li>
              </ul>
              <p className="mt-5 text-[12px] leading-5 text-white/50">
                Scored deterministically. A single trial claims no significance.
              </p>
            </article>

            <article className="border border-neutral-300 bg-white p-6 transition-transform duration-300 hover:-translate-y-1 lg:mt-12">
              <div className="flex items-center justify-between gap-3">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-neutral-500">Decision · recorded</span>
                <span className="rounded-full border border-neutral-950 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-neutral-950">Append-only</span>
              </div>
              <p className="mt-5 text-2xl font-semibold leading-tight tracking-[-0.03em] text-neutral-950">
                Keep BM25 — for now.
              </p>
              <blockquote className="mt-3 border-l-2 border-neutral-950 pl-4 text-sm leading-6 text-neutral-700">
                “The local gain misses the frozen threshold. Revisit when a stronger
                dense model fits the same laptop.”
              </blockquote>
              <p className="mt-5 border-t border-neutral-200 pt-4 font-mono text-[11px] leading-5 text-neutral-500">
                saved by you · linked to plan-v1 + import<br />
                new evidence can reopen review — it cannot rewrite this
              </p>
            </article>
          </div>

          <p className="mt-10 text-center font-mono text-[11px] font-semibold uppercase tracking-[0.18em] text-neutral-500">
            Every step exportable — Markdown decision report + JSON manifest
          </p>
        </div>
      </section>

      <section className="relative overflow-hidden bg-neutral-950 px-6 py-20 text-white sm:px-10 sm:py-28 lg:px-16" aria-labelledby="project-research-heading">
        <div aria-hidden="true" className="pointer-events-none absolute -right-40 -top-40 h-[34rem] w-[34rem] rounded-full bg-white/10 blur-3xl" />
        <div aria-hidden="true" className="pointer-events-none absolute -bottom-52 -left-40 h-[28rem] w-[28rem] rounded-full bg-white/[0.07] blur-3xl" />
        <div className="relative mx-auto grid max-w-7xl gap-12 lg:grid-cols-[0.9fr_1.1fr] lg:items-center lg:gap-20">
          <div>
            <h2 id="project-research-heading" className="max-w-xl text-balance text-4xl font-semibold leading-[1.02] tracking-[-0.065em] sm:text-5xl lg:text-6xl">
              Every number keeps its source.
            </h2>
            <p className="mt-6 max-w-lg text-base leading-7 text-white/70 sm:text-lg sm:leading-8">
              Open any value to see the exact sentence it came from, under which
              split and dataset version — and correct it without erasing history.
            </p>
            <ul className="mt-8 max-w-lg space-y-0 border-t border-white/15 text-sm">
              {[
                ['Verified excerpts', 'checked character-for-character against stored source text'],
                ['Matched comparisons only', 'no winner across different splits, datasets, or protocols'],
                ['Corrections with provenance', 'author, timestamp, and the original value preserved'],
              ].map(([title, body]) => (
                <li key={title} className="flex items-baseline gap-3 border-b border-white/15 py-3">
                  <span aria-hidden="true" className="font-mono text-white/50">✓</span>
                  <span>
                    <strong className="font-semibold text-white">{title}</strong>
                    <span className="text-white/60"> — {body}</span>
                  </span>
                </li>
              ))}
            </ul>
            <Link href="/projects" className="mt-8 inline-flex min-h-12 items-center justify-center gap-2 rounded-full bg-white px-6 text-sm font-medium text-neutral-950 transition hover:bg-neutral-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-neutral-950">
              Open a project workspace <span aria-hidden="true">↗</span>
            </Link>
          </div>

          <figure className="relative mx-auto w-full max-w-2xl rotate-[-1.2deg] pb-9 pl-5 transition-transform duration-700 hover:rotate-0 sm:pl-10">
            <div className="relative z-10 bg-[#f2f2f0] p-6 text-neutral-950 shadow-[0_32px_80px_rgba(0,0,0,0.35)] sm:p-9 lg:p-10">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-300 pb-4">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-neutral-500">
                  Claim · Recall@10
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-green-100 px-3 py-1 text-[11px] font-semibold text-green-900">
                  <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-green-600" />
                  Excerpt verified
                </span>
              </div>
              <p className="mt-6 text-lg font-semibold leading-snug tracking-[-0.02em] sm:text-xl">
                “The dense retriever reaches Recall@10 of 0.72 against 0.68 for BM25.”
              </p>
              <div className="mt-5 border-l-2 border-neutral-950 pl-4 sm:pl-5">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-neutral-500">Exact source sentence</p>
                <blockquote className="mt-2 max-w-lg text-sm leading-6 text-neutral-800 sm:text-base sm:leading-7">
                  “On split S of dataset D version v2 the dense retriever reaches Recall@10 of 0.72 against 0.68 for BM25.”
                </blockquote>
              </div>
              <p className="mt-5 font-mono text-[11px] leading-5 text-neutral-500">
                abstract sentence · offsets 214–289 · split S · dataset D v2
              </p>
              <div className="mt-6 flex flex-wrap items-center gap-2 border-t border-neutral-300 pt-5">
                <span className="text-[12px] font-semibold text-neutral-500">Review:</span>
                {['Confirm', 'Correct', 'Dispute'].map((action) => (
                  <span key={action} className="rounded-full border border-neutral-300 bg-white px-3 py-1 text-[12px] font-semibold text-neutral-800">
                    {action}
                  </span>
                ))}
                <span className="text-[12px] text-neutral-500">original value always preserved</span>
              </div>
            </div>
            <figcaption className="absolute bottom-0 right-0 z-20 max-w-[250px] border border-white/20 bg-[#202020] px-5 py-4 text-sm leading-6 text-white/75 shadow-xl sm:max-w-[290px] sm:px-6">
              Corrections keep the original value in history — nothing is silently overwritten.
            </figcaption>
          </figure>
        </div>
      </section>

      <section className="relative overflow-hidden bg-neutral-950 px-6 py-24 text-center text-white sm:px-10 sm:py-32" aria-labelledby="cta-heading">
        <div aria-hidden="true" className="pointer-events-none absolute left-1/2 top-0 h-[30rem] w-[30rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-white/10 blur-3xl" />
        <div aria-hidden="true" className="pointer-events-none absolute left-1/2 top-1/2 h-[34rem] w-[34rem] -translate-x-1/2 -translate-y-1/2 rounded-full border border-white/10" />
        <div aria-hidden="true" className="pointer-events-none absolute left-1/2 top-1/2 h-[22rem] w-[22rem] -translate-x-1/2 -translate-y-1/2 rounded-full border border-white/10" />
        <div className="relative mx-auto max-w-3xl">
          <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.22em] text-white/45">
            Free to explore · No fabricated citations
          </p>
          <h2 id="cta-heading" className="mx-auto mt-5 max-w-2xl text-balance text-4xl font-semibold leading-[1.04] tracking-[-0.06em] text-white sm:text-5xl lg:text-6xl">
            Start with the question you cannot stop thinking about.
          </h2>
          <p className="mx-auto mt-5 max-w-xl text-base leading-7 text-white/65 sm:text-lg sm:leading-8">
            Save it to a project, pin the evidence, freeze a small test — then let your own measurements decide.
          </p>
          <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
            <Link href="/feed" className="inline-flex min-h-12 items-center justify-center gap-2 rounded-full bg-white px-7 text-sm font-semibold text-neutral-950 shadow-[0_18px_40px_rgba(255,255,255,0.18)] transition hover:bg-neutral-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-neutral-950">
              Browse research <span aria-hidden="true">↗</span>
            </Link>
            <Link href="/projects" className="inline-flex min-h-12 items-center justify-center rounded-full border border-white/30 bg-white/[0.06] px-7 text-sm font-semibold text-white backdrop-blur-sm transition hover:border-white/60 hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-neutral-950">
              Load the synthetic demo
            </Link>
          </div>
          <p className="mt-9 font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-white/40">
            Immutable plans · Duplicate imports rejected · Decisions never rewritten
          </p>
        </div>
      </section>
    </main>
  );
}
