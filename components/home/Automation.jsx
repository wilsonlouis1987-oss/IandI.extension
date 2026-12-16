// <section> from the original index.html.
export default function Automation() {
  return (
    <section className="band" id="automation">
      <div className="wrap">
        <div className="head">
          <div>
            <p className="kick">BIM automation</p>
            <h2>
              Scripts that take on the <em>repetitive work.</em>
            </h2>
          </div>
          <p className="lead">
            We build custom Revit, Dynamo and Python tools that streamline BIM workflows, remove manual tasks
            and give engineers their time back for the work that needs judgement.
          </p>
        </div>
        <div className="autog">
          <div className="autoc">
            <article className="auto">
              <span className="an">01</span>
              <h3>Revit add-ins and pyRevit</h3>
              <p>
                Buttons on your own Revit toolbar for the tasks your team repeats every day, built around your
                standards.
              </p>
            </article>
            <article className="auto">
              <span className="an">02</span>
              <h3>Dynamo scripts</h3>
              <p>
                Visual scripts for placing, numbering, renaming and checking elements across a whole model in
                one run.
              </p>
            </article>
            <article className="auto">
              <span className="an">03</span>
              <h3>Python automation</h3>
              <p>
                Batch processing across many sheets and files: dimensions, tags, sheets, views, exports and
                data.
              </p>
            </article>
            <ul className="autol" aria-label="What we automate">
              <li>Automatic dimensioning</li>
              <li>Sheet and view creation</li>
              <li>CAD to BIM conversion</li>
              <li>Parameters and schedules</li>
              <li>Model QA checks</li>
              <li>Batch exports</li>
            </ul>
            <div className="autobs">
              <button type="button" className="btn autob" data-store="">
                <svg aria-hidden="true">
                  <use href="#ic-bag" />
                </svg>
                Open the script store
              </button>
              <a className="btn ghost autob" href="#contact">
                Discuss a custom tool
              </a>
            </div>
          </div>
          <figure className="code" aria-label="Example of a Revit Python script">
            <div className="cbar">
              <i />
              <i />
              <i />
              <span>auto_dimension.py</span>
            </div>
            <pre>
              <code>
                <span className="ck">{'from'}</span>
                {' pyrevit '}
                <span className="ck">{'import'}</span>
                {' revit, forms\n'}
                <span className="cc">{'# Dimension every grid on the selected sheets'}</span>
                {'\nsheets = forms.select_sheets(title='}
                <span className="cs">{'"Sheets to dimension"'}</span>
                {')\n'}
                <span className="ck">{'with'}</span>
                {' revit.Transaction('}
                <span className="cs">{'"Auto dimensions"'}</span>
                {'):\n    '}
                <span className="ck">{'for'}</span>
                {' sheet '}
                <span className="ck">{'in'}</span>
                {' sheets:\n        '}
                <span className="ck">{'for'}</span>
                {' view '}
                <span className="ck">{'in'}</span>
                {
                  ' placed_views(sheet):\n            grids = collect_grids(view)\n            add_dimensions(view, grids)\nforms.alert('
                }
                <span className="cs">{'"Done. Sheets dimensioned."'}</span>
                {')'}
              </code>
            </pre>
          </figure>
        </div>
        <div className="dwhy whym" id="whymain">
          <h3>
            Why Dynamo <em>scripts?</em>
          </h3>
          <p>
            Watch how a Dynamo script does in one run what takes hours by hand. Tap the video to enlarge it.
          </p>
          <button type="button" className="whyv" id="whyv" aria-label="Play the video: Why Dynamo scripts?">
            <video
              id="whyvid"
              muted
              playsInline
              preload="metadata"
              disablePictureInPicture
              poster="/media/why-video-poster.jpg"
              src="/media/why-video.mp4"
            />
            <span className="pl" aria-hidden="true">
              <i />
            </span>
          </button>
          <div className="autobs" style={{ marginTop: '18px' }}>
            <button type="button" className="btn autob" data-store="">
              <svg aria-hidden="true">
                <use href="#ic-bag" />
              </svg>
              Open the script store
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
