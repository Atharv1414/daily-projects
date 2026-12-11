import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// jsdom has no matchMedia; GSAP's ScrollTrigger needs it when the module loads. Report reduced motion so
// animated components render their final state, which is what the tests assert on.
window.matchMedia ??= (query) => ({ matches: query.includes('reduce'), media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} })

afterEach(cleanup)
