import path from 'node:path';
import { fileURLToPath } from 'node:url';

// This app lives in store/ inside the website repository; build it on its own.
const root = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const nextConfig = {
  turbopack: { root },
  outputFileTracingRoot: root,
  // Old addresses from the handover site keep working (the Revit Licence button opens /buy.html).
  async redirects() {
    return [
      { source: '/index.html', destination: '/', permanent: true },
      { source: '/buy.html', destination: '/buy', permanent: true },
      { source: '/admin.html', destination: '/admin', permanent: true },
    ];
  },
  async headers() {
    return [
      {
        // No other website may show these pages inside its own (in a frame), so nobody can trick a signed-in
        // admin or buyer into clicking buttons hidden under their page. Razorpay's window inside the checkout
        // is not affected: these rules are about who frames us, not what we frame.
        source: '/:path*',
        headers: [
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Content-Security-Policy', value: "frame-ancestors 'none'" },
        ],
      },
      // Browser caching. Scripts are already kept for a year by Next.js; fonts never change under the same name.
      // Pictures are kept for a day, then checked while the kept copy shows. The installer is always checked,
      // because a new build keeps its file name.
      {
        source: '/fonts/:file*',
        headers: [{ key: 'Cache-Control', value: 'public, max-age=31536000, immutable' }],
      },
      {
        source: '/img/:file*',
        headers: [{ key: 'Cache-Control', value: 'public, max-age=86400, stale-while-revalidate=604800' }],
      },
      {
        source: '/admin',
        headers: [
          { key: 'X-Robots-Tag', value: 'noindex' },
          { key: 'Cache-Control', value: 'no-store' },
        ],
      },
    ];
  },
};

export default nextConfig;
