import LegalPage, { h2, p, ul } from '@/components/store/LegalPage';
import { CATALOG } from '@/lib/server/catalog';

// Served at /terms: the terms of sale and the licence for the tools. Linked from the footer and the checkout.
export const metadata = {
  title: 'Terms of service and licence – I&I BIM Tools',
  description: 'The terms for buying I&I BIM Tools and the licence for using them in Revit.',
};

export default function TermsPage() {
  return (
    <LegalPage title="Terms of service and licence" updated="18 December 2026">
      <p style={p}>
        These terms apply when you buy from the I&amp;I BIM Tools store or install the I&amp;I BIM Tools add-in
        for Revit (“the tools”), sold by I&amp;I BIM Engineering Consultant, Kochi, Kerala, India (“we”). By
        buying or using the tools you accept them.
      </p>

      <h2 style={h2}>Free trial</h2>
      <p style={p}>
        The free trial runs 10 tools fully for 30 days from the first run, without a licence key. The other tools
        need a licence. Each computer gets one trial.
      </p>

      <h2 style={h2}>Your licence</h2>
      <ul style={ul}>
        <li>When your payment goes through, you get a licence key for the product you chose.</li>
        <li>
          A licence is for the Revit version you bought it for. All Access Yearly covers every supported Revit
          version for one year.
        </li>
        <li>
          A single-user licence is for one person on one computer at a time. Office licences cover{' '}
          {CATALOG.OFFICE.seats} users and Enterprise licences {CATALOG.ENT.seats} users, one computer each.
        </li>
        <li>
          To move a licence to another computer, deactivate it on the old one first (Licence, then Deactivate in
          Revit). If that computer is lost or broken, contact us.
        </li>
        <li>
          One-time licences don’t expire and include free updates for their Revit version. A Yearly licence ends
          after one year and doesn’t renew by itself; you buy it again to continue.
        </li>
        <li>You may use the tools for your own and your company’s work, including paid projects.</li>
      </ul>

      <h2 style={h2}>What you may not do</h2>
      <ul style={ul}>
        <li>share your licence key, or use it on more computers than it allows;</li>
        <li>copy, sell, rent or give the tools to others;</li>
        <li>change the tools to remove or get around the licence check.</li>
      </ul>

      <h2 style={h2}>Prices and payment</h2>
      <p style={p}>
        Prices are shown on the store and charged in rupees or US dollars through Razorpay. You pay the price
        shown at checkout. I&amp;I BIM Engineering Consultant is not registered under GST, so no GST is charged.
      </p>

      <h2 style={h2}>Refunds</h2>
      <p style={p}>
        See our <a href="/refund">refund and cancellation policy</a>.
      </p>

      <h2 style={h2}>When a licence is cancelled</h2>
      <p style={p}>
        We cancel a licence key when its payment is refunded or reversed, or when these terms are broken, for
        example when a key is shared. A cancelled key stops working at the tools’ next check with our server.
      </p>

      <h2 style={h2}>What you need, and support</h2>
      <p style={p}>
        The tools run inside Autodesk Revit on Windows and need pyRevit (free). We help by email at{' '}
        <a href="mailto:info@i-and-i-bim.com">info@i-and-i-bim.com</a>. Revit and Autodesk are trademarks of
        Autodesk, Inc.; the tools are not made or supported by Autodesk.
      </p>

      <h2 style={h2}>No guarantee</h2>
      <p style={p}>
        The tools change Revit models. Keep backups and check the results before you use them in project
        deliverables. We work to keep the tools correct, but we can’t promise they are free of errors or suit
        every project.
      </p>

      <h2 style={h2}>Limit of liability</h2>
      <p style={p}>
        As far as the law allows, our total liability for any claim about the tools is limited to the amount you
        paid for the licence concerned, and we are not liable for indirect losses such as lost profit or project
        delays.
      </p>

      <h2 style={h2}>Changes, law and contact</h2>
      <p style={p}>
        When these terms change, we update this page and the date at the top; the terms you accepted still apply
        to licences already bought. These terms are governed by the laws of India, and the courts of Kochi
        (Ernakulam), Kerala have jurisdiction. Contact: I&amp;I BIM Engineering Consultant, Kochi, Kerala, India,{' '}
        <a href="mailto:info@i-and-i-bim.com">info@i-and-i-bim.com</a>, <a href="tel:+918089660777">+91 808 966 0777</a>.
      </p>
    </LegalPage>
  );
}
