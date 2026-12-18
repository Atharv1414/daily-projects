/**
 * A neutral bowl mark for this concept. It deliberately does not copy Saladoux's own logo
 * (a sage disc with the handwritten name); the café's logo file can replace it if they adopt the site.
 */
export default function Logo({ className = '' }) {
  return (
    <svg className={`logo ${className}`} viewBox="0 0 64 64" aria-hidden="true">
      <path d="M8 30h48c0 14-10.7 24-24 24S8 44 8 30z" className="logo__disc" />
      <path d="M20 26c2-6 6-9 12-9s10 3 12 9" className="logo__ring" fill="none" />
    </svg>
  )
}
