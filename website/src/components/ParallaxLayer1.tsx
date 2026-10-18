'use client';

import React, { useEffect, useState } from 'react';

export default function ParallaxLayer1() {
  const [scrollY, setScrollY] = useState(0);

  useEffect(() => {
    const handleScroll = () => {
      setScrollY(window.scrollY);
    };
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden select-none opacity-[0.06] text-[#F3F3EF]"
    >
      <div
        className="w-full flex flex-col justify-between h-full uppercase giant-display tracking-tighter"
        style={{
          transform: `translate3d(0, ${-scrollY * 0.4}px, 0)`,
          willChange: 'transform',
        }}
      >
        <div className="whitespace-nowrap -ml-4 leading-[0.8]">
          OFFICE FOR AUTONOMOUS
        </div>
        <div className="whitespace-nowrap -ml-12 leading-[0.8] text-right">
          INFRASTRUCTURE
        </div>
        <div className="whitespace-nowrap -ml-6 leading-[0.8]">
          BLOCKHOST BARE-METAL
        </div>
        <div className="whitespace-nowrap -ml-10 leading-[0.8] text-right">
          ZERO-DEVOPS MACHINE
        </div>
        <div className="whitespace-nowrap -ml-4 leading-[0.8]">
          SELF-HEALING CLOUD
        </div>
      </div>
    </div>
  );
}
