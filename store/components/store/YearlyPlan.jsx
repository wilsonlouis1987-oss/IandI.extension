// All Access Yearly: one licence for every supported Revit version, for one year. It sits under the
// by-version table because it is not tied to one Revit version. Price from lib/server/catalog.js.
import { CATALOG, computers } from '@/lib/server/catalog';

const YEAR = CATALOG.YEAR;
const YEAR_REGULAR_USD = 14900; // shown struck through next to the launch price
const usd = (cents) => '$' + (cents / 100).toLocaleString('en-US');
const inr = (paise) => '₹' + (paise / 100).toLocaleString('en-IN');

export default function YearlyPlan() {
  return (
    <section
      aria-label="Yearly licence for every Revit version"
      style={{
        background: '#FFFFFF',
        border: '1px solid #DDE3EA',
        borderRadius: '12px',
        padding: '22px 24px',
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '18px',
      }}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flex: '1 1 320px' }}>
        <span style={{ fontSize: '11px', fontWeight: '700', letterSpacing: '0.08em', color: '#166534' }}>
          EVERY REVIT VERSION
        </span>
        <h2 style={{ margin: '0', fontSize: '20px' }}>All Access Yearly</h2>
        <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
          All 167 tools on every supported Revit version for one year, on {computers(YEAR.seats)}, with
          new tools as they ship. To continue after a year, buy it again; nothing renews automatically.
        </p>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '20px', alignItems: 'center' }}>
        <span style={{ lineHeight: '1.25', textAlign: 'right' }}>
          <s style={{ fontSize: '13px', color: '#4A5568', marginRight: '4px' }}>{usd(YEAR_REGULAR_USD)}</s>
          <b style={{ fontSize: '20px' }}>{usd(YEAR.usd)}</b>
          <span style={{ fontSize: '14px', color: '#4A5568' }}> / year</span>
          <br />
          <span style={{ fontSize: '12px', color: '#8A6414', fontWeight: '600' }}>
            {inr(YEAR.inr)} / year in India
          </span>
        </span>
        <a
          href="/buy?sku=YEAR"
          style={{
            background: '#0B0B0B',
            color: '#E8C877',
            textDecoration: 'none',
            padding: '12px 18px',
            borderRadius: '8px',
            fontWeight: '700',
            minHeight: '44px',
            boxSizing: 'border-box',
            whiteSpace: 'nowrap',
          }}
        >
          Buy yearly licence
        </a>
      </div>
    </section>
  );
}
