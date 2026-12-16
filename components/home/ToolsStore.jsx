// <div> from the original index.html.
export default function ToolsStore() {
  return (
    <div className="st" id="store" role="dialog" aria-modal="true" aria-labelledby="stt" hidden>
      <div className="stbg" data-stclose="" />
      <div className="stp">
        <div className="sth">
          <div>
            <p className="kick" style={{ margin: '0' }}>
              Script store
            </p>
            <h2 id="stt">
              Ready-made <em>BIM tools.</em>
            </h2>
            <p className="stl">
              <b>I&amp;I BIM Tools</b> — 10 tools are Free. The remaining tools are Pro and require an active
              licence. Choose a tool below or enquire about the Pro licence and installation.
            </p>
          </div>
          <button type="button" className="pmx" data-stclose="" aria-label="Close the store">
            Close <span aria-hidden="true">✕</span>
          </button>
        </div>
        <div className="wzo" id="wzo" hidden>
          <small>Tap the video to close</small>
        </div>
        <div
          style={{
            margin: '22px 0',
            padding: '20px',
            border: '1px solid var(--gold)',
            background: 'var(--panel)',
            display: 'grid',
            gap: '12px',
          }}
        >
          <div>
            <p className="kick" style={{ margin: '0' }}>
              I&amp;I BIM Tools · Revit
            </p>
            <h3>Free + Pro access</h3>
            <p style={{ margin: '0', color: 'var(--mute)', lineHeight: '1.6' }}>
              Free tools: A02, A07, B01, B12, B15, B16, B22, C03, D09 and D13. All other tools are planned as
              Pro features. Pro access requires activation in the Revit extension.
            </p>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px' }}>
            <a
              className="btn ghost"
              href="https://github.com/wilsonlouis1987-oss/IandI.extension/releases/latest"
              target="_blank"
              rel="noopener"
            >
              Installer releases
            </a>
            <button type="button" className="btn autob" id="iandi-pro-enquire">
              Enquire about Pro licence
            </button>
          </div>
          <p style={{ margin: '0', color: 'var(--mute)', fontSize: '13px' }}>
            Online checkout and automated key delivery are not connected yet. Use the enquiry form for Pro
            licence details. Please do not pay until the official checkout and activation process is
            confirmed.
          </p>
        </div>
        <div className="stbar">
          <div className="stf" role="group" aria-label="Filter scripts">
            <button type="button" data-sf="all" aria-pressed="true">
              All
            </button>
            <button type="button" data-sf="setup" aria-pressed="false">
              A · Setup
            </button>
            <button type="button" data-sf="model" aria-pressed="false">
              B · Modeling
            </button>
            <button type="button" data-sf="int" aria-pressed="false">
              C · Interiors
            </button>
            <button type="button" data-sf="dwg" aria-pressed="false">
              D · Drawings
            </button>
          </div>
          <label className="sqw">
            <span className="sr">Search scripts</span>
            <input
              id="sq"
              type="search"
              placeholder="Search: walls, Excel, CAD, ISO 19650…"
              autoComplete="off"
            />
          </label>
        </div>
        <div className="stg" id="stg" />
        <p className="stn">
          Each purchase includes setup help. Need something your team does every day that isn't here? We build
          custom tools too.{' '}
          <a href="#contact" data-stclose="">
            Ask for a custom script
          </a>
        </p>
      </div>
    </div>
  );
}
