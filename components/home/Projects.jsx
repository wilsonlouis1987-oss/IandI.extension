import { tileHTML } from '@/lib/home/projects';
import { PROJECTS } from '@/lib/home/projects-data';

// <section> from the original index.html. The project tiles are made here when the site is built, with the same
// markup the page script uses, so they are in the page's HTML.
export default function Projects() {
  return (
    <section className="band" id="projects">
      <div className="wrap">
        <div className="head">
          <div>
            <p className="kick">Selected project experience</p>
            <h2>
              Work we have <em>delivered.</em>
            </h2>
          </div>
          <p className="lead">
            From Qatar to Kerala: civic buildings, townships, towers, hotels, healthcare, heritage,
            scan-to-BIM and residential work, modelled and coordinated by our team.
          </p>
        </div>
        <div className="pfil" role="group" aria-label="Filter projects">
          <button type="button" data-f="all" aria-pressed="true">
            All work
          </button>
          <button type="button" data-f="civic" aria-pressed="false">
            Civic
          </button>
          <button type="button" data-f="heritage" aria-pressed="false">
            Heritage
          </button>
          <button type="button" data-f="master" aria-pressed="false">
            Masterplan
          </button>
          <button type="button" data-f="struct" aria-pressed="false">
            Structural
          </button>
          <button type="button" data-f="scan" aria-pressed="false">
            Scan to BIM
          </button>
          <button type="button" data-f="res" aria-pressed="false">
            Residential
          </button>
          <button type="button" data-f="health" aria-pressed="false">
            Healthcare
          </button>
          <button type="button" data-f="high" aria-pressed="false">
            High-rise
          </button>
          <button type="button" data-f="viz" aria-pressed="false">
            Visualization
          </button>
        </div>
        <div className="c3wrap">
          <div className="c3" id="c3" aria-label="Projects, swipe or use the arrows to browse">
            <div
              className="c3t"
              id="c3t"
              dangerouslySetInnerHTML={{ __html: PROJECTS.map(tileHTML).join('') }}
            />
          </div>
          <div className="c3nav">
            <button type="button" className="c3b" id="c3prev" aria-label="Previous projects">
              ←
            </button>
            <button type="button" className="c3b" id="c3next" aria-label="Next projects">
              →
            </button>
            <span className="c3hint">Swipe to browse · tap a project for details</span>
          </div>
        </div>
        <div className="also">
          <p className="kick" style={{ margin: '0' }}>
            Also delivered
          </p>
          <div className="alsog">
            <div>
              <h3>US Villa</h3>
              <p>Architectural, interior, visualization and construction documentation · United States</p>
            </div>
            <div>
              <h3>Sidra</h3>
              <p>BIM coordination, architectural and engineering documentation across disciplines</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
