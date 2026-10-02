'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { Menu, X } from 'lucide-react';

export function BlockhostMark({ className = 'h-5 w-5' }: { className?: string }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src="/leaf-logo.svg"
      alt="Blockhost"
      className={`${className} object-contain`}
      draggable={false}
    />
  );
}

const LINKS = [
  { href: '#features', label: 'Features' },
  { href: '#python', label: 'Python' },
  { href: '#studio', label: 'AI Studio' },
  { href: '#pricing', label: 'Pricing' },
];

export default function Navbar() {
  const [open, setOpen] = useState(false);

  return (
    <nav className="sticky top-0 z-50 border-b border-zinc-900 bg-black/80 backdrop-blur-xl">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5">
          <BlockhostMark className="h-7 w-7 brightness-125" />
          <span className="text-[15px] font-semibold tracking-tight text-white">Blockhost</span>
        </Link>

        <div className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => (
            <a
              key={l.href}
              href={l.href}
              className="rounded-md px-3 py-1.5 text-sm text-zinc-400 transition-colors hover:text-white"
            >
              {l.label}
            </a>
          ))}
          <a
            href="https://github.com/seems/blockhost-cli"
            target="_blank"
            rel="noreferrer"
            className="rounded-md px-3 py-1.5 text-sm text-zinc-400 transition-colors hover:text-white"
          >
            CLI
          </a>
        </div>

        <div className="hidden items-center gap-3 md:flex">
          <a
            href="http://localhost:8000/login"
            className="rounded-md border border-zinc-800 px-3.5 py-1.5 text-sm text-zinc-200 transition-colors hover:border-zinc-600 hover:text-white"
          >
            Log In
          </a>
          <a
            href="http://localhost:8000/register"
            className="cta-glow rounded-md bg-white px-3.5 py-1.5 text-sm font-medium text-black transition-colors hover:bg-zinc-200"
          >
            Sign Up
          </a>
        </div>

        <button
          className="rounded-md p-1.5 text-zinc-400 hover:text-white md:hidden"
          onClick={() => setOpen((v) => !v)}
          aria-label="Toggle menu"
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {open && (
        <div className="border-t border-zinc-900 px-4 py-3 md:hidden">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className="block rounded-md px-3 py-2 text-sm text-zinc-300 hover:bg-zinc-900">
              {l.label}
            </a>
          ))}
          <a href="http://localhost:8000/login" className="block rounded-md px-3 py-2 text-sm text-zinc-300 hover:bg-zinc-900">
            Log In
          </a>
        </div>
      )}
    </nav>
  );
}
