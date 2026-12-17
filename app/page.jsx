import { preconnect } from 'react-dom';
import './home.css';
import Approach from '@/components/home/Approach';
import Automation from '@/components/home/Automation';
import Clients from '@/components/home/Clients';
import Contact from '@/components/home/Contact';
import Families from '@/components/home/Families';
import Faq from '@/components/home/Faq';
import FloatingCall from '@/components/home/FloatingCall';
import Footer from '@/components/home/Footer';
import Header from '@/components/home/Header';
import Hero from '@/components/home/Hero';
import IconSprite from '@/components/home/IconSprite';
import Insights from '@/components/home/Insights';
import Intro from '@/components/home/Intro';
import LodLadder from '@/components/home/LodLadder';
import ProjectModal from '@/components/home/ProjectModal';
import ProjectRing from '@/components/home/ProjectRing';
import Projects from '@/components/home/Projects';
import Ribbon from '@/components/home/Ribbon';
import Services from '@/components/home/Services';
import Stats from '@/components/home/Stats';
import Studio from '@/components/home/Studio';
import Team from '@/components/home/Team';
import WhyVideoOverlay from '@/components/home/WhyVideoOverlay';
import HomeScripts from '@/components/home/HomeScripts';
import { STRUCTURED_DATA } from '@/lib/home/structured-data';

const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500&family=Cinzel:wght@500;600&family=Pinyon+Script&family=Jost:wght@300;400;500;600&display=swap';

export const metadata = {
  metadataBase: new URL('https://i-and-i-bim.com'),
  title: 'I&I BIM Engineering Consultant | BIM Services in Kochi, Kerala',
  description:
    'I&I BIM Engineering Consultant, Kochi, Kerala: BIM management and coordination, interior design and fit-out drawings, steel and precast shop drawings, facade, MEP coordination, scan to BIM and 3D visualization.',
  robots: { index: true, follow: true },
  openGraph: {
    url: 'https://i-and-i-bim.com/',
    siteName: 'I&I BIM Engineering Consultant',
    type: 'website',
    title: 'I&I BIM Engineering Consultant · Kochi, Kerala',
    description:
      'Every detail, modelled before it is built. BIM, interiors and engineering coordination for projects in India, Qatar and beyond.',
    images: ['/media/og-image.webp'],
  },
  twitter: { card: 'summary_large_image' },
};

export const viewport = { themeColor: '#070605' };

export default function HomePage() {
  preconnect('https://fonts.googleapis.com');
  preconnect('https://fonts.gstatic.com', { crossOrigin: 'anonymous' });
  return (
    <>
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(STRUCTURED_DATA) }}
      />
      <IconSprite />
      <Header />
      <main id="top">
        <Hero />
        <ProjectRing />
        <Intro />
        <Stats />
        <Ribbon />
        <Studio />
        <Clients />
        <Services />
        <LodLadder />
        <Automation />
        <Families />
        <Projects />
        <Approach />
        <Insights />
        <Faq />
        <Team />
        <Contact />
      </main>
      <WhyVideoOverlay />
      <ProjectModal />
      <Footer />
      <FloatingCall />
      <HomeScripts />
    </>
  );
}
