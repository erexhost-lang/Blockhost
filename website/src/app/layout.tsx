import type { Metadata } from 'next';
import { Inter, JetBrains_Mono } from 'next/font/google';
import './globals.css';
import Cursor from '@/components/Cursor';

const inter = Inter({
  subsets: ['latin'],
  variable: '--font-inter',
  display: 'swap',
});

const jetbrains = JetBrains_Mono({
  subsets: ['latin'],
  variable: '--font-jetbrains',
  display: 'swap',
});

export const metadata: Metadata = {
  title: 'Blockhost — Deploy anything. Scale everything.',
  description:
    'The modern cloud platform for full-stack Python, Next.js, and Docker apps. Push your code, and we handle the servers, SSL, and scaling. Zero-config deploys, managed databases, containers that sleep when idle.',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`dark ${inter.variable} ${jetbrains.variable}`}>
      <body className="min-h-screen bg-[#0A0A0A] font-sans text-zinc-100 antialiased">
        <Cursor />
        {children}
      </body>
    </html>
  );
}
