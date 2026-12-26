import LoadMoreGrid from './LoadMore';

// <section> section of the store page. One row of questions shows; "Load more" shows the rest.
export default function Faq() {
  return (
    <section id="faq" style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <h2 style={{ margin: '0', fontSize: '24px' }}>Questions</h2>
      <LoadMoreGrid
        id="faq-list"
        rows={1}
        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 320px), 1fr))', gap: '12px' }}
      >
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Which Revit versions are supported?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Revit 2026 is tested. 2024, 2025 and 2027 are in beta. 2021 to 2023 are coming soon. Each Revit
            version has its own licence, except All Access Yearly, which covers every supported version.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Is the licence a subscription?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            You choose. All Access Pro is a one-time payment for the Revit version you buy, with free updates
            for that version. All Access Yearly is a one-year licence for every supported Revit version and
            all new tools; to continue, buy it again (nothing renews automatically).
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Can I use it on my laptop and office PC?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            A single-user licence works on one computer at a time. To switch, click Licence, then Deactivate in Revit on one computer, and activate the key on the other.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>I did not get my key. What now?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Check your spam folder, or look for the email with your Razorpay payment receipt. Still missing?
            Send us a message using the contact form below.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Can I move my licence to a new computer?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Yes. In Revit on the old computer, click Licence, then Deactivate, and activate the key on the new one. If the old computer is lost or broken, contact us and we free the key for you.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>What happens after the 30 days?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            The 10 free tools stop until you activate a licence key. A licence unlocks all 167 tools for the Revit
            version you bought it for.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Do I need Dynamo or pyRevit installed?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            You need pyRevit. It is free, and our tools run inside it, so install it first. Dynamo comes with
            Revit, so there is nothing more to install. See the <a href="/guide#install">install steps</a>.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>Does it need admin rights?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            No. Our installer puts the tools in your own Windows user folder. In an office, your IT team may
            still need to allow new programs.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '10px',
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
          }}
        >
          <h3 style={{ margin: '0', fontSize: '16px' }}>What is your refund policy?</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Within 7 days of purchase, you get a full refund if your key has not been activated, or if the
            tools do not work on your Revit version and our support could not fix it. Please try the free
            30-day trial first. <a href="/refund">Full refund and cancellation policy</a>
          </p>
        </div>
      </LoadMoreGrid>
    </section>
  );
}
