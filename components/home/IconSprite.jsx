// <svg> from the original index.html.
export default function IconSprite() {
  return (
    <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
      {' '}
      <symbol id="ic-bag" viewBox="0 0 24 24">
        <path
          d="M5 8h14l-1.2 12H6.2L5 8Z"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinejoin="round"
        />
        <path
          d="M9 10V6.5a3 3 0 0 1 6 0V10"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
      </symbol>{' '}
      <symbol id="ic-phone" viewBox="0 0 24 24">
        <path
          d="M6.6 3.5 9 3l2 4.6-2.2 1.6a12 12 0 0 0 6 6l1.6-2.2L21 15l-.5 2.4A3 3 0 0 1 17.6 20 15.6 15.6 0 0 1 4 6.4 3 3 0 0 1 6.6 3.5Z"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinejoin="round"
        />
      </symbol>{' '}
      <symbol id="ic-mail" viewBox="0 0 24 24">
        <rect
          x="3"
          y="5"
          width="18"
          height="14"
          rx="2"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinejoin="round"
        />
        <path
          d="m4 7 8 6 8-6"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </symbol>{' '}
    </svg>
  );
}
