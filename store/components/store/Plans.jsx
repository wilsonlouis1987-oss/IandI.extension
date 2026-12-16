// <section> section of the store page.
export default function Plans() {
  return (
    <section style={{ display: 'flex', flexWrap: 'wrap', gap: '20px' }}>
      <div
        style={{
          flex: '1 1 360px',
          background: '#FFFFFF',
          border: '1px solid #DDE3EA',
          borderRadius: '12px',
          padding: '24px',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
          <h2 style={{ margin: '0', fontSize: '22px' }}>30-day trial</h2>
          <span style={{ fontSize: '22px', fontWeight: '700' }}>Free</span>
        </div>
        <span style={{ fontSize: '15px' }}>
          ✓ 10 tools fully free for 30 days: A02, A07, B01, B12, B15, B16, B22, C03, D09, D13
        </span>
        <span style={{ fontSize: '15px' }}>✓ Preview the other 157 tools: see the result before you buy</span>
        <span style={{ fontSize: '15px' }}>✓ No card or payment needed to start</span>
        <span style={{ fontSize: '15px' }}>
          ✓ After 30 days the 10 tools lock until you activate a licence
        </span>
      </div>
      <div
        style={{
          flex: '1 1 300px',
          background: '#0B0B0B',
          color: '#FFFFFF',
          border: '2px solid #D8AD58',
          borderRadius: '12px',
          padding: '24px',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px',
        }}
      >
        <span style={{ fontSize: '11px', fontWeight: '700', letterSpacing: '0.08em', color: '#E8C877' }}>
          MOST POPULAR
        </span>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'baseline',
            gap: '10px',
            flexWrap: 'wrap',
          }}
        >
          <h2 style={{ margin: '0', fontSize: '22px', color: '#D8AD58' }}>All Access Pro</h2>
          <span style={{ fontSize: '24px', fontWeight: '700' }}>$249</span>
        </div>
        <span style={{ fontSize: '14px', color: '#E8C877', fontWeight: '600' }}>
          Launch price $179 · India ₹19,999 (launch ₹14,999)
        </span>{' '}
        <span style={{ fontSize: '13px', color: '#CBD5E1' }}>One-time payment per Revit version</span>{' '}
        <span style={{ fontSize: '15px' }}>✓ All 167 tools unlocked</span>
        <span style={{ fontSize: '15px' }}>✓ No time limit</span>
        <span style={{ fontSize: '15px' }}>✓ Licence key emailed instantly</span>
        <span style={{ fontSize: '15px' }}>✓ Free updates for your Revit version</span>{' '}
        <a
          href="#licence"
          style={{
            marginTop: 'auto',
            textAlign: 'center',
            background: '#D8AD58',
            color: '#0B0B0B',
            textDecoration: 'none',
            padding: '12px 18px',
            borderRadius: '8px',
            fontWeight: '700',
            minHeight: '44px',
            boxSizing: 'border-box',
          }}
        >
          Buy All Access Pro
        </a>
      </div>
      <div
        style={{
          flex: '1 1 300px',
          background: '#FFFFFF',
          border: '1px solid #DDE3EA',
          borderRadius: '12px',
          padding: '24px',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px',
        }}
      >
        <span style={{ fontSize: '11px', fontWeight: '700', letterSpacing: '0.08em', color: '#166534' }}>
          EVERY REVIT VERSION
        </span>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'baseline',
            gap: '10px',
            flexWrap: 'wrap',
          }}
        >
          <h2 style={{ margin: '0', fontSize: '22px' }}>All Access Yearly</h2>
          <span style={{ fontSize: '24px', fontWeight: '700' }}>
            $149
            <span style={{ fontSize: '14px', fontWeight: '600', color: '#4A5568' }}> / year</span>
          </span>
        </div>
        <span style={{ fontSize: '14px', color: '#8A6414', fontWeight: '600' }}>
          Launch price $119 / year
        </span>{' '}
        <span style={{ fontSize: '13px', color: '#4A5568' }}>Renews yearly, cancel any time</span>{' '}
        <span style={{ fontSize: '15px' }}>✓ All 167 tools unlocked</span>{' '}
        <span style={{ fontSize: '15px' }}>✓ Every supported Revit version included</span>{' '}
        <span style={{ fontSize: '15px' }}>✓ New tools and updates as they ship</span>{' '}
        <span style={{ fontSize: '15px' }}>✓ Priority email support</span>{' '}
        <a
          href="/buy.html?sku=YEAR"
          style={{
            marginTop: 'auto',
            textAlign: 'center',
            background: '#0B0B0B',
            color: '#E8C877',
            textDecoration: 'none',
            padding: '12px 18px',
            borderRadius: '8px',
            fontWeight: '700',
            minHeight: '44px',
            boxSizing: 'border-box',
          }}
        >
          Start yearly plan
        </a>
      </div>
    </section>
  );
}
