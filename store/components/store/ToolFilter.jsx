'use client';

import { useRef, useState } from 'react';
import { TOOL_GROUPS, TOOLS } from '@/lib/store/tools';
import { LoadMoreButton, useColumns } from './LoadMore';

const PILL = {
  fontFamily: 'Inter, sans-serif',
  fontSize: '13px',
  fontWeight: '600',
  cursor: 'pointer',
  borderRadius: '999px',
  padding: '10px 16px',
};
const PILL_ON = { ...PILL, border: '1px solid #0B0B0B', background: '#0B0B0B', color: '#E8C877' };
const PILL_OFF = { ...PILL, border: '1px solid #C9D1DB', background: '#FFFFFF', color: '#0B0B0B' };

const CARD = {
  background: '#FFFFFF',
  border: '1px solid #DDE3EA',
  borderRadius: '10px',
  padding: '16px',
  display: 'flex',
  flexDirection: 'column',
  gap: '8px',
};
const CODE = {
  fontFamily: "'Space Grotesk', sans-serif",
  fontWeight: '700',
  fontSize: '14px',
  background: '#0B0B0B',
  color: '#E8C877',
  borderRadius: '6px',
  padding: '3px 8px',
};
const BADGE_FREE = {
  fontSize: '11px',
  fontWeight: '700',
  color: '#166534',
  background: '#DCFCE7',
  borderRadius: '999px',
  padding: '3px 9px',
};
const BADGE_LICENCE = { ...BADGE_FREE, color: '#78350F', background: '#FEF3C7' };

const PILLS = [
  ...TOOL_GROUPS.map((g) => ({
    cat: g.id,
    label: `${g.id} · ${g.name} (${TOOLS.filter((t) => t.group === g.id).length})`,
  })),
  { cat: 'All', label: `All tools (${TOOLS.length})` },
];

function ToolCard({ tool, show }) {
  // Hidden cards stay in the page (display: none) so search engines still see every tool.
  return (
    <div className="tool" data-g={tool.group} style={show ? CARD : { ...CARD, display: 'none' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
        <span style={CODE}>{tool.code}</span>
        <span style={tool.free ? BADGE_FREE : BADGE_LICENCE}>{tool.free ? 'FREE 30 DAYS' : 'LICENCE'}</span>
      </div>
      <h3 style={{ margin: '0', fontSize: '16px', lineHeight: '1.3' }}>{tool.name}</h3>
      <p style={{ margin: '0', fontSize: '13px', color: '#4A5568', lineHeight: '1.5' }}>{tool.description}</p>
    </div>
  );
}

// Group buttons, the "n tools shown" line and the tool cards. Starts on group A, as the original page did.
// Two rows of the chosen group show; "Load more" shows the rest, and picking a group starts collapsed again.
// Cards are keyed by position: several tools share a display code (STD, QC, KIT...), and the list never reorders.
export default function ToolFilter() {
  const [cat, setCat] = useState('A');
  const [open, setOpen] = useState(false);
  const grid = useRef(null);
  const cols = useColumns(grid, 4);
  const shown = TOOLS.filter((t) => cat === 'All' || t.group === cat);
  const limit = open ? shown.length : 2 * cols;
  let k = 0; // position of a card within the chosen group
  const free = shown.filter((t) => t.free).length;

  return (
    <>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', justifyContent: 'center' }}>
        {PILLS.map((p) => (
          <button
            key={p.cat}
            type="button"
            className="pill"
            data-cat={p.cat}
            aria-pressed={p.cat === cat}
            style={p.cat === cat ? PILL_ON : PILL_OFF}
            onClick={() => {
              setCat(p.cat);
              setOpen(false);
            }}
          >
            {p.label}
          </button>
        ))}
      </div>
      <p id="shownLabel" style={{ margin: '0', textAlign: 'center', fontSize: '13px', color: '#4A5568' }}>
        {`${shown.length} tools · ${free} free for 30 days · ${shown.length - free} need a licence`}
      </p>
      <div
        id="tool-list"
        ref={grid}
        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 280px), 1fr))', gap: '12px' }}
      >
        {TOOLS.map((t, i) => (
          <ToolCard key={i} tool={t} show={(cat === 'All' || t.group === cat) && k++ < limit} />
        ))}
      </div>
      {limit < shown.length && <LoadMoreButton controls="tool-list" onClick={() => setOpen(true)} />}
    </>
  );
}
