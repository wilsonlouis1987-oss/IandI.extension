// Root layout of the store app. Each page brings its own stylesheet and title.
export const metadata = {
  metadataBase: new URL('https://store.i-and-i-bim.com'),
  icons: { icon: '/img/logo.png' },
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
