'use client';

import { BackgroundCubesGrid } from '@/components/ui/background-cubes-grid';

/** Branded, lightweight landing page section built on the Aceternity cube grid. */
export default function BackgroundCubesGridDemo() {
  return (
    <section aria-labelledby="zenith-cubes-heading" className="relative isolate overflow-hidden border-y border-neutral-200 bg-neutral-50">
      <BackgroundCubesGrid
        className="-z-10 opacity-65"
        cellSize={106}
        gap={0.12}
        topColor="#f7f7f7"
        leftColor="#e5e5e5"
        rightColor="#d4d4d4"
        amplitude={0.45}
        speed={1.2}
        idleRipples
        idleDelay={1.5}
        glowColor="#737373"
        glow={0.28}
      />
      <div className="pointer-events-none absolute inset-0 -z-[5] bg-gradient-to-b from-neutral-50/40 via-transparent to-neutral-50/70" aria-hidden="true" />
      <div className="relative mx-auto flex min-h-[28rem] max-w-6xl flex-col items-center justify-center px-6 py-20 text-center sm:min-h-[32rem]">
        <h2 id="zenith-cubes-heading" className="max-w-3xl text-balance text-4xl font-semibold tracking-[-0.055em] text-neutral-950 sm:text-5xl lg:text-6xl">
          See how ideas fit together.
        </h2>
        <p className="mt-5 max-w-xl text-pretty text-base leading-7 text-neutral-600 sm:text-lg sm:leading-8">
          Follow the connections between papers, build a living library, and turn a promising question into your next project.
        </p>
        <div className="mt-9 flex flex-wrap justify-center gap-3 text-xs font-medium text-neutral-700 sm:text-sm">
          <span className="border-b border-neutral-400 px-2 py-2">Discover new work</span>
          <span className="border-b border-neutral-400 px-2 py-2">Save what matters</span>
          <span className="border-b border-neutral-400 px-2 py-2">Grow your projects</span>
        </div>
      </div>
    </section>
  );
}
