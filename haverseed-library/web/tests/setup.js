import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'
import { emptyBasket } from '../src/lib/basket.js'

// jsdom has neither. The counter needs an observer; nothing in the tests should move.
vi.stubGlobal(
  'IntersectionObserver',
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  },
)
window.matchMedia = () => ({ matches: true, addEventListener() {}, removeEventListener() {} })
window.scrollTo = () => {}

afterEach(() => {
  cleanup()
  emptyBasket()
  window.sessionStorage.clear()
  window.history.replaceState(null, '', '/')
})
