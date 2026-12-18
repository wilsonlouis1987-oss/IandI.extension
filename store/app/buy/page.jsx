import { preconnect } from 'react-dom';
import Script from 'next/script';
import './checkout.css';
import Checkout from '@/components/buy/Checkout';
import { CATALOG, REVIT_VERSIONS, INSTALLER } from '@/lib/server/catalog';

const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@600;700&display=swap';

// Served at /buy (and /buy.html, which redirects here). Buy buttons link to /buy?sku=PRO&revit=2026 etc.
export const metadata = {
  title: 'Checkout – I&I BIM Tools',
};

// Products and the choice from the link are read here on the server, so the page opens already filled in.
export default async function BuyPage({ searchParams }) {
  preconnect('https://fonts.googleapis.com');
  const q = await searchParams;
  const one = (k) => (Array.isArray(q[k]) ? q[k][0] : q[k]) || '';
  const products = Object.entries(CATALOG).map(([sku, p]) => ({
    sku,
    name: p.name,
    groups: p.groups,
    tools: p.tools.length,
    perVersion: p.perVersion,
    years: p.years,
    seats: p.seats,
    inr: p.inr,
    usd: p.usd,
    regular: p.regular || null,
  }));
  const revits = REVIT_VERSIONS.slice().reverse();
  const initial = {
    sku: CATALOG[one('sku')] ? one('sku') : 'PRO',
    revit: revits.includes(one('revit')) ? one('revit') : revits.includes('2026') ? '2026' : revits[0],
    tool: one('tool').slice(0, 40),
    currency: one('currency') === 'USD' ? 'USD' : 'INR',
  };
  return (
    <>
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      <Script src="https://checkout.razorpay.com/v1/checkout.js" strategy="afterInteractive" />
      <Checkout products={products} revits={revits} installer={INSTALLER} initial={initial} />
    </>
  );
}
