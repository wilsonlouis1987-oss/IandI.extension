// <section> section of the store page.
export default function Activation() {
  return (
    <section
      id="activate"
      style={{
        background: '#FFFFFF',
        border: '1px solid #DDE3EA',
        borderRadius: '12px',
        padding: '28px',
        display: 'flex',
        flexDirection: 'column',
        gap: '18px',
      }}
    >
      <h2 style={{ margin: '0', fontSize: '24px' }}>How buying and activation work</h2>
      <div
        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}
      >
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
            padding: '16px',
            background: '#F4F6F9',
            borderRadius: '10px',
          }}
        >
          <div
            style={{
              width: '32px',
              height: '32px',
              borderRadius: '50%',
              background: '#0B0B0B',
              color: '#D8AD58',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
            }}
          >
            1
          </div>
          <h3 style={{ margin: '0', fontSize: '17px' }}>Download and set up</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Download the installer and run it; it adds the I&amp;I BIM Tools tab to Revit. 10 tools work fully
            for 30 days, no key needed; the others need a licence.
          </p>
        </div>
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
            padding: '16px',
            background: '#F4F6F9',
            borderRadius: '10px',
          }}
        >
          <div
            style={{
              width: '32px',
              height: '32px',
              borderRadius: '50%',
              background: '#0B0B0B',
              color: '#D8AD58',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
            }}
          >
            2
          </div>
          <h3 style={{ margin: '0', fontSize: '17px' }}>Pay with Razorpay</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Click Buy Now and pay by UPI, card or net banking on the secure Razorpay checkout. International
            cards accepted.
          </p>
        </div>
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
            padding: '16px',
            background: '#F4F6F9',
            borderRadius: '10px',
          }}
        >
          <div
            style={{
              width: '32px',
              height: '32px',
              borderRadius: '50%',
              background: '#0B0B0B',
              color: '#D8AD58',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
            }}
          >
            3
          </div>
          <h3 style={{ margin: '0', fontSize: '17px' }}>Get your key by email</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Your receipt and licence key arrive automatically once payment succeeds.
          </p>
        </div>
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
            padding: '16px',
            background: '#F4F6F9',
            borderRadius: '10px',
          }}
        >
          <div
            style={{
              width: '32px',
              height: '32px',
              borderRadius: '50%',
              background: '#0B0B0B',
              color: '#D8AD58',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
            }}
          >
            4
          </div>
          <h3 style={{ margin: '0', fontSize: '17px' }}>Activate in Revit</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            I&amp;I BIM Tools tab → Licensing → paste the key. Your tools stay unlocked.
          </p>
        </div>
      </div>
    </section>
  );
}
