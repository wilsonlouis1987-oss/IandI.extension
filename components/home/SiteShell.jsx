import { preload } from 'react-dom';
import '@/app/fonts.css';
import '@/app/home.css';
import Footer from '@/components/home/Footer';
import Header from '@/components/home/Header';
import HomeScripts from '@/components/home/HomeScripts';
import IconSprite from '@/components/home/IconSprite';

// Every website page: fonts, icons, the header (with the current page marked), the page's sections, its
// pop-ups, the footer and the page scripts. `before` is rendered first (the home page's search data).
export default function SiteShell({ path, before = null, overlays = null, children }) {
  for (const name of ['inter-latin', 'space-grotesk-latin'])
    preload(`/fonts/${name}.woff2`, { as: 'font', type: 'font/woff2', crossOrigin: 'anonymous' });
  return (
    <>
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
