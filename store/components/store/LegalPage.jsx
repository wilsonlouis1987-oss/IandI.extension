import '@/app/buy/buy.css';
import Header from '@/components/store/Header';

// The plain page used by the refund policy, privacy policy and terms: store header, one card of text.
export const h2 = { margin: '8px 0 0', fontSize: '17px' };
export const p = { margin: 0, fontSize: '15px', lineHeight: '1.6' };
export const ul = { margin: 0, paddingLeft: '20px', fontSize: '15px', lineHeight: '1.6' };

export default function LegalPage({ title, updated, children }) {
  return (
    <>
      <Header />
      <main>
        <div className="card">
          <h1>{title}</h1>
          <p className="small">Last updated {updated}</p>
          {children}
          <p className="small">
            <a href="/terms">Terms</a> · <a href="/privacy">Privacy</a> · <a href="/refund">Refunds</a> ·{' '}
            <a href="/">Store</a>
          </p>
        </div>
      </main>
    </>
  );
}
