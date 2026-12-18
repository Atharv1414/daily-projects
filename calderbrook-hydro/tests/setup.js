import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(cleanup)

// jsdom has no IntersectionObserver; motion's useInView needs one. Report everything as in view.
if (typeof globalThis.IntersectionObserver === 'undefined') {
  globalThis.IntersectionObserver = class {
    constructor(cb) { this.cb = cb }
    observe(el) { queueMicrotask(() => this.cb([{ isIntersecting: true, target: el, intersectionRatio: 1 }], this)) }
    unobserve() {}
    disconnect() {}
    takeRecords() { return [] }
  }
}
