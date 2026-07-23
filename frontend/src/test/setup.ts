/**
 * Test environment setup.
 *
 * jsdom has no layout engine, so Recharts' ResponsiveContainer measures zero
 * and renders nothing. Both are stubbed here: ResizeObserver so the container
 * mounts at all, and element dimensions so charts produce real SVG. Without
 * this the chart assertions would pass vacuously.
 */

import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

const VIEWPORT = { width: 960, height: 400 }

/**
 * Recharts sizes itself from the ResizeObserver callback, not from the DOM
 * properties below. A no-op stub leaves the container at zero and the charts
 * render nothing at all — so the callback is invoked on observe with a real
 * content box. Without this the "chart renders" assertions pass vacuously.
 */
class ResizeObserverStub implements ResizeObserver {
  constructor(private readonly callback: ResizeObserverCallback) {}

  observe(target: Element) {
    const contentRect = { ...VIEWPORT, top: 0, left: 0, right: VIEWPORT.width, bottom: VIEWPORT.height, x: 0, y: 0 }
    this.callback(
      [{ target, contentRect, borderBoxSize: [], contentBoxSize: [], devicePixelContentBoxSize: [] } as unknown as ResizeObserverEntry],
      this,
    )
  }

  unobserve() {}
  disconnect() {}
}

globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver

Object.defineProperties(HTMLElement.prototype, {
  offsetWidth: { get: () => 960, configurable: true },
  offsetHeight: { get: () => 400, configurable: true },
  clientWidth: { get: () => 960, configurable: true },
  clientHeight: { get: () => 400, configurable: true },
})

// jsdom implements neither, and both are used by the CSV export path.
globalThis.URL.createObjectURL = vi.fn(() => 'blob:stub')
globalThis.URL.revokeObjectURL = vi.fn()

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})
