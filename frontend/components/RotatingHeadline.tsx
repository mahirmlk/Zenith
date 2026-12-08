'use client';

import { useEffect, useState } from 'react';
import { useReducedMotion } from 'motion/react';

const phrases = ['without the pile.', 'minus the noise.', 'with useful context.'];

export function RotatingHeadline() {
  const [index, setIndex] = useState(0);
  const reduceMotion = useReducedMotion();

  useEffect(() => {
    if (reduceMotion) return;
    const timer = window.setInterval(() => {
      setIndex((current) => (current + 1) % phrases.length);
    }, 3600);
    return () => window.clearInterval(timer);
  }, [reduceMotion]);

  return (
    <span aria-hidden="true" className="block min-h-[1.2em] font-medium text-white/85">
      <span key={phrases[index]} className={reduceMotion ? '' : 'headline-phrase-enter'}>{phrases[index]}</span>
    </span>
  );
}
