'use client';

import React from 'react';
import SmoothScrollProvider from '@/components/SmoothScrollProvider';
import HUDCorners from '@/components/HUDCorners';
import ParallaxLayer1 from '@/components/ParallaxLayer1';
import MonolithCanvas from '@/components/MonolithCanvas';
import Viewport01Hero from '@/components/Viewport01Hero';
import Viewport02Manifesto from '@/components/Viewport02Manifesto';
import Viewport03Loop from '@/components/Viewport03Loop';
import Viewport04Pricing from '@/components/Viewport04Pricing';
import BrutalistFooter from '@/components/BrutalistFooter';

export default function HomePage() {
  return (
    <SmoothScrollProvider>
      <div className="relative min-h-screen bg-[#060606] text-[#F3F3EF] selection:bg-[#E63900] selection:text-[#F3F3EF] overflow-x-hidden">
        {/* ============================================================== */}
        {/* LAYER 4 (Z-INDEX 50): TECHNICAL MICRO-COPY HUD IN 4 CORNERS    */}
        {/* ============================================================== */}
        <HUDCorners />

        {/* ============================================================== */}
        {/* LAYER 1 (Z-INDEX 1): MASSIVE EDGE-TO-EDGE PARALLAX TYPOGRAPHY  */}
        {/* ============================================================== */}
        <ParallaxLayer1 />

        {/* ============================================================== */}
        {/* LAYER 2 (Z-INDEX 10, POINTER-EVENTS NONE): 3D OBSIDIAN MONOLITH */}
        {/* ============================================================== */}
        <MonolithCanvas />

        {/* ============================================================== */}
        {/* LAYER 3 (Z-INDEX 20): EDITORIAL FOREGROUND CONTENT             */}
        {/* ============================================================== */}
        <main className="relative z-20 w-full">
          {/* SECTION 01: HERO MONOLITH & OPEN STUDIO / CLI ACTIONS */}
          <Viewport01Hero />

          {/* SECTION 02: THE MANIFESTO & 3-COLUMN CONTRAST STRIP */}
          <Viewport02Manifesto />

          {/* SECTION 03 & 04: 3-PILLAR ECOSYSTEM & 2x2 HARDWARE SPECS GRID */}
          <Viewport03Loop />

          {/* SECTION 05: DUAL-TRACK ARCHITECTURAL PRICING (USD / INR) */}
          <Viewport04Pricing />

          {/* SECTION 06: BRUTALIST ARCHITECTURAL FOOTER */}
          <BrutalistFooter />
        </main>
      </div>
    </SmoothScrollProvider>
  );
}
