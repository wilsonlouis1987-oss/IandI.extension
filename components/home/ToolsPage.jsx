import { CATALOG, TRIAL_TOOLS } from '@/store/lib/server/catalog';
import { TOOL_GROUPS, TOOLS } from '@/store/lib/store/tools';

// The I&I BIM Tools page (/store): what the Revit tools do, the ribbon, prices from the store's own price
// list (read when the website is built), and buttons that open the store, where buying and licences happen.
const STORE = 'https://store.i-and-i-bim.com/';
const rupees = (paise) => '₹' + (paise / 100).toLocaleString('en-IN');
const lowest = (prefix) =>
  Math.min(
    ...Object.entries(CATALOG)
      .filter(([sku]) => sku.startsWith(prefix))
      .map(([, item]) => item.inr),
  );

// The page's headline facts, also used for its title and description (app/store/page.jsx).
export const TOOLS_FACTS = {
  tools: TOOLS.length,
  groups: TOOL_GROUPS.length,
  free: TRIAL_TOOLS.length,
  singleFrom: rupees(lowest('TOOL')),
  pro: rupees(CATALOG.PRO.inr),
};

function StoreButtons() {
  return (
    <div className="tl-cta">
      <a className="btn" href={`${STORE}#download`}>
        Download free trial
      </a>
      <a className="btn ghost" href={`${STORE}#licence`}>
        Buy a licence
      </a>
    </div>
  );
}

export default function ToolsPage() {
  const prices = [
    {
      name: 'Single tools',
      price: `from ${rupees(lowest('TOOL'))}`,
      note: 'One tool, for the Revit version you choose.',
    },
    {
      name: 'Tool packs',
      price: `from ${rupees(lowest('PACK'))}`,
      note: 'One group of tools, such as Setup or Sheets.',
    },
    {
      name: 'All Access Yearly',
      price: rupees(CATALOG.YEAR.inr),
      note: 'Every tool and every supported Revit version, for one year.',
    },
    {
      name: 'All Access Pro',
      price: rupees(CATALOG.PRO.inr),
      was: rupees(CATALOG.PRO.regular.inr),
      note: 'Every tool for your Revit version, paid once, with free updates.',
    },
  ];
  return (
    <>
      <section className="band tl-band">
        <div className="wrap">
          <div className="tl-frame">
            <img
              src="/media/bim-tools-ribbon.png"
              alt="The I&I BIM Tools tab in Revit, with the Setup, Model, Annotate, Sheets, Interior and Issue groups"
              width="1404"
              height="114"
            />
          </div>
          <p className="tl-cap">The I&amp;I BIM Tools tab as it appears in Revit.</p>
          <StoreButtons />
        </div>
      </section>
      <section className="band tl-band">
        <div className="wrap">
          <p className="kick">What the tools do</p>
          <h2>
            {TOOLS.length} tools in {TOOL_GROUPS.length} groups
          </h2>
          <p className="lead">
            {TRIAL_TOOLS.length} tools are free for 30 days, with no licence key. Revit 2026 is tested; 2024,
            2025 and 2027 are in beta.
          </p>
          <div className="tl-grid">
            {TOOL_GROUPS.map((group) => {
              const tools = TOOLS.filter((tool) => tool.group === group.id);
              return (
                <div className="tl-card" key={group.id}>
                  <h3>
                    {group.id} · {group.name}
                  </h3>
                  <p>{tools.length} tools, such as:</p>
                  <ul>
                    {tools.slice(0, 3).map((tool) => (
                      <li key={tool.code + tool.name}>{tool.name}</li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        </div>
      </section>
      <section className="band tl-band">
        <div className="wrap">
          <p className="kick">Prices</p>
          <h2>One tool, a pack, or everything</h2>
          <div className="tl-grid">
            {prices.map((item) => (
              <div className="tl-card" key={item.name}>
                <h3>{item.name}</h3>
                <p className="tl-price">
                  {item.price}
                  {item.was && <s>{item.was}</s>}
                </p>
                <p>{item.note}</p>
              </div>
            ))}
          </div>
          <p className="tl-cap">
            Prices in Indian rupees. Office and enterprise licences, payment and your licence key are on the
            store.
          </p>
          <StoreButtons />
        </div>
      </section>
    </>
  );
}
