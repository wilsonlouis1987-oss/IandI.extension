import LodLadder from '@/components/home/LodLadder';
import PageIntro from '@/components/home/PageIntro';
import Services from '@/components/home/Services';
import SiteShell from '@/components/home/SiteShell';
import { pageMeta } from '@/lib/home/page-meta';

export const metadata = pageMeta({
  path: '/services',
  title: 'BIM services',
  description:
    'BIM management and coordination, interior design and fit-out drawings, steel and precast shop drawings, facade, MEP coordination, scan to BIM and 3D visualization, at every level of detail from LOD 100 to 500.',
});

export default function ServicesPage() {
  return (
    <SiteShell path="/services">
      <PageIntro kicker="Services" title="BIM, engineering and interior services">
        BIM management and coordination, interior design and fit-out drawings, steel and precast shop
        drawings, facade, MEP coordination, scan to BIM and 3D visualization.
      </PageIntro>
      <Services />
      <LodLadder />
    </SiteShell>
  );
}
