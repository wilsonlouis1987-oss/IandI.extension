// Root layout shared by every website page. Each page brings its own metadata; the page frame (fonts,
// header, footer, scripts) is components/home/SiteShell.jsx.
export const metadata = {
  // Relative canonical and preview addresses resolve against the site.
  metadataBase: new URL('https://i-and-i-bim.com'),
  // Phones must not turn other numbers into call links; the phone number has its own link.
  formatDetection: { telephone: false },
};

export const viewport = { themeColor: '#070605' };

// Sends an http:// visit on the site's own domain to the same address on https://, first thing on every page.
// GitHub Pages does this itself while "Enforce HTTPS" is on; this covers the times it is off (as on 21 Dec, while
// a new certificate was issued) and does nothing otherwise. The local preview (localhost) is left alone.
const TO_HTTPS =
  "if(location.protocol==='http:'&&/(^|\\.)i-and-i-bim\\.com$/.test(location.hostname))location.replace('https:'+location.href.slice(5))";

export default function RootLayout({ children }) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <head>
        <script dangerouslySetInnerHTML={{ __html: TO_HTTPS }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
