// <footer> from the original index.html.
export default function Footer() {
  return (
    <footer className="band">
      <div className="wrap">
        <div className="fgrid">
          <div className="fbrand">
            <img
              className="flogo"
              src="/media/logo-footer.webp"
              alt="I&amp;I BIM Engineering Consultant, Bridging Design and Construction with BIM"
              width="720"
              height="360"
              loading="lazy"
            />
            <p>
              BIM management, engineering coordination, interiors and digital construction support, from Kochi
              to the world.
            </p>
          </div>
          <div>
            <h4>Services</h4>
            <a href="#services">Interior design</a>
            <a href="#services">Interior fit-out</a>
            <a href="#services">BIM management</a>
            <a href="#services">Steel and precast</a>
            <a href="#services">Facade</a>
            <a href="#services">MEP coordination</a>
            <a href="#services">3D visualization</a>
            <a href="#automation">BIM automation</a>
          </div>
          <div>
            <h4>Work with us</h4>
            <a href="#clients">Architects</a>
            <a href="#clients">Structural engineers</a>
            <a href="#clients">MEP consultants</a>
            <a href="#clients">Contractors</a>
            <a href="#clients">Developers</a>
            <a href="#clients">Interior designers</a>
            <a href="#projects">Projects</a>
            <a href="#insights">BIM insights</a>
            <a href="#faq">FAQ</a>
          </div>
          <div>
            <h4>Contact</h4>
            <a href="tel:+919526004440">952 600 4440</a>
            <a href="tel:+918089660777">808 966 0777</a>
            <a href="mailto:info@i-and-i-bim.com">info@i-and-i-bim.com</a>
            <span>Kochi, Kerala, India</span>
            <a href="#contact">Send an enquiry</a>
          </div>
        </div>
        <small>© 2026 I&amp;I BIM Engineering Consultant · Bridging Design and Construction with BIM</small>
      </div>
    </footer>
  );
}
