import { preconnect } from 'react-dom';
import Script from 'next/script';
import './buy.css';
import Checkout from '@/components/buy/Checkout';

const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@700&display=swap';

// Served at /buy (and /buy.html, which redirects here). Buy buttons link to /buy?sku=PRO&revit=2026 etc.
export const metadata = {
  title: 'Buy I&I BIM Tools',
};

export default function BuyPage() {
  preconnect('https://fonts.googleapis.com');
  return (
    <>
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      <Script src="https://checkout.razorpay.com/v1/checkout.js" strategy="afterInteractive" />
      <header>
        <a href="/">I&amp;I BIM Tools</a>
      </header>
      <main>
        <Checkout />
      </main>
    </>
  );
}
