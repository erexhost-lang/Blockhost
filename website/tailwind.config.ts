import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        background: '#060606',
        foreground: '#F3F3EF',
        muted: '#6E6E6A',
        vermilion: '#E63900',
        hairline: 'rgba(243, 243, 239, 0.12)',
      },
      fontFamily: {
        display: ['var(--font-display)', 'Space Grotesk', 'sans-serif'],
        serif: ['var(--font-serif)', 'Instrument Serif', 'serif'],
        mono: ['var(--font-mono)', 'JetBrains Mono', 'monospace'],
      },
      borderColor: {
        hairline: 'rgba(243, 243, 239, 0.12)',
      },
    },
  },
  plugins: [],
};
export default config;
