// Root layout shared by the home page and the store page.
// Each page brings its own stylesheet, metadata and theme colour.
// Phones must not turn the phone numbers into call links.
export const metadata = { formatDetection: { telephone: false } };

export default function RootLayout({ children }) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <body>{children}</body>
    </html>
  );
}
