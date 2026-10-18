import type { Metadata } from 'next';
import { Space_Grotesk, Instrument_Serif, JetBrains_Mono } from 'next/font/google';
import './globals.css';

const spaceGrotesk = Space_Grotesk({
  subsets: ['latin'],
  variable: '--font-display',
  display: 'swap',
});

const instrumentSerif = Instrument_Serif({
  subsets: ['latin'],
  weight: '400',
  variable: '--font-serif',
  display: 'swap',
});

const jetbrains = JetBrains_Mono({
  subsets: ['latin'],
  variable: '--font-mono',
  display: 'swap',
});

export const metadata: Metadata = {
  title: 'BLOCKHOST — OFFICE FOR AUTONOMOUS INFRASTRUCTURE',
  description:
    'Autonomous AI Cloud PaaS, Managed AI VPS, Studio & CLI. Zero-DevOps deployment, self-healing containers, and bare-metal velocity.',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`dark ${spaceGrotesk.variable} ${instrumentSerif.variable} ${jetbrains.variable}`}
    >
      <body className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono antialiased overflow-x-hidden selection:bg-[#E63900] selection:text-[#F3F3EF]">
        {children}
      </body>
    </html>
  );
}
