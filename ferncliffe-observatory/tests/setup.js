import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(cleanup)

// jsdom has no IntersectionObserver; motion's useInView needs one. Report everything as in view.
globalThis.IntersectionObserver ??= class {
  constructor(callback) { this.callback = callback }
  observe(el) { queueMicrotask(() => this.callback([{ isIntersecting: true, target: el, intersectionRatio: 1 }], this)) }
  unobserve() {}
  disconnect() {}
  takeRecords() { return [] }
}
