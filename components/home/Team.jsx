// <section> from the original index.html.
export default function Team() {
  return (
    <section className="band teamb" id="team">
      <div className="wrap">
        <div className="head">
          <div>
            <p className="kick">Leadership</p>
            <h2>
              Building better <em>project information.</em>
            </h2>
          </div>
          <p className="lead">
            I&amp;I BIM Engineering Consultant has been providing BIM and engineering services for more than
            two years, led by its founders.
          </p>
        </div>
        <div className="team">
          <div>
            <article className="person">
              <img
                className="av photo"
                src="/media/wilson-louis-founder-and-bim.webp"
                alt="Wilson Louis, Founder and BIM Manager"
                width="440"
                height="440"
                loading="lazy"
              />
              <div>
                <h3>Wilson Louis</h3>
                <p className="role">Founder and BIM Manager</p>
                <p>
                  15+ years of experience in BIM management, architectural and structural coordination,
                  engineering documentation, shop drawing production, BEP development, CDE workflows, BIM
                  standards, model coordination and digital construction support. Wilson leads the company's
                  technical direction and helps project teams coordinate disciplines, improve information
                  quality and deliver clearer construction documentation.
                </p>
              </div>
            </article>
            <article className="person">
              <img
                className="av photo"
                src="/media/irfana-asharaf-managing-partner.webp"
                alt="Irfana Asharaf, Managing Partner"
                width="440"
                height="440"
                loading="lazy"
              />
              <div>
                <h3>Irfana Asharaf</h3>
                <p className="role">Managing Partner · BIM Engineer · Civil Engineer</p>
                <p>
                  A civil engineer and BIM engineer with more than five years of BIM modeling experience, and
                  a former Assistant Professor at TKM Institute of Technology, Kollam. Irfana turns
                  engineering designs into coordinated, buildable BIM models, with a strong interest in
                  architecture and infrastructure, and supports model development, technical documentation,
                  coordination and project information delivery.
                </p>
              </div>
            </article>
          </div>
          <aside className="why">
            <h3>
              Why choose <em>I&amp;I</em>
            </h3>
            <ul>
              <li>15+ years of professional BIM experience through our Founder and BIM Manager</li>
              <li>More than two years of company service and project delivery</li>
              <li>Civil engineering and BIM modeling expertise</li>
              <li>Founder-led technical coordination</li>
              <li>Support across architecture, structure, facade, MEP, interiors and fit-out</li>
              <li>Clear and coordinated technical documentation</li>
              <li>Practical BIM workflows for real project requirements</li>
              <li>Focus on accuracy, coordination and reliable delivery</li>
            </ul>
            <p className="pos">Plan. Design. Coordinate. Deliver.</p>
          </aside>
        </div>
      </div>
    </section>
  );
}
