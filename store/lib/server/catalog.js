// Moved from netlify/functions/lib/catalog.mjs of the handover.
// Also read by the website build (components/home/ToolsPage.jsx, scripts/check-pages.mjs): keep it free of imports.
// I&I BIM Tools - what is sold and what each licence unlocks.
// Prices are in the smallest unit: paise for INR, cents for USD.
// Edit prices here only; the checkout page and the server both read this list.

export const GROUPS = 'ABCDEF';

// seats = computers the key may be activated on at the same time: one per user
// groups = tool groups unlocked; tools = single tool codes unlocked
// years = 0 for a licence that never ends, 1 for the yearly plan
// regular = the price after the launch offer, shown struck through next to the price charged (display only)
export const CATALOG = {
  PRO: {
    name: 'All Access Pro',
    groups: 'ABCDEF',
    tools: [],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 1499900,
    usd: 17900,
    regular: { inr: 1999900, usd: 24900 },
  },
  YEAR: {
    name: 'All Access Yearly',
    groups: 'ABCDEF',
    tools: [],
    seats: 1,
    years: 1,
    perVersion: false,
    inr: 999900,
    usd: 11900,
    regular: { usd: 14900 },
  },
  OFFICE: {
    name: 'Office licence (5 users)',
    groups: 'ABCDEF',
    tools: [],
    seats: 5,
    years: 0,
    perVersion: true,
    inr: 7999900,
    usd: 99900,
  },
  ENT: {
    name: 'Enterprise licence (25 users)',
    groups: 'ABCDEF',
    tools: [],
    seats: 25,
    years: 0,
    perVersion: true,
    inr: 31999900,
    usd: 399900,
  },
  PACK_A: {
    name: 'Pack A - Setup, BEP & Views',
    groups: 'A',
    tools: [],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 699900,
    usd: 8900,
  },
  PACK_B: {
    name: 'Pack B - Model Creation',
    groups: 'B',
    tools: [],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 799900,
    usd: 9900,
  },
  PACK_C: {
    name: 'Pack C - Interiors & Finishes',
    groups: 'C',
    tools: [],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 399900,
    usd: 4900,
  },
  PACK_D: {
    name: 'Pack D - Documentation & Sheets',
    groups: 'D',
    tools: [],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 699900,
    usd: 8900,
  },
  PACK_E: {
    name: 'Pack E - Export & QA',
    groups: 'E',
    tools: [],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 249900,
    usd: 2900,
  },
  PACK_F: {
    name: 'Pack F - BIM Data & Manager',
    groups: 'F',
    tools: [],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 549900,
    usd: 6900,
  },
  SUITE_BEP: {
    name: 'BEP + Project & Folder Suite',
    groups: '',
    tools: ['A00', 'A01', 'A06', 'Folder Structure'],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 549900,
    usd: 6900,
  },
  // Single tools with a price of their own. create-order refuses their codes under TOOL below.
  TOOL_BEP: {
    name: 'BEP tool (A00)',
    groups: '',
    tools: ['A00'],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 399900,
    usd: 4900,
  },
  TOOL_FOLDER: {
    name: 'Folder System',
    groups: '',
    tools: ['Folder Structure'],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 299900,
    usd: 2900,
  },
  TOOL_VIEWS: {
    name: 'View Discipline (A10)',
    groups: '',
    tools: ['A10'],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 199900,
    usd: 2200,
  },
  // Any other single tool: SKU "TOOL" plus the tool code chosen at checkout (any code in the tool list).
  TOOL: {
    name: 'Any other single tool',
    groups: '',
    tools: [],
    seats: 1,
    years: 0,
    perVersion: true,
    inr: 149900,
    usd: 1900,
  },
};

// The ten tools that are fully free during the 30-day trial.
export const TRIAL_TOOLS = ['A02', 'A07', 'B01', 'B12', 'B15', 'B16', 'B22', 'C03', 'D09', 'D13'];

export const REVIT_VERSIONS = ['2024', '2025', '2026', '2027'];

// The Revit extension installer, served by the store. Used by the Download buttons and the licence email.
export const INSTALLER = '/downloads/I_and_I_BIM_Tools_Installer_2.0.0.exe';

// 'one computer' / '5 computers', for the page, checkout and email.
export const computers = (n) => (n === 1 ? 'one computer' : n + ' computers');

export function product(sku) {
  return Object.prototype.hasOwnProperty.call(CATALOG, sku) ? CATALOG[sku] : null;
}
