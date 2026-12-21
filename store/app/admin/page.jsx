import './admin.css';
import Admin from '@/components/admin/Admin';


// The owner's licence admin page, at /admin (and /admin.html, which redirects here).
// Every action is checked on the server against the ADMIN_TOKEN environment variable.
export const metadata = {
  title: 'I&I licences - admin',
  robots: { index: false, follow: false },
};

export default function AdminPage() {
  return (
    <>
      <header>I&amp;I BIM Tools · Licence admin</header>
      <Admin />
    </>
  );
}
