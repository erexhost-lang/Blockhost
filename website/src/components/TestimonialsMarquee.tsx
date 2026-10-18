'use client';

import React from 'react';

const TESTIMONIALS = [
  {
    quote:
      'We moved our FastAPI and WebSocket microservices from AWS ECS to Blockhost. Not having to configure ALBs and VPC subnets shaved two weeks off our launch.',
    author: 'Elena Rostova',
    role: 'Lead Architect',
    company: 'NeuralStream AI',
  },
  {
    quote:
      'The Auto-Sleep feature alone cut our monthly staging bill from $280 down to $52. Why does every other host bill for servers doing literally nothing?',
    author: 'Marcus Vance',
    role: 'Staff Engineer',
    company: 'Kinetix Labs',
  },
  {
    quote:
      'Finally, a modern developer platform that respects Python. Long-running Celery tasks just work without random 10-second serverless timeouts.',
    author: 'David Chen',
    role: 'Founder & CTO',
    company: 'Synthetica',
  },
  {
    quote:
      'Deploying from the Blockhost CLI (`bh deploy`) takes under 3 seconds. It feels as fast as localhost with the reliability of a global edge network.',
    author: 'Sophia Patel',
    role: 'Full Stack Developer',
    company: 'HyperFlow',
  },
];

export default function TestimonialsMarquee() {
  return (
    <section className="relative py-24 sm:py-32 dot-rule overflow-hidden">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 mb-14 text-center">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
          Loved by Engineers
        </p>
        <h2 className="mt-3 text-3xl sm:text-5xl font-bold tracking-tight text-zinc-50">
          Built for teams tired of cloud complexity.
        </h2>
      </div>

      {/* Infinite Horizontal Carousel */}
      <div className="flex gap-6 overflow-x-hidden select-none">
        <div className="flex gap-6 animate-[marquee_38s_linear_infinite] shrink-0">
          {TESTIMONIALS.concat(TESTIMONIALS).map((t, idx) => (
            <div
              key={idx}
              className="w-[380px] sm:w-[440px] shrink-0 rounded-3xl border border-white/10 bg-zinc-950/70 p-7 sm:p-8 backdrop-blur-2xl relative overflow-hidden"
            >
              <div className="pointer-events-none absolute -right-10 -top-10 h-28 w-28 rounded-full bg-emerald-500/10 blur-2xl" />

              <p className="text-sm sm:text-base leading-relaxed text-zinc-300 italic">
                &ldquo;{t.quote}&rdquo;
              </p>

              <div className="mt-6 pt-5 border-t border-white/5 flex items-center justify-between">
                <div>
                  <div className="text-sm font-semibold text-white">{t.author}</div>
                  <div className="text-xs text-zinc-500 font-mono">{t.role}</div>
                </div>
                <span className="text-xs font-mono font-medium text-emerald-400 bg-emerald-950/40 px-2.5 py-1 rounded-lg border border-emerald-500/20">
                  {t.company}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
