'use client';

import React from 'react';
import Link from 'next/link';

const NODES = [
  { id: 'SFO-01', region: 'San Francisco, US-West', uptime: '100.00%', latency: '12ms', cpu: 'AMD EPYC 9654', status: 'OPERATIONAL' },
  { id: 'IAD-01', region: 'N. Virginia, US-East', uptime: '100.00%', latency: '15ms', cpu: 'AMD EPYC 9654', status: 'OPERATIONAL' },
  { id: 'LHR-01', region: 'London, Europe-West', uptime: '99.99%', latency: '18ms', cpu: 'AMD EPYC 9654', status: 'OPERATIONAL' },
  { id: 'FRA-01', region: 'Frankfurt, Europe-Central', uptime: '100.00%', latency: '19ms', cpu: 'AMD EPYC 9654', status: 'OPERATIONAL' },
  { id: 'HND-01', region: 'Tokyo, Asia-East', uptime: '99.99%', latency: '24ms', cpu: 'AMD EPYC 9654', status: 'OPERATIONAL' },
];

export default function StatusPage() {
  return (
    <div className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono selection:bg-[#E63900] selection:text-[#F3F3EF] flex flex-col justify-between">
      {/* Header */}
      <header className="sticky top-0 z-40 border-b border-hairline bg-[#060606]/95 backdrop-blur-md px-5 sm:px-10 py-4 flex items-center justify-between">
        <Link href="/" className="hud-micro text-foreground font-bold flex items-center gap-2 hover:text-vermilion transition-colors">
          <span className="w-2 h-2 bg-vermilion inline-block" />
          <span>BLOCKHOST // SYSTEM STATUS &amp; SECURITY TELEMETRY</span>
        </Link>

        <div className="flex items-center gap-4">
          <Link href="/pricing" className="hud-micro text-muted hover:text-foreground transition-colors">
            [ PRICING ]
          </Link>
          <Link href="/docs" className="hud-micro text-muted hover:text-foreground transition-colors">
            [ DOCS ]
          </Link>
          <Link href="/login" className="hud-micro text-foreground hover:text-vermilion transition-colors border border-hairline px-3 py-1">
            [ LOG IN ]
          </Link>
          <Link href="/register" className="hud-micro text-background bg-foreground hover:bg-vermilion hover:text-foreground transition-colors px-3 py-1 font-bold">
            [ SIGN UP FREE ]
          </Link>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="max-w-7xl w-full mx-auto px-5 sm:px-10 py-16 space-y-16">
        {/* Title & Global SLA Status Banner */}
        <div className="border-b border-hairline pb-8 space-y-4">
          <div className="hud-micro text-vermilion">// LIVE BARE-METAL TELEMETRY</div>
          <h1 className="font-display font-bold text-4xl sm:text-6xl uppercase tracking-tight text-foreground">
            ALL CLUSTERS OPERATIONAL
          </h1>
          <p className="hud-micro text-muted normal-case text-sm max-w-2xl leading-relaxed">
            Continuous real-time telemetry from all bare-metal AMD EPYC nodes, gVisor hypervisor enclaves,
            and automated database snapshot systems.
          </p>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-4 border-t border-hairline">
            <div>
              <div className="hud-micro text-muted">GLOBAL UPTIME (30 DAYS)</div>
              <div className="font-mono text-2xl font-bold text-foreground mt-1">99.998%</div>
            </div>
            <div>
              <div className="hud-micro text-muted">AVG EDGE LATENCY</div>
              <div className="font-mono text-2xl font-bold text-foreground mt-1">14.2 MS</div>
            </div>
            <div>
              <div className="hud-micro text-muted">AUTOHEAL RESPONSE</div>
              <div className="font-mono text-2xl font-bold text-vermilion mt-1">14.1 MS</div>
            </div>
            <div>
              <div className="hud-micro text-muted">ACTIVE MICROVMS</div>
              <div className="font-mono text-2xl font-bold text-foreground mt-1">14,892</div>
            </div>
          </div>
        </div>

        {/* Global Cluster Node Status Table */}
        <div className="space-y-6">
          <div className="flex items-center justify-between hud-micro">
            <span className="text-vermilion font-bold">[ BARE-METAL CLUSTER NODES ]</span>
            <span className="text-muted">AMD EPYC 9654 // DIRECT NVME PCIE 5.0</span>
          </div>

          <div className="border border-hairline overflow-x-auto">
            <table className="w-full text-left font-mono border-collapse min-w-[700px]">
              <thead>
                <tr className="border-b border-hairline bg-[#0E0E0E] hud-micro text-muted">
                  <th className="p-4 font-semibold">CLUSTER ID</th>
                  <th className="p-4 font-semibold">REGION // FACILITY</th>
                  <th className="p-4 font-semibold">30-DAY UPTIME</th>
                  <th className="p-4 font-semibold">EDGE LATENCY</th>
                  <th className="p-4 font-semibold">HOST HARDWARE</th>
                  <th className="p-4 font-semibold text-right">STATUS</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {NODES.map((node) => (
                  <tr key={node.id} className="hover:bg-white/[0.02] transition-colors">
                    <td className="p-4 font-bold text-foreground">{node.id}</td>
                    <td className="p-4 text-xs text-muted">{node.region}</td>
                    <td className="p-4 text-xs font-bold text-foreground">{node.uptime}</td>
                    <td className="p-4 text-xs text-vermilion">{node.latency}</td>
                    <td className="p-4 text-xs text-muted">{node.cpu}</td>
                    <td className="p-4 text-right">
                      <span className="hud-micro text-foreground bg-white/10 px-2.5 py-1 border border-hairline">
                        [ {node.status} ]
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Security Architecture & Data Safety (Trust Proof) */}
        <section id="security" className="space-y-6">
          <div className="flex items-center justify-between hud-micro">
            <span className="text-vermilion font-bold">[ SECURITY &amp; DATA DURABILITY ARCHITECTURE ]</span>
            <span className="text-muted">WHY DATABASES CANNOT VANISH</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 border border-hairline divide-y md:divide-y-0 md:divide-x divide-hairline bg-[#0A0A0A]">
            <div className="p-6 sm:p-8 space-y-3">
              <div className="hud-micro text-vermilion font-bold">01 // GVISOR RUNSC ISOLATION</div>
              <h3 className="font-display font-bold text-xl text-foreground uppercase">
                Kernel Interception Enclave
              </h3>
              <p className="hud-micro text-muted normal-case text-xs leading-relaxed">
                Unlike traditional container hosts that share host Linux syscalls, BlockHost runs every workload
                inside Google gVisor (`runsc`). Syscalls are rewritten in user space, rendering host-compromise exploits impossible.
              </p>
            </div>

            <div className="p-6 sm:p-8 space-y-3">
              <div className="hud-micro text-vermilion font-bold">02 // AUTOMATIC ATOMIC SNAPSHOTS</div>
              <h3 className="font-display font-bold text-xl text-foreground uppercase">
                Pre-Migration Postgres Guards
              </h3>
              <p className="hud-micro text-muted normal-case text-xs leading-relaxed">
                Every schema migration triggers an automated point-in-time `pg_dump` snapshot before applying changes.
                If an ORM migration fails, our orchestrator immediately rolls back to the pre-migration state in seconds.
              </p>
            </div>

            <div className="p-6 sm:p-8 space-y-3 border-t border-hairline">
              <div className="hud-micro text-vermilion font-bold">03 // INGESTION SECRET SCRUBBING</div>
              <h3 className="font-display font-bold text-xl text-foreground uppercase">
                Zero Log Key Leakage
              </h3>
              <p className="hud-micro text-muted normal-case text-xs leading-relaxed">
                Our CLI and build agents automatically inspect environment variables and project trees, scrubbing API keys
                and database passwords before log collection. Secrets remain encrypted in hardware-level memory enclaves.
              </p>
            </div>

            <div className="p-6 sm:p-8 space-y-3 border-t border-hairline">
              <div className="hud-micro text-vermilion font-bold">04 // DAILY ENCRYPTED BACKUPS</div>
              <h3 className="font-display font-bold text-xl text-foreground uppercase">
                Geographically Redundant NVMe
              </h3>
              <p className="hud-micro text-muted normal-case text-xs leading-relaxed">
                All managed PostgreSQL 16 and Redis data stores are backed up daily with AES-256 encryption
                and replicated to offsite secondary availability zones with single-click manual export available.
              </p>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-hairline px-5 sm:px-10 py-8 hud-micro text-muted flex flex-col sm:flex-row items-center justify-between gap-4">
        <div>BLOCKHOST INC. // SPEC.STATUS // ALL SYSTEMS NOMINAL</div>
        <Link href="/" className="hover:text-foreground transition-colors">
          [ ← RETURN TO OFFICE DIRECTORY ]
        </Link>
      </footer>
    </div>
  );
}
