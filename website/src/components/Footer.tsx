import { BlockhostMark } from './Navbar';

const COLUMNS: { title: string; links: { label: string; href: string; external?: boolean }[] }[] = [
  {
    title: 'Product',
    links: [
      { label: 'Architecture', href: '#lifecycle' },
      { label: 'Features', href: '#features' },
      { label: 'Python & WebSockets', href: '#python' },
      { label: 'Savings Calculator', href: '#calculator' },
      { label: 'Pricing Matrix', href: '#pricing' },
    ],
  },
  {
    title: 'Resources',
    links: [
      { label: 'Docs (Blockhost CLI)', href: 'https://github.com/seems/blockhost-cli', external: true },
      { label: 'Service status', href: '/status', external: false },
      { label: 'Changelog', href: 'https://github.com/seems/blockhost-cli/releases', external: true },
    ],
  },
  {
    title: 'Company',
    links: [
      { label: 'Privacy Policy', href: 'https://github.com/seems/blockhost-cli', external: true },
      { label: 'Terms of Service', href: 'https://github.com/seems/blockhost-cli', external: true },
      { label: 'Security & gVisor', href: 'https://github.com/seems/blockhost-cli', external: true },
    ],
  },
];

export default function Footer() {
  return (
    <footer className="border-t border-white/5 bg-[#07070a]">
      <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <div className="grid grid-cols-2 gap-10 md:grid-cols-4">
          <div className="col-span-2 md:col-span-1">
            <div className="flex items-center gap-2.5">
              <BlockhostMark className="h-7 w-7 brightness-125" />
              <span className="text-[15px] font-semibold tracking-tight text-white">Blockhost</span>
            </div>
            <p className="mt-4 max-w-xs text-xs sm:text-sm leading-relaxed text-zinc-500">
              A hosted developer platform for deploying web apps, with VPS and AI tooling in the same account.
            </p>
          </div>
          {COLUMNS.map((col) => (
            <div key={col.title}>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-zinc-600 font-mono">{col.title}</h4>
              <ul className="mt-4 space-y-2.5">
                {col.links.map((link) => (
                  <li key={link.label}>
                    {link.external ? (
                      <a
                        href={link.href}
                        target="_blank"
                        rel="noreferrer"
                        className="text-xs sm:text-sm text-zinc-400 transition-colors hover:text-white"
                      >
                        {link.label}
                      </a>
                    ) : (
                      <a href={link.href} className="text-xs sm:text-sm text-zinc-400 transition-colors hover:text-white">
                        {link.label}
                      </a>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <div className="mt-14 flex flex-col items-start justify-between gap-3 border-t border-white/5 pt-6 sm:flex-row sm:items-center">
          <p className="text-xs font-mono text-zinc-600">© {new Date().getFullYear()} Blockhost Inc. All rights reserved.</p>
          <div className="flex items-center gap-2 text-xs font-mono text-zinc-500">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
            </span>
            <span>Public status feed not yet available</span>
          </div>
        </div>
      </div>
    </footer>
  );
}
