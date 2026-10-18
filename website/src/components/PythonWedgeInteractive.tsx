'use client';

import React, { useState, useEffect } from 'react';
import { Terminal, Zap, Shield, Play, Pause, AlertTriangle, CheckCircle2, Copy, Check } from 'lucide-react';
import { sounds } from '@/lib/audio';

const WS_CODE = `from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import asyncio

app = FastAPI(title="Blockhost Real-Time Cloud")

@app.websocket("/ws/stream")
async def websocket_stream(socket: WebSocket):
    await socket.accept()
    counter = 0
    try:
        while True:
            # Blockhost containers never timeout after 10s or 60s
            await asyncio.sleep(1.0)
            counter += 1
            await socket.send_json({
                "packet": counter,
                "status": "persistent_active",
                "timeout_risk": "0.00%"
            })
    except WebSocketDisconnect:
        pass`;

export default function PythonWedgeInteractive() {
  const [streaming, setStreaming] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [packets, setPackets] = useState<{ id: number; time: string; text: string }[]>([]);
  const [codeCopied, setCodeCopied] = useState(false);

  useEffect(() => {
    let interval: NodeJS.Timeout;
    if (streaming) {
      interval = setInterval(() => {
        setSeconds((prev) => {
          const next = prev + 1;
          const now = new Date().toTimeString().split(' ')[0];
          setPackets((p) => [
            {
              id: next,
              time: now,
              text: `packet #${next} · latency: ${11 + Math.floor(Math.random() * 8)}ms · state: persistent`,
            },
            ...p.slice(0, 5),
          ]);
          sounds.playClick(900, 0.02);
          return next;
        });
      }, 1000);
    }
    return () => clearInterval(interval);
  }, [streaming]);

  const toggleStream = () => {
    if (!streaming) {
      setSeconds(0);
      setPackets([]);
      sounds.playWhoosh();
    }
    setStreaming(!streaming);
  };

  const copyCode = () => {
    navigator.clipboard.writeText(WS_CODE);
    setCodeCopied(true);
    sounds.playChime();
    setTimeout(() => setCodeCopied(false), 2000);
  };

  return (
    <section id="python" className="relative py-24 sm:py-32 dot-rule overflow-hidden">
      {/* Background ambient lighting */}
      <div className="pointer-events-none absolute left-1/3 top-1/4 h-[450px] w-[600px] rounded-full bg-emerald-500/[0.04] blur-[140px]" />

      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="grid items-center gap-14 lg:grid-cols-12">
          {/* Left Column: Narrative */}
          <div className="lg:col-span-5 space-y-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 font-mono text-xs text-emerald-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              The Python & Docker Advantage
            </div>

            <h2 className="text-3xl sm:text-5xl font-bold tracking-tight text-zinc-50 leading-[1.05]">
              Built for real Python workloads. <br />
              <span className="text-emerald-400">Not just static HTML.</span>
            </h2>

            <p className="text-base leading-relaxed text-zinc-400">
              Vercel and Netlify were built for frontend JavaScript. But the moment you run long-running Python
              processes, WebSocket subscriptions, Celery queues, or heavy AI models, serverless throws a 10-second timeout error.
            </p>

            <p className="text-base leading-relaxed text-zinc-400">
              Blockhost runs <strong className="text-white font-semibold">real isolated Docker containers</strong>.
              No 10-second execution caps. No cold starts. No arbitrary payload restrictions.
            </p>

            {/* Feature Pills */}
            <div className="flex flex-wrap gap-2 pt-2">
              {[
                'Persistent WebSockets',
                'Celery & Redis Queues',
                'FastAPI & Uvicorn',
                'PyTorch & Transformers',
                'Zero Serverless Timeouts',
              ].map((pill) => (
                <span
                  key={pill}
                  className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 font-mono text-xs text-zinc-300 flex items-center gap-1.5"
                >
                  <span className="text-emerald-400">✓</span> {pill}
                </span>
              ))}
            </div>
          </div>

          {/* Right Column: Interactive WebSocket & Code Dual Panel */}
          <div className="lg:col-span-7 space-y-4">
            {/* Live Interactive WebSocket Battle Simulation */}
            <div className="overflow-hidden rounded-2xl border border-white/10 bg-zinc-950/90 shadow-2xl backdrop-blur-xl">
              <div className="flex items-center justify-between border-b border-white/5 bg-white/[0.03] px-4 py-3 sm:px-5">
                <div className="flex items-center gap-2 font-mono text-xs text-zinc-400">
                  <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                  <span>Interactive WebSocket Simulator</span>
                </div>

                <button
                  onClick={toggleStream}
                  className={`flex items-center gap-1.5 rounded-lg px-3 py-1 text-xs font-mono font-medium transition-all ${
                    streaming
                      ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30'
                      : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-500/30'
                  }`}
                >
                  {streaming ? (
                    <>
                      <Pause className="h-3 w-3" /> Pause Stream
                    </>
                  ) : (
                    <>
                      <Play className="h-3 w-3" /> Test Persistent Stream
                    </>
                  )}
                </button>
              </div>

              {/* Side by side comparison stats */}
              <div className="grid grid-cols-2 divide-x divide-white/10 border-b border-white/5 bg-black/40 p-4 font-mono text-xs">
                <div>
                  <div className="text-zinc-500 text-[11px]">BLOCKHOST CONTAINER</div>
                  <div className="mt-1 flex items-center gap-1.5 font-bold text-emerald-400">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>{seconds}s Active · 0 Drop</span>
                  </div>
                </div>

                <div className="pl-4">
                  <div className="text-zinc-500 text-[11px]">STANDARD SERVERLESS</div>
                  <div className="mt-1 flex items-center gap-1.5 font-bold text-rose-400">
                    {seconds >= 10 ? (
                      <>
                        <AlertTriangle className="h-4 w-4" />
                        <span>504 TIMEOUT (at 10s)</span>
                      </>
                    ) : (
                      <span className="text-zinc-400">Times out at 10s ({Math.max(0, 10 - seconds)}s left)</span>
                    )}
                  </div>
                </div>
              </div>

              {/* Console log output */}
              <div className="min-h-[140px] p-4 font-mono text-xs space-y-1.5 bg-[#09090d]">
                {packets.length === 0 ? (
                  <div className="text-zinc-600 flex items-center gap-2 py-4 justify-center">
                    Click &ldquo;Test Persistent Stream&rdquo; to simulate live real-time packets.
                  </div>
                ) : (
                  packets.map((p) => (
                    <div key={p.id} className="flex items-center justify-between text-zinc-300">
                      <span className="text-zinc-500">[{p.time}]</span>
                      <span className="text-emerald-300">{p.text}</span>
                      <span className="text-[10px] text-zinc-600">gVisor</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Python Code Panel */}
            <div className="overflow-hidden rounded-2xl border border-white/10 bg-zinc-950/90 shadow-2xl backdrop-blur-xl">
              <div className="flex items-center justify-between border-b border-white/5 bg-white/[0.03] px-4 py-2.5">
                <span className="font-mono text-xs text-zinc-400">main.py (FastAPI Persistent Stream)</span>
                <button
                  onClick={copyCode}
                  className="flex items-center gap-1.5 rounded-md border border-white/10 bg-white/5 px-2 py-1 text-xs text-zinc-400 hover:text-white transition-colors"
                >
                  {codeCopied ? (
                    <>
                      <Check className="h-3 w-3 text-emerald-400" />
                      <span className="text-emerald-400">Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3" />
                      <span>Copy</span>
                    </>
                  )}
                </button>
              </div>

              <pre className="overflow-x-auto p-4 sm:p-5 font-mono text-[12px] sm:text-[13px] leading-relaxed text-zinc-300">
                <code>{WS_CODE}</code>
              </pre>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
