// schema.org data for search engines (was the <script type="application/ld+json"> in index.html).
// The business, and the website as its own entry: search engines use the WebSite name for the site name
// shown in results.
const SITE = 'https://i-and-i-bim.com/';

export const STRUCTURED_DATA = {
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'ProfessionalService',
      '@id': `${SITE}#business`,
      name: 'I&I BIM Engineering Consultant',
      description:
        'BIM management, engineering coordination, interior design and fit-out documentation, shop drawings and 3D visualization.',
      address: {
        '@type': 'PostalAddress',
        addressLocality: 'Kochi',
        addressRegion: 'Kerala',
        addressCountry: 'IN',
      },
      telephone: '+91 80896 60777',
      email: 'info@i-and-i-bim.com',
      url: SITE,
      // Square, crawlable, over 112 px: what search engines show as the business's logo.
      logo: `${SITE}media/logo-square.png`,
      founder: {
        '@type': 'Person',
        name: 'Wilson Louis',
      },
      areaServed: ['India', 'Qatar', 'Saudi Arabia', 'Belgium', 'United States'],
    },
    {
      '@type': 'WebSite',
      '@id': `${SITE}#website`,
      name: 'I&I BIM Engineering Consultant',
      url: SITE,
      publisher: { '@id': `${SITE}#business` },
    },
  ],
};
