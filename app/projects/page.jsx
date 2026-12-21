import PageIntro from '@/components/home/PageIntro';
import ProjectModal from '@/components/home/ProjectModal';
import Projects from '@/components/home/Projects';
import SiteShell from '@/components/home/SiteShell';
import { pageMeta } from '@/lib/home/page-meta';

export const metadata = pageMeta({
  path: '/projects',
  title: 'Projects',
  description:
    'Towers, a hospital, a hotel, villas and public buildings modelled and coordinated in BIM, from Al Majdoul Tower and Almoosa Hospital to the Royal Conservatory of Brussels and Qatar Post Office.',
});

export default function ProjectsPage() {
  return (
    <SiteShell path="/projects" overlays={<ProjectModal />}>
      <PageIntro kicker="Projects" title="Projects we have delivered">
        Towers, a hospital, a hotel, villas and public buildings, modelled and coordinated in BIM for clients
        in India, Qatar, Saudi Arabia, Belgium and the US.
      </PageIntro>
      <Projects />
    </SiteShell>
  );
}
