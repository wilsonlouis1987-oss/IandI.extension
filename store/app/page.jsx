import { preconnect } from 'react-dom';
import './store-home.css';
import Header from '@/components/store/Header';
import Hero from '@/components/store/Hero';
import RibbonPreview from '@/components/store/RibbonPreview';
import Featured from '@/components/store/Featured';
import Plans from '@/components/store/Plans';
import Offices from '@/components/store/Offices';
import ActivationNote from '@/components/store/ActivationNote';
import Download from '@/components/store/Download';
import DiscountNote from '@/components/store/DiscountNote';
import Packs from '@/components/store/Packs';
import Tools from '@/components/store/Tools';
import Activation from '@/components/store/Activation';
import Docs from '@/components/store/Docs';
import Contact from '@/components/store/Contact';
import Faq from '@/components/store/Faq';
import Footer from '@/components/store/Footer';

const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;700&display=swap';

export const metadata = {
  title: 'I&I BIM Tools for Revit – Download & Licensing',
  description:
    '167 Revit tools by I&I BIM Engineering Consultant, Kochi: model from CAD and plan images, ISO 19650 setup, sheets, dimensions, data and QA.',
};

export default function StoreHome() {
  preconnect('https://fonts.googleapis.com');
  return (
    <>
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      <div
        style={{
          fontFamily: 'Inter, system-ui, sans-serif',
          color: '#0E1A2B',
          background: '#F4F6F9',
          minHeight: '100vh',
        }}
      >
        <Header />
        <main
          style={{
            maxWidth: '1200px',
            margin: '0 auto',
            padding: '44px 24px 56px',
            display: 'flex',
            flexDirection: 'column',
            gap: '36px',
          }}
        >
          <Hero />
          <RibbonPreview />
          <Featured />
          <Plans />
          <Offices />
          <ActivationNote />
          <Download />
          <DiscountNote />
          <Packs />
          <Tools />
          <Activation />
          <Docs />
          <Contact />
          <Faq />
        </main>
        <Footer />
      </div>
    </>
  );
}
