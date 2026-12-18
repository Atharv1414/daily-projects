/** True when the visitor asked for less motion (or there is no window, as in tests and builds). */
export const prefersReducedMotion = () =>
  typeof window === 'undefined' ? true : (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false)
