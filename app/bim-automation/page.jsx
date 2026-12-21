import Automation from '@/components/home/Automation';
import Families from '@/components/home/Families';
import PageIntro from '@/components/home/PageIntro';
import SiteShell from '@/components/home/SiteShell';
import WhyVideoOverlay from '@/components/home/WhyVideoOverlay';
import { pageMeta } from '@/lib/home/page-meta';

export const metadata = pageMeta({
  path: '/bim-automation',
  title: 'BIM automation',
  description:
    'Revit add-ins and pyRevit tools, Dynamo scripts and Python automation that take on repetitive Revit work, plus Revit families modelled with full detailing.',
});

export default function BimAutomationPage() {
  return (
    <SiteShell path="/bim-automation" overlays={<WhyVideoOverlay />}>
      <PageIntro kicker="BIM automation" title="Revit automation with Dynamo, Python and pyRevit">
        Scripts and add-ins that take on repetitive Revit work, and Revit families modelled with full
        detailing.
      </PageIntro>
      <Automation />
      <Families />
    </SiteShell>
  );
}
