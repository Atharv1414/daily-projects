/** A small gold flourish: two rules and a leaf, used to open a section. */
export default function Ornament({ className = '' }) {
  return (
    <svg className={`ornament ${className}`} viewBox="0 0 160 20" aria-hidden="true">
      <path d="M4 10 H62 M98 10 H156" />
      <path d="M80 2 C 88 6 88 14 80 18 C 72 14 72 6 80 2 Z" className="ornament__leaf" />
      <circle cx="68" cy="10" r="2" className="ornament__dot" />
      <circle cx="92" cy="10" r="2" className="ornament__dot" />
    </svg>
  )
}
