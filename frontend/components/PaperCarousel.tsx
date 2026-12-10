'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { fetchFeed } from '@/lib/api';
import { supabase } from '@/lib/supabase';
import type { Paper } from '@/types';

const FEATURED_PAPERS: Paper[] = [
  {
    id: 'arxiv:1706.03762',
    title: 'Attention Is All You Need',
    abstract: 'The Transformer uses attention mechanisms alone to model dependencies between input and output, replacing recurrence with a more parallelizable architecture.',
    authors: ['Ashish Vaswani', 'Noam Shazeer', 'Niki Parmar'],
    url: 'https://arxiv.org/abs/1706.03762',
    publishedAt: '2017-06-12',
  },
  {
    id: 'arxiv:1810.04805',
    title: 'BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding',
    abstract: 'BERT pre-trains deep bidirectional representations by conditioning on both left and right context, then adapts them to a wide range of language tasks.',
    authors: ['Jacob Devlin', 'Ming-Wei Chang', 'Kenton Lee'],
    url: 'https://arxiv.org/abs/1810.04805',
    publishedAt: '2018-10-11',
  },
  {
    id: 'arxiv:2010.11929',
    title: 'An Image Is Worth 16×16 Words',
    abstract: 'Vision Transformer applies a standard Transformer directly to sequences of image patches and finds that large scale training can work without convolutional layers.',
    authors: ['Alexey Dosovitskiy', 'Lucas Beyer', 'Alexander Kolesnikov'],
    url: 'https://arxiv.org/abs/2010.11929',
    publishedAt: '2020-10-22',
  },
  {
    id: 'arxiv:2106.09685',
    title: 'LoRA: Low-Rank Adaptation of Large Language Models',
    abstract: 'LoRA freezes pretrained model weights and represents updates with low-rank matrices, reducing trainable parameters while maintaining model quality.',
    authors: ['Edward Hu', 'Yelong Shen', 'Phillip Wallis'],
    url: 'https://arxiv.org/abs/2106.09685',
    publishedAt: '2021-06-17',
  },
  {
    id: 'arxiv:2103.00020',
    title: 'Learning Transferable Visual Models From Natural Language Supervision',
    abstract: 'CLIP learns visual concepts from natural language supervision by matching images with their text descriptions across a broad collection of internet data.',
    authors: ['Alec Radford', 'Jong Wook Kim', 'Chris Hallacy'],
    url: 'https://arxiv.org/abs/2103.00020',
    publishedAt: '2021-02-26',
  },
  {
    id: 'arxiv:1512.03385',
    title: 'Deep Residual Learning for Image Recognition',
    abstract: 'Residual learning makes it possible to train substantially deeper neural networks by reformulating layers as learning residual functions.',
    authors: ['Kaiming He', 'Xiangyu Zhang', 'Shaoqing Ren'],
    url: 'https://arxiv.org/abs/1512.03385',
    publishedAt: '2015-12-10',
  },
];

function PaperTile({ paper, duplicate = false }: { paper: Paper; duplicate?: boolean }) {
  const description = (paper.summaryTldr || paper.abstract || 'Open this paper to explore its summary and related research.')
    .replace(/\s+/g, ' ')
    .trim();
  const source = paper.id.toLowerCase().startsWith('arxiv') || paper.url.toLowerCase().includes('arxiv.org')
    ? 'arXiv'
    : paper.id.toLowerCase().startsWith('hf') || paper.url.toLowerCase().includes('huggingface.co')
      ? 'Hugging Face'
      : 'Research paper';

  const year = paper.publishedAt ? new Date(paper.publishedAt).getFullYear() : null;

  return (
    <a
      href={paper.url}
      target="_blank"
      rel="noreferrer"
      aria-hidden={duplicate || undefined}
      tabIndex={duplicate ? -1 : undefined}
      className="paper-marquee-card group relative flex h-[280px] w-[min(76vw,340px)] shrink-0 flex-col overflow-hidden rounded-2xl border border-neutral-200 bg-white p-5 text-left shadow-[0_10px_36px_rgba(20,20,20,0.06)] transition-all duration-300 hover:-translate-y-1.5 hover:border-neutral-950 hover:shadow-[0_24px_50px_rgba(20,20,20,0.14)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-500 focus-visible:ring-offset-2 sm:h-[300px] sm:w-[360px] sm:p-6"
    >
          <span aria-hidden="true" className="absolute inset-x-0 top-0 h-1 origin-left scale-x-0 bg-neutral-950 transition-transform duration-300 group-hover:scale-x-100" />
          <span className="relative flex items-center justify-between gap-3">
            <span className="rounded-full bg-neutral-950 px-3 py-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-white">
              {source}
            </span>
            {year && <span className="font-mono text-[11px] font-medium text-neutral-400">{year}</span>}
          </span>

          <span className="relative mt-7 line-clamp-3 text-[18px] font-semibold leading-[1.25] tracking-[-0.035em] text-neutral-900 transition-colors group-hover:text-neutral-950 sm:text-[19px]">
            {paper.title}
          </span>
          <span className="relative mt-3 line-clamp-3 text-[13px] leading-[1.65] text-neutral-600">
            {description.length > 176 ? `${description.slice(0, 173).trimEnd()}…` : description}
          </span>

          <span className="relative mt-auto flex items-center justify-between gap-3 border-t border-neutral-200 pt-4 text-[11px] text-neutral-500">
            <span className="min-w-0 truncate">{paper.authors.slice(0, 2).join(', ')}{paper.authors.length > 2 ? ` +${paper.authors.length - 2}` : ''}</span>
            <span className="inline-flex shrink-0 items-center gap-1 font-semibold text-neutral-800 transition-transform duration-300 group-hover:translate-x-0.5">Open paper <span aria-hidden="true">↗</span></span>
          </span>
    </a>
  );
}

export function PaperCarousel() {
  const [authReady, setAuthReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    let active = true;
    supabase.auth.getSession().then(({ data }) => {
      if (active) {
        setSignedIn(Boolean(data.session?.user));
        setAuthReady(true);
      }
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, session) => {
      setSignedIn(Boolean(session?.user));
      setAuthReady(true);
    });
    return () => {
      active = false;
      listener.subscription.unsubscribe();
    };
  }, []);

  const { data: feedPapers } = useQuery({
    queryKey: ['homepage-papers'],
    queryFn: () => fetchFeed({ limit: 8, offset: 0 }),
    staleTime: 5 * 60 * 1000,
    retry: false,
    enabled: authReady && signedIn,
  });
  const papers = feedPapers?.length ? feedPapers : FEATURED_PAPERS;
  const loopPapers = papers.length >= 6
    ? papers
    : Array.from({ length: Math.ceil(6 / papers.length) }, () => papers).flat().slice(0, 6);

  return (
    <section aria-labelledby="latest-papers-heading" className="overflow-hidden border-b border-neutral-200 bg-gradient-to-b from-neutral-50 to-white py-16 sm:py-20">
      <div className="mx-auto max-w-7xl px-6 sm:px-8">
        <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 id="latest-papers-heading" className="text-3xl font-semibold tracking-[-0.055em] text-neutral-950 sm:text-4xl">Papers worth a closer look.</h2>
            <p className="mt-2 text-sm text-neutral-600">
              {feedPapers?.length ? 'Recent papers from your feed.' : 'A selection of influential research papers.'}
              <span className="text-neutral-400"> · arXiv &amp; Hugging Face</span>
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPaused((value) => !value)}
              aria-pressed={paused}
              className="inline-flex min-h-10 items-center gap-2 rounded-full border border-neutral-300 bg-white px-4 text-sm font-medium text-neutral-800 transition hover:border-neutral-950 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-500"
            >
              <span aria-hidden="true" className="font-mono text-[11px]">{paused ? '▶' : '❚❚'}</span>
              {paused ? 'Resume' : 'Pause'}
            </button>
            <Link href="/feed" className="inline-flex min-h-10 items-center gap-2 rounded-full bg-neutral-950 px-4 text-sm font-medium text-white transition hover:bg-neutral-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-500 focus-visible:ring-offset-2">
              View feed <span aria-hidden="true">↗</span>
            </Link>
          </div>
        </div>
      </div>

      <div className="paper-marquee-viewport relative w-full overflow-hidden py-5" role="region" aria-label="Featured research papers">
        <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 left-0 z-10 w-16 bg-gradient-to-r from-white to-transparent sm:w-28" />
        <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-0 z-10 w-16 bg-gradient-to-l from-white to-transparent sm:w-28" />
        <div
          className="paper-marquee-track flex w-max items-center"
          style={paused ? { animationPlayState: 'paused' } : undefined}
        >
          {[0, 1].map((copy) => (
            <div key={copy} className="flex shrink-0 gap-5 pr-5" aria-hidden={copy === 1 || undefined}>
              {loopPapers.map((paper, index) => (
                <PaperTile key={`${copy}-${paper.id}-${index}`} paper={paper} duplicate={copy === 1} />
              ))}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
