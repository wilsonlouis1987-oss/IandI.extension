import PageIntro from '@/components/home/PageIntro';
import SiteShell from '@/components/home/SiteShell';
import ToolsPage, { TOOLS_FACTS as F } from '@/components/home/ToolsPage';
import { pageMeta } from '@/lib/home/page-meta';

// /store (and the old /store.html links): the I&I BIM Tools page. Buying, sign-in and licences stay on the
// store at store.i-and-i-bim.com, which the installed Revit tools check.
export const metadata = pageMeta({
  path: '/store',
  title: 'I&I BIM Tools for Revit',
  description: `${F.tools} Revit tools in ${F.groups} groups for project setup, modelling, sheets, interiors and BIM data. ${F.free} tools are free for 30 days; single tools from ${F.singleFrom} and All Access Pro for ${F.pro}.`,
});

export default function StorePage() {
  return (
    <SiteShell path="/store">
      <PageIntro kicker="I&amp;I BIM Tools" title="I&amp;I BIM Tools for Autodesk Revit">
        Our own Revit tools, from project setup and modelling to sheets, interiors and BIM data. Try {F.free}{' '}
        of them free for 30 days.
      </PageIntro>
      <ToolsPage />
    </SiteShell>
  );
}
