// GET /api/catalog - products and prices for the checkout page (public, no secrets).
import { CATALOG, REVIT_VERSIONS } from '../catalog.js';
import { json } from '../core.js';

export default async () => {
  const products = Object.entries(CATALOG).map(([sku, p]) => ({
    sku,
    name: p.name,
    perVersion: p.perVersion,
    years: p.years,
    seats: p.seats,
    inr: p.inr,
    usd: p.usd,
  }));
  return json(200, { products, revit: REVIT_VERSIONS }, { 'cache-control': 'public, max-age=300' });
};
