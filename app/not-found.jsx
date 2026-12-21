import PageIntro from '@/components/home/PageIntro';
import SiteShell from '@/components/home/SiteShell';

export const metadata = { title: 'Page not found | I&I BIM Engineering Consultant' };

// GitHub Pages shows this page (out/404.html) for any address it does not have. An address with a slash at
// the end, such as /about/, is sent straight on to the page without it.
const SLASH =
  "if(/.\\/$/.test(location.pathname))location.replace(location.pathname.replace(/\\/+$/,'')+location.search+location.hash)";

export default function NotFound() {
  return (
    <SiteShell path="/404" before={<script dangerouslySetInnerHTML={{ __html: SLASH }} />}>
      <PageIntro kicker="Page not found" title="This page does not exist">
        The address may be mistyped, or the page has moved. The menu above lists every page.
      </PageIntro>
    </SiteShell>
  );
}
