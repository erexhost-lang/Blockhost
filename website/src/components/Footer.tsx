import { BlockhostMark } from './Navbar';

const COLUMNS: { title: string; links: { label: string; href: string; external?: boolean }[] }[] = [
  {
    title: 'Product',
    links: [
      { label: 'Features', href: '#features' },
      { label: 'Python support', href: '#python' },
      { label: 'Pricing', href: '#pricing' },
      { label: 'AI Studio', href: '#studio' },
    ],
  },
  {
    title: 'Resources',
    links: [
      { label: 'Docs (Blockhost CLI)', href: 'https://github.com/seems/blockhost-cli', external: true },
      { label: 'Status', href: '#', external: false },
      { label: 'Changelog', href: 'https://github.com/seems/blockhost-cli/releases', external: true },
    ],
  },
  {
    title: 'Company',
    links: [
      { label: 'Privacy Policy', href: 'https://github.com/seems/blockhost-cli', external: true },
      { label: 'Terms of Service', href: 'https://github.com/seems/blockhost-cli', external: true },
      { label: 'Security', href: 'https://github.com/seems/blockhost-cli', external: true },
    ],
  },
];

export default function Footer() {
  return (
    <footer className="border-t border-white/5 bg-[#0A0A0A]">
      <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="grid grid-cols-2 gap-10 md:grid-cols-4">
          <div className="col-span-2 md:col-span-1">
            <div className="flex items-center gap-2.5">
              <BlockhostMark className="h-7 w-7 brightness-125" />
              <span className="text-[15px] font-semibold tracking-tight text-white">Blockhost</span>
            </div>
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-zinc-500">
              The modern cloud platform for full-stack Python, Next.js, and Docker apps.
            </p>
          </div>
          {COLUMNS.map((col) => (
            <div key={col.title}>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-zinc-600">{col.title}</h4>
              <ul className="mt-4 space-y-2.5">
                {col.links.map((link) => (
                  <li key={link.label}>
                    {link.external ? (
                      <a
                        href={link.href}
                        target="_blank"
                        rel="noreferrer"
                        className="text-sm text-zinc-400 transition-colors hover:text-white"
                      >
                        {link.label}
                      </a>
                    ) : (
                      <a href={link.href} className="text-sm text-zinc-400 transition-colors hover:text-white">
                        {link.label}
                      </a>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <div className="mt-12 flex flex-col items-start justify-between gap-3 border-t border-white/5 pt-6 sm:flex-row sm:items-center">
          <p className="text-xs text-zinc-600">© {new Date().getFullYear()} Blockhost. All rights reserved.</p>
          <p className="text-xs text-zinc-600">
            All systems operational <span className="ml-1 inline-block h-1.5 w-1.5 rounded-full bg-zinc-300" />
          </p>
        </div>
      </div>
    </footer>
  );
}
