import { render, screen } from '@testing-library/react'
import axe from 'axe-core'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import App from '../App'
import { stubApi } from './fixtures'

const routerFuture = {
  v7_relativeSplatPath: true,
  v7_startTransition: true,
} as const

const ROUTES = [
  '/',
  '/renewals',
  '/recruitment',
  '/counties',
  '/counties/Cook',
  '/method',
  '/not-a-real-route',
]

beforeEach(() => {
  stubApi()
})

describe('automated accessibility checks', () => {
  it.each(ROUTES)('has no detectable violations at %s', async (path) => {
    const { container } = render(
      <MemoryRouter initialEntries={[path]} future={routerFuture}>
        <App />
      </MemoryRouter>,
    )
    await screen.findByRole('heading', { level: 1 })

    const results = await axe.run(container, {
      // JSDOM has no canvas/layout implementation, so it cannot compute
      // contrast. Contrast remains part of the real-browser review.
      rules: { 'color-contrast': { enabled: false } },
    })
    expect(
      results.violations,
      results.violations
        .map((violation) => `${violation.id}: ${violation.help}`)
        .join('\n'),
    ).toHaveLength(0)
  })
})
