type BillTruthLogoProps = {
  size?: number;
  className?: string;
};

export function BillTruthLogo({ size = 40, className = "" }: BillTruthLogoProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      width={size}
      height={size}
      fill="none"
      role="img"
      aria-label="BillTruth"
      className={className}
    >
      <rect width="64" height="64" rx="16" fill="#0B1424" />
      <rect
        x="1.5"
        y="1.5"
        width="61"
        height="61"
        rx="14.5"
        stroke="#38D9C5"
        strokeOpacity="0.32"
        strokeWidth="2"
      />
      {/* Electricity bill / document */}
      <path
        d="M17 13C17 10.7909 18.7909 9 21 9H35.5L46 19.5V43C46 45.2091 44.2091 47 42 47H21C18.7909 47 17 45.2091 17 43V13Z"
        fill="#101B2D"
        stroke="#38D9C5"
        strokeWidth="2.6"
        strokeLinejoin="round"
      />
      {/* Folded corner */}
      <path
        d="M35 9.5V18C35 19.1046 35.8954 20 37 20H45.5"
        stroke="#38D9C5"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeOpacity="0.85"
      />
      {/* Minimal bill line */}
      <path
        d="M23 40H33"
        stroke="#38D9C5"
        strokeOpacity="0.45"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      {/* Lightning bolt */}
      <path
        d="M33.2 21L24.5 31.8H30.3L28.8 39.2L37.5 28.4H31.7L33.2 21Z"
        fill="#38D9C5"
      />
      {/* Verification checkmark badge */}
      <circle
        cx="46"
        cy="46"
        r="10.5"
        fill="#0B1424"
        stroke="#38D9C5"
        strokeWidth="2.6"
      />
      <path
        d="M41.3 46.2L44.5 49.4L50.8 43.1"
        stroke="#38D9C5"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
