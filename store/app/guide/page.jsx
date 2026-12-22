import { preconnect } from 'react-dom';
import './guide.css';
import Header from '@/components/store/Header';
import { CATALOG, INSTALLER, REVIT_VERSIONS, computers } from '@/lib/server/catalog';
import { FREE_TOOLS, OFFLINE_DAYS, PROBLEMS } from '@/lib/store/guide';
import { TOOL_GROUPS, TOOLS } from '@/lib/store/tools';

// Served at /guide. Linked from "Documentation and support" on the store page. Plain, short English on purpose:
// many readers do not speak English as their first language. Prices come from the catalogue, tool facts from
// lib/store/guide.js.
const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;700&display=swap';

export const metadata = {
  title: 'User guide – I&I BIM Tools for Revit',
  description:
    'How to install I&I BIM Tools, start the free trial, buy and activate a licence, use the tools in Revit and fix common problems.',
};

const PARTS = [
  ['need', 'What you need'],
  ['install', 'Install the tools'],
  ['trial', 'Start the free trial'],
  ['use', 'Use a tool'],
  ['free-tools', 'The 10 free tools, step by step'],
  ['groups', 'Find the right tool'],
  ['choose', 'Choose a licence'],
  ['buy', 'Buy a licence'],
  ['activate', 'Activate your key'],
  ['move', 'Move to a new computer'],
  ['offline', 'Work without internet'],
  ['update', 'Update or remove'],
  ['problems', 'Fix a problem'],
  ['help', 'Get help'],
];

const GROUP_USE = {
  A: 'Start a project: levels, units, views, templates and ISO 19650 set-up.',
  B: 'Build the model: grids, walls, doors, slabs, stairs, roofs and site.',
  C: 'Rooms and interiors: finishes, ceilings, skirting, lights and elevations.',
  D: 'Drawings: sheets, dimensions, tags, sections and schedules.',
  E: 'Check the model, and export PDF, DWG, IFC and NWC files.',
  F: 'Fill, check and export the data in your model.',
};

const inr = (paise) => '₹' + (paise / 100).toLocaleString('en-IN');
const usd = (cents) => '$' + (cents / 100).toLocaleString('en-US');
const packs = Object.keys(CATALOG).filter((sku) => sku.startsWith('PACK_'));
const cheapest = packs.map((sku) => CATALOG[sku]).sort((a, b) => a.inr - b.inr)[0];
const LICENCES = [
  ['One person, all tools', CATALOG.PRO, 'You pay once.'],
  ['One person, every Revit version', CATALOG.YEAR, 'It works for one year.'],
  ['A small office', CATALOG.OFFICE, 'You pay once.'],
  ['A big office', CATALOG.ENT, 'You pay once.'],
  ['One kind of work', { ...cheapest, name: 'One pack (A to F)', from: true }, 'You pay once.'],
  ['Only one tool', { ...CATALOG.TOOL, name: 'One tool', from: true }, 'You pay once.'],
];

const Part = ({ id, children }) => (
  <section id={id} aria-labelledby={id + '-title'}>
    <h2 id={id + '-title'}>{PARTS.find(([x]) => x === id)[1]}</h2>
    {children}
  </section>
);
const Path = ({ to }) => (
  <span className="gd-path">
    {to.map((x, i) => (
      <span key={x}>
        {i ? <i aria-hidden="true">›</i> : null}
        <b>{x}</b>
      </span>
    ))}
  </span>
);

export default function GuidePage() {
  preconnect('https://fonts.googleapis.com');
  return (
    <div className="gd">
      <link rel="stylesheet" href={FONTS_URL} precedence="default" />
      <Header />
      <main className="gd-main">
        <div className="gd-top">
          <h1>User guide</h1>
          <p>
            This guide shows you how to install I&amp;I BIM Tools, try them free, buy a licence and use the
            tools in Revit. Follow it from the top, or go to the part you need.
          </p>
        </div>

        <nav className="gd-nav" aria-label="Parts of this guide">
          <ol>
            {PARTS.map(([id, title]) => (
              <li key={id}>
                <a href={'#' + id}>{title}</a>
              </li>
            ))}
          </ol>
        </nav>

        <div className="gd-body">
          <Part id="need">
            <ul>
              <li>A Windows computer.</li>
              <li>
                Autodesk Revit {REVIT_VERSIONS[0]} to {REVIT_VERSIONS.at(-1)}. Revit 2026 is fully tested. The
                other versions are in beta, so please try the free trial first.
              </li>
              <li>
                pyRevit. It is a free add-in, and our tools run inside it. Get it from the{' '}
                <a href="https://github.com/pyrevitlabs/pyRevit/releases">pyRevit download page</a>.
              </li>
              <li>Internet, for the first use and for your licence.</li>
            </ul>
            <p>You do not need to buy Dynamo. It comes with Revit.</p>
          </Part>

          <Part id="install">
            <ol className="gd-steps">
              <li>Close Revit.</li>
              <li>
                Install pyRevit, if you do not have it yet. Open Revit once to see the pyRevit tab, then close
                it.
              </li>
              <li>
                <a href={INSTALLER}>Download the I&amp;I BIM Tools installer</a> and open the file.
              </li>
              <li>Follow the steps on the screen. You do not need admin rights for our installer.</li>
              <li>
                Open Revit. You now see a new tab at the top: <b>I&amp;I BIM Tools</b>.
              </li>
            </ol>
            <div
              className="gd-ribbon"
              tabIndex={0}
              role="region"
              aria-label="Picture of the ribbon; it scrolls sideways"
            >
              <img
                src="/img/ribbon.png"
                alt="The I&amp;I BIM Tools tab in Revit, with its panels: Setup, Model, Annotate, Sheets, Interior and Issue"
              />
            </div>
            <p className="gd-note">
              <b>Windows may show a blue warning</b> that says “Windows protected your PC”. It shows this for
              new programs. If you downloaded the file from store.i-and-i-bim.com, click <b>More info</b>,
              then <b>Run anyway</b>.
            </p>
          </Part>

          <Part id="trial">
            <p>You can use 10 tools free for 30 days. You do not need a key, a card or an account.</p>
            <ol className="gd-steps">
              <li>Connect your computer to the internet.</li>
              <li>
                Click any of the <a href="#free-tools">10 free tools</a>. Your 30 days start now.
              </li>
              <li>
                To see how many days are left, click <b>Licence</b>, then <b>Licence status</b>.
              </li>
            </ol>
            <p>
              Each computer gets one trial. If you install the tools again, the 30 days do not start again.
              The other {TOOLS.length - FREE_TOOLS.length} tools need a licence.
            </p>
          </Part>

          <Part id="use">
            <p>Every tool works in the same simple way.</p>
            <ol className="gd-steps">
              <li>
                <b>Save your project.</b> For your first try, use a copy of it.
              </li>
              <li>
                <b>Open the right view.</b> Most model tools need an open floor plan.
              </li>
              <li>
                <b>Click the tool</b> on the I&amp;I BIM Tools tab. Hold the mouse over a button to read what
                it does.
              </li>
              <li>
                <b>Answer the questions.</b> Some tools open a window. Some ask “Yes - make the changes” or
                “Preview only - change nothing”. Choose the preview first.
              </li>
              <li>
                <b>Read the report.</b> It tells you what the tool did and what to check.
              </li>
            </ol>
            <p className="gd-note">
              <b>Not happy with the result?</b> Press <kbd>Ctrl</kbd> + <kbd>Z</kbd> to undo it.
            </p>
            <p>
              Some tools start at once and use fixed sizes, for example a wall 230 mm thick. You can change
              the result in Revit after. If you need other sizes in the tool itself,{' '}
              <a href="#help">write to us</a>.
            </p>
          </Part>

          <Part id="free-tools">
            <p>Click a tool to see its steps.</p>
            <div className="gd-tools">
              {FREE_TOOLS.map((t) => (
                <details key={t.code} id={t.code.toLowerCase()}>
                  <summary>
                    <span className="gd-code">{t.code}</span>
                    <span>
                      <b>{t.title}</b>
                      <small>{t.use}</small>
                    </span>
                  </summary>
                  <div className="gd-tool">
                    <p>
                      Where to click: <Path to={t.where} />
                    </p>
                    {t.before ? (
                      <p>
                        <b>Before you start:</b> {t.before}
                      </p>
                    ) : null}
                    <ol className="gd-steps">
                      {t.steps.map((x) => (
                        <li key={x}>{x}</li>
                      ))}
                    </ol>
                    <p>
                      <b>Good to know:</b> {t.good}
                    </p>
                    {t.careful ? (
                      <p className="gd-note">
                        <b>Be careful:</b> {t.careful}
                      </p>
                    ) : null}
                  </div>
                </details>
              ))}
            </div>
          </Part>

          <Part id="groups">
            <p>
              There are {TOOLS.length} tools in {TOOL_GROUPS.length} groups. The letter in a tool&apos;s code
              is its group. B12, for example, is in group B.
            </p>
            <dl className="gd-groups">
              {TOOL_GROUPS.map((g) => (
                <div key={g.id}>
                  <dt>
                    <span className="gd-code">{g.id}</span> {g.name}
                  </dt>
                  <dd>
                    {GROUP_USE[g.id]} <span>{TOOLS.filter((t) => t.group === g.id).length} tools</span>
                  </dd>
                </div>
              ))}
            </dl>
            <p>
              To read about every tool, open the <a href="/#tools">full tool list</a> on the store page.
            </p>
          </Part>

          <Part id="choose">
            <div
              className="gd-scroll"
              tabIndex={0}
              role="region"
              aria-label="Table of licences; it scrolls sideways"
            >
              <table>
                <thead>
                  <tr>
                    <th>You need tools for</th>
                    <th>Buy this</th>
                    <th>Works on</th>
                    <th>Price</th>
                  </tr>
                </thead>
                <tbody>
                  {LICENCES.map(([who, p, term]) => (
                    <tr key={p.name}>
                      <td>{who}</td>
                      <td>
                        <b>{p.name}</b>
                        <small>{term}</small>
                      </td>
                      <td>{p.seats === 1 ? '1 computer' : computers(p.seats)}</td>
                      <td>
                        {p.from ? 'From ' : ''}
                        {inr(p.inr)}
                        <small>
                          {p.from ? 'From ' : ''}
                          {usd(p.usd)} outside India
                        </small>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <ul>
              <li>
                A key works in one Revit version, for example only in Revit 2026. All Access Yearly is
                different: it works in every version we support.
              </li>
              <li>The yearly licence does not renew by itself. We never take money again on our own.</li>
              <li>
                See all prices on the <a href="/#download">store page</a>.
              </li>
            </ul>
          </Part>

          <Part id="buy">
            <ol className="gd-steps">
              <li>
                Open the <a href="/buy">checkout page</a>, or click <b>Buy Now</b> on the store page.
              </li>
              <li>
                Click <b>Continue with Google</b> and sign in. We send your key to this Google email.
              </li>
              <li>Choose the licence and your Revit version. Choose rupees or US dollars. Click Continue.</li>
              <li>Type your name. You can add your company name too. Click Continue.</li>
              <li>
                Click <b>Pay</b>. Pay with UPI, a card or net banking in the Razorpay window.
              </li>
              <li>
                Open your email. Your licence key is there. It looks like this:{' '}
                <code>IIBT-XXXXX-XXXXX-XXXXX-XXXXX</code>
              </li>
            </ol>
            <p className="gd-note">
              <b>Check your Revit version before you pay.</b> In Revit, look at the top of the window. You see
              the year there, for example “Autodesk Revit 2026”.
            </p>
            <p>
              Keep the email. It has your key and is your proof of purchase. You can ask for your money back
              in the first 7 days, if you have not used the key. Read the <a href="/refund">refund policy</a>.
            </p>
          </Part>

          <Part id="activate">
            <ol className="gd-steps">
              <li>Copy the key from the email.</li>
              <li>
                In Revit, open the <b>I&amp;I BIM Tools</b> tab and click <b>Licence</b>.
              </li>
              <li>
                Click <b>Activate a licence key</b>.
              </li>
              <li>Paste the key in the box and confirm.</li>
              <li>You see the message “Licence activated”. Your tools are ready.</li>
            </ol>
            <p>The Licence button has four choices:</p>
            <dl className="gd-list">
              <div>
                <dt>Activate a licence key</dt>
                <dd>Turn on your licence on this computer.</dd>
              </div>
              <div>
                <dt>Licence status</dt>
                <dd>See your licence, your trial days and this computer&apos;s ID.</dd>
              </div>
              <div>
                <dt>Deactivate this computer</dt>
                <dd>Free your licence, so you can use it on another computer.</dd>
              </div>
              <div>
                <dt>Buy a licence</dt>
                <dd>Open the checkout page.</dd>
              </div>
            </dl>
          </Part>

          <Part id="move">
            <ol className="gd-steps">
              <li>
                On the old computer, click <b>Licence</b>, then <b>Deactivate this computer</b>. Click Yes.
              </li>
              <li>On the new computer, install pyRevit and I&amp;I BIM Tools.</li>
              <li>
                Click <b>Licence</b>, then <b>Activate a licence key</b>, and paste the same key.
              </li>
            </ol>
            <p>
              You need internet on both computers. You can move your licence as many times as you like. If the
              old computer is lost or broken, <a href="#help">write to us</a> and we free your key.
            </p>
            <p>
              <b>In an office:</b> use the same key on each computer. An Office licence works on{' '}
              {CATALOG.OFFICE.seats} computers at the same time, and an Enterprise licence on{' '}
              {CATALOG.ENT.seats}.
            </p>
          </Part>

          <Part id="offline">
            <p>
              You can work without internet. The tools check your licence online every 7 days, and you do not
              need to do anything. If there is no internet, they keep working for up to {OFFLINE_DAYS} days
              after the last check. Then connect once, and you can go on.
            </p>
          </Part>

          <Part id="update">
            <p>
              <b>To update:</b> close Revit, download the newest installer from the store and open it. It
              replaces the old version. Your licence stays on the computer.
            </p>
            <p>
              <b>To remove:</b> first click <b>Licence</b>, then <b>Deactivate this computer</b>, to keep your
              key free. Close Revit. In Windows, open Settings, then Apps, and remove “I&amp;I BIM Tools for
              Revit”.
            </p>
          </Part>

          <Part id="problems">
            <dl className="gd-problems">
              {PROBLEMS.map((x) => (
                <div key={x.title || x.message}>
                  <dt>{x.title || '“' + x.message + '”'}</dt>
                  <dd>{x.fix}</dd>
                </div>
              ))}
            </dl>
          </Part>

          <Part id="help">
            <p>
              Email{' '}
              <a href="mailto:info@i-and-i-bim.com?subject=Help%20with%20I%26I%20BIM%20Tools">
                info@i-and-i-bim.com
              </a>
              , or use the <a href="/#contact">contact form</a>. We answer faster if you send us:
            </p>
            <ul>
              <li>your Revit version, for example 2026;</li>
              <li>the code of the tool, for example B12;</li>
              <li>a screenshot of the message;</li>
              <li>
                for licence problems, the computer ID. Click <b>Licence</b>, then <b>Licence status</b>, to
                see it.
              </li>
            </ul>
            <p>Do not post your licence key in a public place. Anyone who has it can use it.</p>
          </Part>

          <p className="gd-links">
            <a href="/">Store</a>
            <a href="/terms">Terms</a>
            <a href="/privacy">Privacy</a>
            <a href="/refund">Refunds</a>
          </p>
        </div>
      </main>
    </div>
  );
}
