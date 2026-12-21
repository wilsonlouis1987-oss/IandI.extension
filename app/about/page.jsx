import Approach from '@/components/home/Approach';
import Clients from '@/components/home/Clients';
import PageIntro from '@/components/home/PageIntro';
import SiteShell from '@/components/home/SiteShell';
import Studio from '@/components/home/Studio';
import Team from '@/components/home/Team';
import { pageMeta } from '@/lib/home/page-meta';

export const metadata = pageMeta({
  path: '/about',
  title: 'About us',
  description:
    'A BIM studio in Kochi, Kerala, led by founder and BIM Manager Wilson Louis: BIM management, engineering coordination and interior documentation for architects, engineers, contractors and developers.',
});

export default function AboutPage() {
  return (
    <SiteShell path="/about">
      <PageIntro kicker="About us" title="A BIM studio in Kochi, working with teams worldwide">
        We model, coordinate and document buildings and interiors for architects, engineers, contractors and
        developers in India, Qatar, Saudi Arabia, Belgium and the US.
      </PageIntro>
      <Studio />
      <Clients />
      <Approach />
      <Team />
    </SiteShell>
  );
}
