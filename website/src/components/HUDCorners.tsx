'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { getToken, getUser, clearAuth, User } from '@/lib/api';

export default function HUDCorners() {
  const [scrollPercent, setScrollPercent] = useState('00.0%');
  const [currentUser, setCurrentUser] = useState<User | null>(null);

  useEffect(() => {
    const token = getToken();
    const user = getUser();
    if (token && user) {
      setCurrentUser(user);
    }

    const onScroll = () => {
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      if (docHeight > 0) {
        const pct = Math.min(100, Math.max(0, (window.scrollY / docHeight) * 100));
        setScrollPercent(`${pct.toFixed(1).padStart(4, '0')}%`);
      }
    };

    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const handleLogout = () => {
    clearAuth();
    setCurrentUser(null);
    window.location.href = '/';
  };

  return (
    <div className="pointer-events-none fixed inset-0 z-50 select-none p-4 sm:p-7 flex flex-col justify-between">
      {/* Top Bar Corners */}
      <div className="flex items-start justify-between w-full">
        {/* Top-Left */}
        <div className="pointer-events-auto">
          <Link href="/" className="group block">
            <div className="hud-micro font-bold tracking-[0.14em] text-foreground flex items-center gap-2">
              <span className="inline-block w-2 h-2 bg-vermilion" />
              <span>BLOCKHOST // SYS.V4.8</span>
            </div>
            <div className="hud-micro text-muted text-[9px] mt-0.5 tracking-[0.12em]">
              AUTONOMOUS CLOUD PAAS &amp; MANAGED AI VPS
            </div>
          </Link>
        </div>

        {/* Top-Right: Easy Nav Links + Clear Login & Register */}
        <div className="pointer-events-auto text-right">
          <div className="hud-micro flex items-center justify-end gap-2 text-foreground font-semibold">
            <span className="pulse-vermilion inline-block w-2 h-2 bg-vermilion" />
            <span>SYS.STATE: 200 OK</span>
            <span className="text-muted">// 14MS EDGE</span>
          </div>

          <div className="hud-micro text-muted text-[10px] mt-1.5 tracking-[0.12em] flex items-center justify-end gap-2.5 sm:gap-4 flex-wrap">
            <Link href="/pricing" className="text-muted hover:text-foreground transition-colors">
              [ PRICING ]
            </Link>
            <Link href="/docs" className="text-muted hover:text-foreground transition-colors">
              [ DOCS ]
            </Link>
            <Link href="/status" className="text-muted hover:text-foreground transition-colors">
              [ STATUS ]
            </Link>

            <span className="h-3 w-px bg-hairline hidden sm:inline-block" />

            {currentUser ? (
              <>
                <Link
                  href="/dashboard"
                  className="text-foreground hover:text-vermilion font-bold transition-colors"
                >
                  [ CONSOLE // {currentUser.blockcoin_balance ?? 0} CREDITS ]
                </Link>
                <button
                  onClick={handleLogout}
                  className="text-muted hover:text-vermilion transition-colors"
                >
                  [ LOG OUT ]
                </button>
              </>
            ) : (
              <>
                <Link
                  href="/login"
                  className="text-foreground hover:text-vermilion font-semibold transition-colors px-2 py-1 border border-hairline hover:border-foreground"
                >
                  [ LOG IN ]
                </Link>
                <Link
                  href="/register"
                  className="text-background bg-foreground hover:bg-vermilion hover:text-foreground font-bold transition-colors px-2.5 py-1"
                >
                  [ SIGN UP FREE ]
                </Link>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Bottom Bar Corners */}
      <div className="flex items-end justify-between w-full">
        {/* Bottom-Left */}
        <div className="pointer-events-auto">
          <div className="hud-micro text-muted text-[9px] tracking-[0.14em]">
            LOC: 37.7749° N, 122.4194° W // CLUSTER SFO-01
          </div>
          <div className="hud-micro text-foreground text-[10px] tracking-[0.12em] font-medium mt-0.5">
            KERNEL: GVISOR MICROVM // BARE-METAL AMD EPYC
          </div>
        </div>

        {/* Bottom-Right */}
        <div className="pointer-events-auto text-right">
          <div className="hud-micro text-foreground font-bold text-[10px] tracking-[0.14em]">
            INDEX: [ {scrollPercent} ]
          </div>
          <div className="hud-micro text-muted text-[9px] tracking-[0.12em] mt-0.5">
            ©2026 BLOCKHOST INC. // SPEC.BRUTALIST
          </div>
        </div>
      </div>
    </div>
  );
}
