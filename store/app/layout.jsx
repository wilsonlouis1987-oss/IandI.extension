// Root layout of the store app. Each page brings its own stylesheet and title.
import MailLinks from '@/components/MailLinks';

export const metadata = {
  metadataBase: new URL('https://store.i-and-i-bim.com'),
  // The tab and search-result icons are app/favicon.ico, app/icon.png and app/apple-icon.png.
  // Phones must not turn numbers (phone, licence keys) into call links.
  formatDetection: { telephone: false },
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        {children}
        <MailLinks />
      </body>
    </html>
  );
}
