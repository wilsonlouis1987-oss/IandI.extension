// Download and licences, one row per Revit version (newest first), in three columns:
// the trial download, the single-user licence (All Access Pro) and the office licence.
// A version is on sale when it is in REVIT_VERSIONS (lib/server/catalog.js); the others show "Coming soon".
// Prices come from the same catalogue the checkout charges, so the page and the payment always agree.
import { CATALOG, REVIT_VERSIONS, INSTALLER, computers } from '@/lib/server/catalog';

const VERSIONS = [
  { year: '2027', tag: 'Beta' },
  { year: '2026', tag: 'Tested' },
  { year: '2025', tag: 'Beta' },
  { year: '2024', tag: 'Beta' },
  { year: '2023', tag: 'Soon' },
  { year: '2022', tag: 'Soon' },
  { year: '2021', tag: 'Soon' },
];
export const PRO_REGULAR_USD = 24900; // shown struck through next to the launch price
export const PRO_REGULAR_INR = 1999900;
const PRO = CATALOG.PRO;
const OFFICE = CATALOG.OFFICE;
const ENT = CATALOG.ENT;

export const usd = (cents) => '$' + (cents / 100).toLocaleString('en-US');
export const inr = (paise) => '₹' + (paise / 100).toLocaleString('en-IN');
const onSale = (year) => REVIT_VERSIONS.includes(year);
const buyLink = (sku, year) => `/buy?sku=${sku}&revit=${year}`;

const card = {
  flex: '1 1 340px',
  background: '#FFFFFF',
  border: '1px solid #DDE3EA',
  borderRadius: '12px',
  overflow: 'hidden',
  boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
  display: 'flex',
  flexDirection: 'column',
};
const row = {
  display: 'flex',
  flexWrap: 'wrap',
  alignItems: 'center',
  justifyContent: 'space-between',
  gap: '12px',
  padding: '14px 20px',
  borderBottom: '1px solid #EEF2F6',
  minHeight: '76px',
  boxSizing: 'border-box',
};
const tagStyle = {
  fontSize: '11px',
  fontWeight: '600',
  color: '#4A5568',
  background: '#EEF2F6',
  borderRadius: '999px',
  padding: '2px 8px',
  marginLeft: '6px',
  whiteSpace: 'nowrap',
};
const darkButton = {
  background: '#0B0B0B',
  color: '#E8C877',
  textDecoration: 'none',
  padding: '10px 14px',
  borderRadius: '6px',
  fontSize: '13px',
  fontWeight: '600',
  whiteSpace: 'nowrap',
};
const goldButton = {
  background: '#D8AD58',
  color: '#0E1A2B',
  textDecoration: 'none',
  padding: '10px 16px',
  borderRadius: '6px',
  fontSize: '13px',
  fontWeight: '700',
  whiteSpace: 'nowrap',
};
const soon = { fontSize: '13px', color: '#4A5568', whiteSpace: 'nowrap' };
const footNote = {
  margin: 'auto 0 0',
  padding: '14px 20px',
  fontSize: '13px',
  color: '#4A5568',
  lineHeight: '1.5',
};

function Column({ id, highlight, kicker, title, subtitle, children, note }) {
  return (
    <div
      id={id}
      style={
        highlight
          ? { ...card, border: '2px solid #D8AD58', boxShadow: '0 6px 18px rgba(14,26,43,0.10)' }
          : card
      }
    >
      <div
        style={{
          padding: '20px',
          textAlign: 'center',
          borderBottom: '1px solid #DDE3EA',
          background: highlight ? '#FFFBEB' : undefined,
        }}
      >
        {kicker && (
          <span style={{ fontSize: '11px', fontWeight: '700', letterSpacing: '0.08em', color: '#78350F' }}>
            {kicker}
          </span>
        )}
        <h2 style={{ margin: kicker ? '2px 0 0' : '0', fontSize: '22px' }}>{title}</h2>
        <p style={{ margin: '4px 0 0', fontSize: '14px', color: '#4A5568' }}>{subtitle}</p>
      </div>
      {children}
      <p style={footNote}>{note}</p>
    </div>
  );
}

function Version({ label, v, children }) {
  return (
    <div style={row}>
      <span style={{ fontSize: '15px' }}>
        {label}
        <br />
        <span style={{ whiteSpace: 'nowrap' }}>
          <b>Revit {v.year}</b>
          <span style={tagStyle}>{v.tag}</span>
        </span>
      </span>
      {onSale(v.year) ? (
        <span style={{ display: 'flex', alignItems: 'center', gap: '12px', marginLeft: 'auto' }}>
          {children}
        </span>
      ) : (
        <span style={soon}>Coming soon</span>
      )}
    </div>
  );
}

function Price({ main, was, india, indiaWas }) {
  return (
    <span style={{ textAlign: 'right', lineHeight: '1.25', whiteSpace: 'nowrap' }}>
      {was && <s style={{ fontSize: '12px', color: '#4A5568', marginRight: '4px' }}>{was}</s>}
      <b style={{ fontSize: '16px' }}>{main}</b>
      <br />
      {indiaWas && <s style={{ fontSize: '12px', color: '#4A5568', marginRight: '4px' }}>{indiaWas}</s>}
      <span style={{ fontSize: '12px', color: '#8A6414', fontWeight: '600' }}>{india} in India</span>
    </span>
  );
}

export default function Download() {
  return (
    <section id="download" style={{ display: 'flex', flexWrap: 'wrap', gap: '20px', alignItems: 'stretch' }}>
      <Column
        title="Download"
        subtitle="30-day trial: 10 tools free, others preview-only"
        note={
          <>
            One installer for all versions. It adds the I&amp;I BIM Tools tab to Revit (needs the free
            pyRevit, which the installer checks for).
          </>
        }
      >
        {VERSIONS.map((v) => (
          <Version key={v.year} label="I&I BIM Tools for" v={v}>
            <a href={INSTALLER} style={darkButton}>
              Download installer
            </a>
          </Version>
        ))}
      </Column>

      <Column
        id="licence"
        highlight
        kicker="MOST POPULAR"
        title="All Access Pro · Single User"
        subtitle={`One user, on ${computers(PRO.seats)}`}
        note="One-time payment for the Revit version you buy, with free updates for that version. Launch price for the first 3 months. Buy Now opens the secure Razorpay checkout; your key arrives by email."
      >
        {VERSIONS.map((v) => (
          <Version key={v.year} label="Licence for" v={v}>
            <Price
              main={usd(PRO.usd)}
              was={usd(PRO_REGULAR_USD)}
              india={inr(PRO.inr)}
              indiaWas={inr(PRO_REGULAR_INR)}
            />
            <a href={buyLink('PRO', v.year)} style={goldButton}>
              Buy Now
            </a>
          </Version>
        ))}
      </Column>

      <Column
        title="Office Licence"
        subtitle={`Up to ${OFFICE.seats} users, one computer each, ${usd(OFFICE.usd)} per Revit version`}
        note={
          <>
            Bigger team? Enterprise, up to {ENT.seats} users: {usd(ENT.usd)} ({inr(ENT.inr)}) per Revit
            version, <a href="/buy?sku=ENT">buy online</a>. More users, invoices or purchase orders:{' '}
            <a href="#contact">send us a message</a>.
          </>
        }
      >
        {VERSIONS.map((v) => (
          <Version key={v.year} label="Licence for" v={v}>
            <Price main={usd(OFFICE.usd)} india={inr(OFFICE.inr)} />
            <a href={buyLink('OFFICE', v.year)} style={goldButton}>
              Buy Now
            </a>
          </Version>
        ))}
      </Column>
    </section>
  );
}
