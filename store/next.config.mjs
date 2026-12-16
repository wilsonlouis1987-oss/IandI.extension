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
