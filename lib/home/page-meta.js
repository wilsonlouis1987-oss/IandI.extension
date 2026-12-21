// Title, description, canonical address and link preview for one website page.
// The address is relative: the root layout's metadataBase makes it https://i-and-i-bim.com/...
export function pageMeta({ path, title, description }) {
  const fullTitle = `${title} | I&I BIM Engineering Consultant`;
  return {
    title: fullTitle,
    description,
    alternates: { canonical: path },
    openGraph: {
      url: path,
      siteName: 'I&I BIM Engineering Consultant',
      type: 'website',
      title: fullTitle,
      description,
      images: ['/media/og-image.webp'],
    },
    twitter: { card: 'summary_large_image' },
  };
}
