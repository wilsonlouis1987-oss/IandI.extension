import { preconnect } from 'react-dom';
import '@/app/home.css';
import Footer from '@/components/home/Footer';
import Header from '@/components/home/Header';
import HomeScripts from '@/components/home/HomeScripts';
import IconSprite from '@/components/home/IconSprite';

// The store's fonts (Space Grotesk and Inter).
const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap';

// Every website page: fonts, icons, the header (with the current page marked), the page's sections, its
// pop-ups, the footer and the page scripts. `before` is rendered first (the home page's search data).
export default function SiteShell({ path, before = null, overlays = null, children }) {
  preconnect('https://fonts.googleapis.com');
  preconnect('https://fonts.gstatic.com', { crossOrigin: 'anonymous' });
  return (
    <>
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      {before}
      <IconSprite />
      <Header current={path} />
      <main id="top">{children}</main>
      {overlays}
      <Footer />
      <HomeScripts />
    </>
  );
}
