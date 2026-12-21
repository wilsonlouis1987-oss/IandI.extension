import Contact from '@/components/home/Contact';
import Faq from '@/components/home/Faq';
import PageIntro from '@/components/home/PageIntro';
import SiteShell from '@/components/home/SiteShell';
import { pageMeta } from '@/lib/home/page-meta';

export const metadata = pageMeta({
  path: '/contact',
  title: 'Contact us',
  description:
    'Send an enquiry about BIM, interiors, shop drawings or Revit automation: email info@i-and-i-bim.com or call 808 966 0777. I&I BIM Engineering Consultant, Kochi, Kerala.',
});

export default function ContactPage() {
  return (
    <SiteShell path="/contact">
      <PageIntro kicker="Contact us" title="Contact I&amp;I BIM Engineering Consultant">
        Tell us about your project or ask us a question. We usually reply within one working day.
      </PageIntro>
      <Contact />
      <Faq />
    </SiteShell>
  );
}
