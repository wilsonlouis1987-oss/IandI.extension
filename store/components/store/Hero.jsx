// <section> section of the store page.
export default function Hero() {
  return (
    <section
      style={{
        textAlign: 'center',
        display: 'flex',
        flexDirection: 'column',
        gap: '14px',
        alignItems: 'center',
      }}
    >
      <h1 style={{ margin: '0', fontSize: '42px', lineHeight: '1.15' }}>
        I&amp;I BIM Tools for Revit <span style={{ color: '#B07D1E' }}>Download &amp; Licensing</span>
      </h1>
      <p style={{ margin: '0', fontSize: '17px', color: '#4A5568', maxWidth: '720px', lineHeight: '1.5' }}>
        Use 10 tools fully free for 30 days and preview all the others before you buy. After the trial, a
        licence key unlocks everything. The key is emailed the moment payment succeeds.
      </p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '12px', justifyContent: 'center' }}>
        <a
          href="#download"
          style={{
            background: '#0B0B0B',
            color: '#FFFFFF',
            textDecoration: 'none',
            padding: '14px 22px',
            borderRadius: '8px',
            fontWeight: '600',
          }}
        >
          Download 30-day trial
        </a>{' '}
        <a
          href="#licence"
          style={{
            background: '#D8AD58',
            color: '#0E1A2B',
            textDecoration: 'none',
            padding: '14px 22px',
            borderRadius: '8px',
            fontWeight: '700',
          }}
        >
          Buy licence
        </a>
      </div>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: '20px',
          justifyContent: 'center',
          fontSize: '13px',
          color: '#4A5568',
        }}
      >
        <span>✓ Instant key by email</span>
        <span>✓ One-time licence or yearly plan</span>
        <span>✓ Made by BIM engineers in Kochi</span>
      </div>
    </section>
  );
}
