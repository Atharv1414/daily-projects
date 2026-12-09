import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach } from 'vitest'

window.scrollTo = () => {}

// jsdom has no matchMedia: report reduced motion so animations stay out of the way in tests.
window.matchMedia = (query) => ({ matches: query.includes('reduce'), media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} })

beforeEach(() => {
  localStorage.clear()
  window.location.hash = ''
})
afterEach(cleanup)
