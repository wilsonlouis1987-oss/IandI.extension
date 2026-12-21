// The I&I BIM Tools page's prices (components/home/ToolsPage.jsx), read from the store's price list (CATALOG,
// in paise) when the website is built. The single-tool and pack cards link to the store's packs section,
// which sells both.
export const STORE = 'https://store.i-and-i-bim.com/';
export const rupees = (paise) => '₹' + (paise / 100).toLocaleString('en-IN');
export const lowest = (catalog, prefix) =>
  Math.min(
    ...Object.entries(catalog)
      .filter(([sku]) => sku.startsWith(prefix))
      .map(([, item]) => item.inr),
  );

export function toolPrices(catalog) {
  const { inr, regular } = catalog.PRO;
  return [
    {
      name: 'Single tools',
      price: `from ${rupees(lowest(catalog, 'TOOL'))}`,
      note: 'One tool, for the Revit version you choose.',
      link: 'See single tools',
    },
    {
      name: 'Tool packs',
      price: `from ${rupees(lowest(catalog, 'PACK'))}`,
      note: 'One group of tools, such as Setup or Sheets.',
      link: 'See the packs',
    },
    {
      name: 'All Access Yearly',
      price: rupees(catalog.YEAR.inr),
      note: 'Every tool and every supported Revit version, for one year.',
    },
    {
      name: 'All Access Pro',
      price: rupees(inr),
      // The launch offer: the usual price, struck through, only while the store lists one above today's.
      was: regular?.inr > inr ? rupees(regular.inr) : null,
      note: 'Every tool for your Revit version, paid once, with free updates.',
    },
  ];
}
