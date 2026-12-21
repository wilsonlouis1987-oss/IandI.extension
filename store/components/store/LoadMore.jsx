'use client';

import { Children, cloneElement, useEffect, useRef, useState } from 'react';

const BUTTON = {
  alignSelf: 'center',
  fontFamily: 'Inter, sans-serif',
  fontSize: '14px',
  fontWeight: '600',
  cursor: 'pointer',
  borderRadius: '999px',
  padding: '10px 22px',
  border: '1px solid #0B0B0B',
  background: '#FFFFFF',
  color: '#0B0B0B',
};

// How many columns a CSS grid shows right now: it changes with the screen width.
// `guess` is used until the page is measured in the browser (and when it is built on the server).
export function useColumns(ref, guess) {
  const [cols, setCols] = useState(guess);
  useEffect(() => {
    const grid = ref.current;
    const read = () =>
      setCols(getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length || 1);
    read();
    const watch = new ResizeObserver(read);
    watch.observe(grid);
    return () => watch.disconnect();
  }, [ref]);
  return cols;
}

export function LoadMoreButton({ controls, onClick }) {
  return (
    <button type="button" aria-controls={controls} aria-expanded="false" style={BUTTON} onClick={onClick}>
      Load more
    </button>
  );
}

// A grid that shows its first `rows` rows; "Load more" shows the rest.
// Hidden items stay in the page (display: none) so search engines still read them.
export default function LoadMoreGrid({ id, rows, guess = 3, style, children }) {
  const ref = useRef(null);
  const cols = useColumns(ref, guess);
  const [open, setOpen] = useState(false);
  const items = Children.toArray(children);
  const limit = open ? items.length : rows * cols;
  return (
    <>
      <div id={id} ref={ref} style={style}>
        {items.map((item, i) =>
          i < limit ? item : cloneElement(item, { style: { ...item.props.style, display: 'none' } }),
        )}
      </div>
      {limit < items.length && <LoadMoreButton controls={id} onClick={() => setOpen(true)} />}
    </>
  );
}
