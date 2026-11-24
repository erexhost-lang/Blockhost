export const metadata = {
  title: 'BlockHost Next.js Upload Test',
  description: 'Small Next.js upload smoke test for BlockHost',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, fontFamily: 'system-ui', background: '#f1f5f2', color: '#17241d' }}>
        {children}
      </body>
    </html>
  );
}
