import LegalPage, { h2, p, ul } from '@/components/store/LegalPage';

// Served at /privacy. Linked from the store footer, the checkout and Google's sign-in screen.
export const metadata = {
  title: 'Privacy policy – I&I BIM Tools',
  description: 'What the I&I BIM website, store and Revit tools collect, why, and how to have it deleted.',
};

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy policy" updated="18 December 2026">
      <p style={p}>
        This policy covers the I&amp;I BIM website (i-and-i-bim.com), the I&amp;I BIM Tools store
        (store.i-and-i-bim.com) and the I&amp;I BIM Tools add-in for Revit. They are run by I&amp;I BIM
        Engineering Consultant, Kochi, Kerala, India (“we”).
      </p>

      <h2 style={h2}>What we collect, and why</h2>
      <ul style={ul}>
        <li>
          <b>When you sign in to buy</b> with Google: your name, email address and Google account ID, to create
          your account and send your licence key to that address. We never see your Google password.
        </li>
        <li>
          <b>When you buy</b>: what you bought (product, Revit version, tool), your name and company if you give
          them, and from Razorpay the payment ID, amount, currency and payment method (for example UPI or card).
          Card, UPI and bank details are handled by Razorpay; we never see or store them.
        </li>
        <li>
          <b>When you activate a licence or start the free trial</b> in Revit: a computer ID, the computer’s
          name and your Revit version. The computer ID is a one-way code made from your Windows installation. It
          shows which computers a licence is active on, and gives each computer one trial.
        </li>
        <li>
          <b>When you send an enquiry or a message</b>: what you type in the form (name, phone or email,
          company, project, message) and the page you sent it from, so that we can reply.
        </li>
      </ul>
      <p style={p}>
        The tools send nothing else from Revit: no models, files or project data. The Working Time Tracker keeps
        its records on your computer, and the I&amp;I Assistant only opens the AI website you choose.
      </p>

      <h2 style={h2}>What we don’t do</h2>
      <p style={p}>
        We don’t sell your data, show ads, or use tracking or analytics cookies. The store keeps your sign-in in
        your browser so you stay signed in; nothing else is stored there.
      </p>

      <h2 style={h2}>Who handles it for us</h2>
      <ul style={ul}>
        <li>Supabase: our database (sign-in accounts and licence records)</li>
        <li>Vercel: hosts the store; GitHub Pages: hosts the website</li>
        <li>Razorpay: takes payments</li>
        <li>Google: sign-in</li>
        <li>Resend: sends emails such as your licence key; Zoho: our company email</li>
      </ul>
      <p style={p}>Some of them store data on servers outside India.</p>

      <h2 style={h2}>How long we keep it</h2>
      <p style={p}>
        Licence and payment records are kept while your licence is in use and for as long as accounting and the
        law require. Enquiries are kept as long as needed to reply and follow up.
      </p>

      <h2 style={h2}>Your choices</h2>
      <p style={p}>
        You can ask what we hold about you, have it corrected, or have it deleted, unless the law requires us to
        keep it. Deleting your licence record also stops the licence working. Email{' '}
        <a href="mailto:info@i-and-i-bim.com?subject=Privacy%20request">info@i-and-i-bim.com</a> from the address
        you use with us.
      </p>

      <h2 style={h2}>Contact</h2>
      <p style={p}>
        For questions or complaints about your data: I&amp;I BIM Engineering Consultant, Kochi, Kerala, India.
        Email <a href="mailto:info@i-and-i-bim.com">info@i-and-i-bim.com</a>, phone <a href="tel:+918089660777">+91 808 966 0777</a>.
      </p>
      <p style={p}>When this policy changes, we update this page and the date at the top.</p>
    </LegalPage>
  );
}
