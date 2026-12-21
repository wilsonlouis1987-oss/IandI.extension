// Root layout shared by every website page. Each page brings its own metadata; the page frame (fonts,
// header, footer, scripts) is components/home/SiteShell.jsx.
export const metadata = {
  // Relative canonical and preview addresses resolve against the site.
  metadataBase: new URL('https://i-and-i-bim.com'),
  // Phones must not turn other numbers into call links; the phone number has its own link.
  formatDetection: { telephone: false },
};

export const viewport = { themeColor: '#070605' };

export default function RootLayout({ children }) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <body>{children}</body>
    </html>
  );
}
