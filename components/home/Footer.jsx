// <footer> from the original index.html. Its links go to the pages (and their sections), so they work on every page.
export default function Footer() {
  return (
    <footer className="band">
      <div className="wrap">
        <div className="fgrid">
          <div className="fbrand">
            <picture>
              {/* The moving logo is 650 KB: phones get a still one. */}
              <source media="(max-width: 640px)" srcSet="/media/small/logo-footer.webp" />
              <img
                className="flogo"
                src="/media/logo-footer.webp"
                alt="I&amp;I BIM Engineering Consultant, Bridging Design and Construction with BIM"
                width="720"
                height="360"
                loading="lazy"
              />
            </picture>
            <p>
              BIM management, engineering coordination, interiors and digital construction support, from Kochi
              to the world.
            </p>
          </div>
          <div>
            <h4>Services</h4>
            <a href="/services#interiors">Interior design</a>
            <a href="/services#interiors">Interior fit-out</a>
            <a href="/services">BIM management</a>
            <a href="/services">Steel and precast</a>
            <a href="/services">Facade</a>
            <a href="/services">MEP coordination</a>
            <a href="/services">3D visualization</a>
            <a href="/bim-automation">BIM automation</a>
            <a href="/store">BIM Tools for Revit</a>
          </div>
          <div>
            <h4>Work with us</h4>
            <a href="/about#clients">Architects</a>
            <a href="/about#clients">Structural engineers</a>
            <a href="/about#clients">MEP consultants</a>
            <a href="/about#clients">Contractors</a>
            <a href="/about#clients">Developers</a>
            <a href="/about#clients">Interior designers</a>
            <a href="/about">About us</a>
            <a href="/projects">Projects</a>
            <a href="/#insights">BIM insights</a>
            <a href="/contact#faq">FAQ</a>
          </div>
          <div>
            <h4>Contact</h4>
            <a href="tel:+918089660777">808 966 0777</a>
            <a href="mailto:info@i-and-i-bim.com">info@i-and-i-bim.com</a>
            <span>Kochi, Kerala, India</span>
            <a href="/contact">Send an enquiry</a>
          </div>
        </div>
        <small>© 2026 I&amp;I BIM Engineering Consultant · Bridging Design and Construction with BIM</small>
      </div>
    </footer>
  );
}
