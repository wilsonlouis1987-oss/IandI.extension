// <section> section of the store page.
export default function Docs() {
  return (
    <section id="docs" style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <h2 style={{ margin: '0', fontSize: '24px' }}>Documentation and support</h2>
      <div
        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '12px' }}
      >
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>User guide</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            How to install, try, buy, activate and use the tools, in simple English.
          </p>
          <a href="/guide" style={{ fontSize: '14px', fontWeight: '600', marginTop: 'auto' }}>
            Open the guide
          </a>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Training videos</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Short videos: install, activate and your first sheet set. [To be recorded]
          </p>
          <a href="#" style={{ fontSize: '14px', fontWeight: '600', marginTop: 'auto' }}>
            Watch (soon)
          </a>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Release notes</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            What changed in each update, by Revit version. [To be published]
          </p>
          <a href="#" style={{ fontSize: '14px', fontWeight: '600', marginTop: 'auto' }}>
            View notes (soon)
          </a>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Support</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Questions, bugs or a custom script request. We reply by email.
          </p>
          <a href="#contact" style={{ fontSize: '14px', fontWeight: '600', marginTop: 'auto' }}>
            Send us a message
          </a>
        </div>
      </div>
    </section>
  );
}
