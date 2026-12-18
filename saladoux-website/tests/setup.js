import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(cleanup)

// Browser features jsdom leaves out. Reduced motion is on, so animations are skipped and
// counters show their final value at once.
window.matchMedia = () => ({ matches: true, addEventListener() {}, removeEventListener() {} })
window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.ResizeObserver = class { observe() {} disconnect() {} }
window.scrollTo = () => {}
