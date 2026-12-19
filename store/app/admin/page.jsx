import './admin.css';
import Admin from '@/components/admin/Admin';

// The store's fonts, as on its other pages.
const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@700&display=swap';

// The owner's licence admin page, at /admin (and /admin.html, which redirects here).
// Every action is checked on the server against the ADMIN_TOKEN environment variable.
export const metadata = {
  title: 'I&I licences - admin',
  robots: { index: false, follow: false },
};

export default function AdminPage() {
  return (
    <>
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      <header>I&amp;I BIM Tools · Licence admin</header>
      <Admin />
    </>
  );
}
