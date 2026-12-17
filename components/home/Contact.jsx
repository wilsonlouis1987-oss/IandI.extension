// <section> from the original index.html.
export default function Contact() {
  return (
    <section className="band contact" id="contact">
      <div className="wrap cgrid">
        <div className="cside">
          <p className="kick" style={{ margin: '0' }}>
            Contact
          </p>
          <h2>
            Let's begin with a <em>conversation.</em>
          </h2>
          <p className="lead">
            Discuss your interior, BIM requirements, shop drawings, fit-out documentation or digital delivery
            workflow with our team.
          </p>
          <div>
            <a className="phone" href="tel:+919526004440">
              <svg aria-hidden="true">
                <use href="#ic-phone" />
              </svg>
              <b>952 600 4440</b>
            </a>{' '}
            <a className="phone" href="tel:+918089660777">
              <svg aria-hidden="true">
                <use href="#ic-phone" />
              </svg>
              <b>808 966 0777</b>
            </a>{' '}
            <a className="phone" href="mailto:info@i-and-i-bim.com">
              <svg aria-hidden="true">
                <use href="#ic-mail" />
              </svg>
              <b style={{ fontSize: 'clamp(17px,4.6vw,24px)', overflowWrap: 'anywhere' }}>
                info@i-and-i-bim.com
              </b>
            </a>
          </div>
          <p className="loc">I&amp;I BIM Engineering Consultant · Kochi, Kerala</p>
          <button type="button" className="btn eqb" id="eqb" aria-haspopup="dialog" aria-controls="fm">
            Send an enquiry
          </button>
        </div>
        <div className="eqbg" id="eqbg" hidden />
        <form id="fm" noValidate aria-labelledby="eqt">
          <div className="eqh f full">
            <div>
              <h3 id="eqt">Send an enquiry</h3>
              <p>
                I&amp;I BIM Engineering Consultant · Kochi, Kerala
                <br />
                <a href="tel:+919526004440">952 600 4440</a> · <a href="tel:+918089660777">808 966 0777</a>
              </p>
            </div>
            <button type="button" className="eqx" id="eqx" aria-label="Close the enquiry form">
              Close <span aria-hidden="true">✕</span>
            </button>
          </div>
          <div className="f">
            <label htmlFor="nm">Name</label>
            <input id="nm" name="nm" autoComplete="name" required />
          </div>
          <div className="f">
            <label htmlFor="ph">Phone or email</label>
            <input id="ph" name="ph" autoComplete="email" required />
          </div>
          <div className="f">
            <label htmlFor="co">Company</label>
            <input id="co" name="co" autoComplete="organization" />
          </div>
          <div className="f">
            <label htmlFor="ty">Service</label>
            <select id="ty" name="ty">
              <option>Interior design</option>
              <option>Interior fit-out</option>
              <option>3D visualization and rendering</option>
              <option>BIM management and coordination</option>
              <option>Architectural projects</option>
              <option>Facade services</option>
              <option>Steel structural / precast</option>
              <option>MEP coordination</option>
              <option>Engineering BIM support</option>
              <option>Landscape and site support</option>
              <option>BIM automation (Revit, Dynamo, Python)</option>
              <option>Not sure yet</option>
            </select>
          </div>
          <div className="f full">
            <label htmlFor="st">Project and location</label>
            <input id="st" name="st" placeholder="Villa, office, hotel… and the city" />
          </div>
          <div className="f full">
            <label htmlFor="ms">What you need</label>
            <textarea
              id="ms"
              name="ms"
              placeholder="Drawings you have, what you need from us, and your timeline"
              required
            />
          </div>
          <div className="hp" aria-hidden="true">
            <label htmlFor="hp">Leave this empty</label>
            <input id="hp" name="website" tabIndex={-1} autoComplete="off" />
          </div>
          <div className="f full">
            <span className="err" id="er" role="alert" />
            <div className="cta">
              <button className="btn" type="submit" id="sb">
                Send enquiry
              </button>
            </div>
          </div>
          <div className="done" id="dn" aria-live="polite">
            <h3 id="dh">Your enquiry is ready</h3>
            <p id="dp" style={{ fontSize: '14px', color: 'var(--mute)' }}>
              Copy it and email it to info@i-and-i-bim.com, or call to talk it through.
            </p>
            <pre id="tx" />
            <div className="cta">
              <button className="btn fb" type="button" id="cp">
                Copy enquiry
              </button>
              <a className="btn ghost fb" href="mailto:info@i-and-i-bim.com?subject=Project%20enquiry">
                Email info@i-and-i-bim.com
              </a>
              <a className="btn ghost" href="tel:+919526004440">
                Call 952 600 4440
              </a>
            </div>
          </div>
        </form>
      </div>
    </section>
  );
}
