// schema.org data for search engines (was the <script type="application/ld+json"> in index.html).
export const STRUCTURED_DATA = {
  '@context': 'https://schema.org',
  '@type': 'ProfessionalService',
  name: 'I&I BIM Engineering Consultant',
  description:
    'BIM management, engineering coordination, interior design and fit-out documentation, shop drawings and 3D visualization.',
  address: {
    '@type': 'PostalAddress',
    addressLocality: 'Kochi',
    addressRegion: 'Kerala',
    addressCountry: 'IN',
  },
  telephone: ['+91 95260 04440', '+91 80896 60777'],
  email: 'info@i-and-i-bim.com',
  url: 'https://i-and-i-bim.com/',
  founder: {
    '@type': 'Person',
    name: 'Wilson Louis',
  },
  areaServed: ['India', 'Qatar', 'Saudi Arabia', 'Belgium', 'United States'],
};
