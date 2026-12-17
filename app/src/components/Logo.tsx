/** BEATDECK logo: a vinyl record crossed by a sound wave. Same drawing as app-icon.svg. */
export default function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden>
      <defs>
        <linearGradient id="deckr-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ff2a6d" />
          <stop offset=".5" stopColor="#ff6e00" />
          <stop offset="1" stopColor="#7b2cbf" />
        </linearGradient>
      </defs>
      <circle cx="32" cy="32" r="29" fill="url(#deckr-g)" />
      <circle cx="32" cy="32" r="22" fill="none" stroke="#0b0b10" strokeOpacity=".25" strokeWidth="1.5" />
      <circle cx="32" cy="32" r="15" fill="none" stroke="#0b0b10" strokeOpacity=".25" strokeWidth="1.5" />
      <circle cx="32" cy="32" r="5" fill="#0b0b10" />
      <path d="M6 32h7l4-10 6 22 6-30 6 34 5-22 4 10 4-4h10" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
