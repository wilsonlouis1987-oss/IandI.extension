/** @type {import('next').NextConfig} */
const nextConfig = {
  // Build a fully static site into `out/` so it can be hosted on GitHub Pages
  // (custom domain i-and-i-bim.com) or any static host such as Vercel.
  output: 'export',
  // Keep `/store.html` working: the store page is exported as `out/store.html`.
  trailingSlash: false,
  images: { unoptimized: true },
};

export default nextConfig;
