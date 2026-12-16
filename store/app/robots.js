// /robots.txt for store.i-and-i-bim.com.
export default function robots() {
  return {
    rules: { userAgent: '*', allow: '/', disallow: ['/admin', '/api/'] },
    sitemap: 'https://store.i-and-i-bim.com/sitemap.xml',
  };
}
