import { preconnect } from 'react-dom';
import '../buy/buy.css';

const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@700&display=swap';

// Served at /refund. Linked from the FAQ, the checkout and the store footer.
export const metadata = {
  title: 'Refund and cancellation policy – I&I BIM Tools',
  description: 'When you can get a refund for an I&I BIM Tools licence, and how to ask for one.',
};

const h2 = { margin: '8px 0 0', fontSize: '17px' };
const p = { margin: 0, fontSize: '15px', lineHeight: '1.6' };
const ul = { margin: 0, paddingLeft: '20px', fontSize: '15px', lineHeight: '1.6' };

export default function RefundPage() {
  preconnect('https://fonts.googleapis.com');
  return (
    <>
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      <header>
        <a href="/">I&amp;I BIM Tools</a>
      </header>
      <main>
        <div className="card">
          <h1>Refund and cancellation policy</h1>
          <p className="small">Last updated 18 December 2026</p>
          <p style={p}>
            I&amp;I BIM Tools are downloadable software licences sold by I&amp;I BIM Engineering Consultant, Kochi.
            Please try them before you buy: the free 30-day trial runs 10 tools fully and every other tool in
            preview.
          </p>

          <h2 style={h2}>Full refund within 7 days</h2>
          <p style={p}>Within 7 days of your purchase, you get a full refund if:</p>
          <ul style={ul}>
            <li>your licence key has not been activated on any computer, or</li>
            <li>
              the tools do not work on the Revit version you bought the licence for, and our support could not
              fix it.
            </li>
          </ul>
          <p style={p}>If you paid twice for the same order by mistake, we refund the extra payment in full.</p>

          <h2 style={h2}>No refund</h2>
          <ul style={ul}>
            <li>after the licence key has been activated, apart from the case above;</li>
            <li>more than 7 days after the purchase;</li>
            <li>for the remaining time of an All Access Yearly licence.</li>
          </ul>

          <h2 style={h2}>Bought for the wrong Revit version?</h2>
          <p style={p}>
            Write to us within 7 days and we move your licence to the Revit version you need, instead of a
            refund.
          </p>

          <h2 style={h2}>Cancellation</h2>
          <p style={p}>
            Your licence key is issued as soon as the payment succeeds, so a paid order cannot be cancelled. If
            it qualifies, ask for a refund as below.
          </p>

          <h2 style={h2}>How to ask for a refund</h2>
          <p style={p}>
            Email <a href="mailto:info@i-and-i-bim.com?subject=Refund%20request">info@i-and-i-bim.com</a> from
            the address your licence was sent to, with your licence key or payment ID and the reason, or use the{' '}
            <a href="/#contact">contact form</a>.
          </p>
          <p style={p}>
            Approved refunds go back to the original payment method (card, UPI or net banking) within 5–7
            working days; your bank may take a few more days to show it. The licence key stops working when the
            refund is made.
          </p>
        </div>
      </main>
    </>
  );
}
