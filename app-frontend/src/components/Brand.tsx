export default function Brand() {
  return (
    <a className="brand" href="/" aria-label="Vertex — página inicial">
      <svg className="brand-symbol" viewBox="0 0 64 64" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="vertex-brand-gradient" x1="8" y1="10" x2="56" y2="49" gradientUnits="userSpaceOnUse">
            <stop stopColor="#80baff" />
            <stop offset="1" stopColor="#62a9f5" />
          </linearGradient>
        </defs>
        <g stroke="url(#vertex-brand-gradient)" strokeWidth="1.8" strokeLinejoin="round">
          <path d="M8 43 32 31 48 9 56 49 32 31 19 10 8 43" />
          <g fill="#0b1c31">
            <circle cx="8" cy="43" r="4.5" />
            <circle cx="19" cy="10" r="4.5" />
            <circle cx="48" cy="9" r="4.5" />
            <circle cx="56" cy="49" r="4.5" />
          </g>
          <circle cx="32" cy="31" r="6" fill="#55a6f3" />
        </g>
      </svg>
      <span className="brand-name">Vertex</span>
    </a>
  );
}
