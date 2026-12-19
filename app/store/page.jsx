// /store.html: the tools store moved to its own site. This page forwards old links there.
const STORE_URL = 'https://store.i-and-i-bim.com/';
// The store's fonts, as on the home page.
const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap';

export const metadata = {
  title: 'I&I BIM Tools store',
  description: 'The I&I BIM Tools store has moved to store.i-and-i-bim.com.',
  robots: { index: false, follow: true },
  alternates: { canonical: STORE_URL },
};

export default function StoreRedirect() {
  return (
    <>
      <meta httpEquiv="refresh" content={`0; url=${STORE_URL}`} />
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      <main
        style={{
          maxWidth: '640px',
          margin: '64px auto',
          padding: '0 16px',
          font: '16px/1.6 Inter, system-ui, sans-serif',
        }}
      >
        <h1 style={{ fontSize: '24px', fontFamily: "'Space Grotesk', Inter, system-ui, sans-serif" }}>
          The I&amp;I BIM Tools store has moved
        </h1>
        <p>
          Downloads, prices and licences are now at <a href={STORE_URL}>store.i-and-i-bim.com</a>.
        </p>
      </main>
    </>
  );
}
