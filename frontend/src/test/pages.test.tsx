/**
 * Page-level render tests.
 *
 * These exist to catch what TypeScript cannot: a page that compiles but throws
 * on a null field, a number formatted as `NaN%`, or a chart that mounts empty.
 * Each test asserts on text a DCFS user would actually read.
 */

import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { Counties } from '../pages/Counties'
import { CountyDetail } from '../pages/CountyDetail'
import { Method } from '../pages/Method'
import { Overview } from '../pages/Overview'
import { Recruitment } from '../pages/Recruitment'
import { Renewals } from '../pages/Renewals'
import { counties, overview, providerPage, stubApi, stubApiFailure } from './fixtures'

const routerFuture = {
  v7_relativeSplatPath: true,
  v7_startTransition: true,
} as const

function renderAt(ui: React.ReactNode, path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]} future={routerFuture}>
      {ui}
    </MemoryRouter>,
  )
}

beforeEach(() => {
  stubApi()
})

describe('Overview', () => {
  it('leads with the current number of licensed homes', async () => {
    renderAt(<Overview />)
    const value = await screen.findByText('3,395')
    // Scope to the stat card: the phrase also appears in surrounding prose.
    const card = value.closest('.card')
    expect(card).not.toBeNull()
    expect(within(card as HTMLElement).getByText(/licensed foster homes/i)).toBeInTheDocument()
  })

  it('states the decline against the peak in words a reader can check', async () => {
    renderAt(<Overview />)
    expect(await screen.findByText(/-30\.6%.*peak of 4,889.*Mar 24/i)).toBeInTheDocument()
  })

  it('translates the in-county rate into a plain ratio', async () => {
    renderAt(<Overview />)
    expect(await screen.findByText(/1 in 3 foster home placements/i)).toBeInTheDocument()
  })

  it('shows the net loss as a signed number', async () => {
    renderAt(<Overview />)
    expect(await screen.findByText('-1,122')).toBeInTheDocument()
  })

  it('renders every triage queue with a count', async () => {
    renderAt(<Overview />)
    await screen.findByText('Where to start')
    for (const [tier, homes] of Object.entries(overview.triage_counts)) {
      const link = screen.getByRole('link', { name: new RegExp(tier, 'i') })
      expect(within(link).getByText(homes!.toLocaleString('en-US'))).toBeInTheDocument()
    }
  })

  it('accounts for every open home in the renewal calendar', async () => {
    renderAt(<Overview />)
    await screen.findByText('Renewal calendar')
    const total = overview.expiry_schedule.reduce((sum, bucket) => sum + bucket.homes, 0)
    expect(total).toBe(overview.open_homes)
    expect(screen.getByText('519')).toBeInTheDocument()
  })

  it('presents the wind-down evidence for both cohorts', async () => {
    renderAt(<Overview />)
    await screen.findByText(/why engagement is the signal/i)
    expect(screen.getByText('License ended')).toBeInTheDocument()
    expect(screen.getByText('License still open')).toBeInTheDocument()
    expect(screen.getByText(/−24\.4 pts/)).toBeInTheDocument()
  })

  it('draws the supply chart as real SVG', async () => {
    const { container } = renderAt(<Overview />)
    await screen.findByText('Licensed homes over time')
    await waitFor(() => {
      expect(container.querySelectorAll('svg').length).toBeGreaterThan(0)
      expect(container.querySelectorAll('.recharts-area-area').length).toBeGreaterThan(0)
      expect(container.querySelectorAll('.recharts-bar-rectangle').length).toBeGreaterThan(0)
    })
  })

  it('never renders NaN or undefined anywhere on the page', async () => {
    const { container } = renderAt(<Overview />)
    await screen.findByText('3,395')
    expect(container.textContent).not.toMatch(/NaN|undefined|\[object/)
  })

  it('shows an error state with a retry when the API fails', async () => {
    vi.restoreAllMocks()
    stubApiFailure()
    renderAt(<Overview />)
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not load/i)
    expect(screen.getByRole('button', { name: /try again/i })).toBeInTheDocument()
  })
})

describe('Renewals worklist', () => {
  it('shows each home with the reasons it was flagged', async () => {
    renderAt(<Renewals />, '/renewals')
    expect(await screen.findByText(/#500662/)).toBeInTheDocument()
    expect(screen.getByText('License expires tomorrow')).toBeInTheDocument()
    expect(
      screen.getByText('Occupancy down 94 points against the previous six months'),
    ).toBeInTheDocument()
  })

  it('announces the result count for screen readers', async () => {
    renderAt(<Renewals />, '/renewals')
    const status = await screen.findByText(new RegExp(`${providerPage.total} homes`, 'i'))
    expect(status).toHaveAttribute('aria-live', 'polite')
  })

  it('reads filters out of the URL', async () => {
    renderAt(<Renewals />, '/renewals?tier=Act+now')
    const select = (await screen.findByLabelText('Queue')) as HTMLSelectElement
    expect(select.value).toBe('Act now')
    expect(screen.getByText(/expires within 90 days and the home has gone quiet/i)).toBeInTheDocument()
  })

  it('requests the API with the filters applied', async () => {
    renderAt(<Renewals />, '/renewals?county=Cook&expiring_within=30')
    await screen.findByText(/#500662/)
    const calls = vi.mocked(globalThis.fetch).mock.calls.map(([url]) => String(url))
    expect(calls.some((url) => url.includes('county=Cook') && url.includes('expiring_within=30'))).toBe(true)
  })

  it('resets to the first page when a filter changes', async () => {
    const user = userEvent.setup()
    renderAt(<Renewals />, '/renewals?page=3')
    await screen.findByText(/#500662/)
    await user.selectOptions(screen.getByLabelText('County'), 'Cook')
    await waitFor(() => {
      const last = String(vi.mocked(globalThis.fetch).mock.calls.at(-1)?.[0])
      expect(last).toContain('offset=0')
    })
  })

  it('moves to the next page without deleting the requested page', async () => {
    const user = userEvent.setup()
    renderAt(<Renewals />, '/renewals')
    await screen.findByText(/#500662/)

    await user.click(screen.getByRole('button', { name: /next/i }))

    await waitFor(() => {
      const providerCalls = vi.mocked(globalThis.fetch).mock.calls
        .map(([url]) => String(url))
        .filter((url) => url.includes('/api/providers'))
      expect(providerCalls.at(-1)).toContain('offset=25')
    })
    expect(screen.getByText(/page 2 of/i)).toBeInTheDocument()
  })

  it('uses one-based page numbers in shareable URLs', async () => {
    renderAt(<Renewals />, '/renewals?page=2')
    await screen.findByText(/#500662/)

    const providerCalls = vi.mocked(globalThis.fetch).mock.calls
      .map(([url]) => String(url))
      .filter((url) => url.includes('/api/providers'))
    expect(providerCalls.at(-1)).toContain('offset=25')
    expect(screen.getByText(/page 2 of/i)).toBeInTheDocument()
  })

  it('ignores prototype and unknown queue values from a shared URL', async () => {
    const { container } = renderAt(<Renewals />, '/renewals?tier=__proto__')
    await screen.findByText(/#500662/)

    expect((screen.getByLabelText('Queue') as HTMLSelectElement).value).toBe('')
    expect(container.textContent).not.toContain('[object Object]')
    const providerCall = vi.mocked(globalThis.fetch).mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes('/api/providers'))
    expect(providerCall).not.toContain('tier=')
  })

  it('normalizes malformed paging, sort, and expiry state', async () => {
    renderAt(
      <Renewals />,
      '/renewals?page=1e309&sort=__proto__&expiring_within=tomorrow',
    )
    await screen.findByText(/#500662/)

    const providerCall = vi.mocked(globalThis.fetch).mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes('/api/providers'))
    expect(providerCall).toContain('offset=0')
    expect(providerCall).toContain('sort=days_to_expiry')
    expect(providerCall).not.toContain('expiring_within=')
  })

  it('phrases the expiry date without repeating the label', async () => {
    renderAt(<Renewals />, '/renewals')
    await screen.findByText(/#500662/)
    // Label reads "License expires", so the value must not repeat the verb.
    expect(screen.getByText('Tomorrow')).toBeInTheDocument()
    expect(screen.getByText('About 1 month')).toBeInTheDocument()
    expect(screen.queryByText(/^Expires (today|tomorrow)$/)).toBeNull()
  })

  it('uses singular nouns for one placement and one child', async () => {
    renderAt(<Renewals />, '/renewals')
    await screen.findByText(/#500662/)
    expect(screen.getByText(/1 placement to 1 child$/i)).toBeInTheDocument()
    expect(screen.queryByText(/1 placements to 1 children/i)).toBeNull()
  })

  it('offers a CSV export', async () => {
    renderAt(<Renewals />, '/renewals')
    await screen.findByText(/#500662/)
    expect(screen.getByRole('button', { name: /export this view/i })).toBeEnabled()
  })
})

describe('Recruitment', () => {
  it('contrasts homes willing to take infants against teenagers', async () => {
    renderAt(<Recruitment />, '/recruitment')
    expect(await screen.findByText(/homes that will take a newborn/i)).toBeInTheDocument()
    expect(screen.getByText(/homes that will take a 17-year-old/i)).toBeInTheDocument()
  })

  it('ranks county targets by the homes needed', async () => {
    renderAt(<Recruitment />, '/recruitment')
    await screen.findByText('County targets')
    expect(screen.getByText('405')).toBeInTheDocument()
    expect(screen.getByText('227')).toBeInTheDocument()
  })

  it('explains that homes needed is a planning figure', async () => {
    renderAt(<Recruitment />, '/recruitment')
    expect(await screen.findByText(/planning figure, not a forecast/i)).toBeInTheDocument()
  })

  it('produces no NaN when a ratio is unavailable', async () => {
    const { container } = renderAt(<Recruitment />, '/recruitment')
    await screen.findByText('County targets')
    expect(container.textContent).not.toMatch(/NaN|undefined/)
  })
})

describe('Counties table', () => {
  it('lists every county returned by the API', async () => {
    renderAt(<Counties />, '/counties')
    for (const county of counties) {
      expect(await screen.findByRole('link', { name: county.name })).toBeInTheDocument()
    }
  })

  it('marks the sorted column for assistive technology', async () => {
    renderAt(<Counties />, '/counties?sort=children_in_care&order=desc')
    const header = await screen.findByRole('columnheader', { name: /children in care/i })
    expect(header).toHaveAttribute('aria-sort', 'descending')
  })

  it('re-requests sorted data when a heading is chosen', async () => {
    const user = userEvent.setup()
    renderAt(<Counties />, '/counties')
    await screen.findByRole('link', { name: 'Cook' })
    await user.click(screen.getByRole('button', { name: /placed in county/i }))
    await waitFor(() => {
      const last = String(vi.mocked(globalThis.fetch).mock.calls.at(-1)?.[0])
      expect(last).toContain('sort=in_county_rate')
    })
  })

  it('normalizes an unsupported sort key from a shared URL', async () => {
    renderAt(<Counties />, '/counties?sort=__proto__&order=sideways')
    await screen.findByRole('link', { name: 'Cook' })

    const countyCall = vi.mocked(globalThis.fetch).mock.calls
      .map(([url]) => String(url))
      .find((url) => url.startsWith('/api/counties?'))
    expect(countyCall).toContain('sort=children_in_care')
    expect(countyCall).toContain('order=desc')
  })
})

describe('County detail', () => {
  function renderCounty(name = 'Cook') {
    return render(
      <MemoryRouter initialEntries={[`/counties/${name}`]} future={routerFuture}>
        <Routes>
          <Route path="/counties/:name" element={<CountyDetail />} />
        </Routes>
      </MemoryRouter>,
    )
  }

  it('names the county and its caseload', async () => {
    renderCounty()
    expect(await screen.findByRole('heading', { name: /cook county/i })).toBeInTheDocument()
    expect(screen.getByText(/1,933 children from this county are in care/i)).toBeInTheDocument()
  })

  it('shows where the county sends children and marks local placements', async () => {
    renderCounty()
    // Heading plus the sr-only table caption, deliberately: the caption is
    // what a screen reader announces when it enters the table.
    const headings = await screen.findAllByText(/where this county's children are placed/i)
    expect(headings.length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('stayed local').length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: 'Kane' })).toBeInTheDocument()
  })

  it('links through to the county-filtered worklist', async () => {
    renderCounty()
    const link = await screen.findByRole('link', { name: /open the renewal worklist/i })
    expect(link).toHaveAttribute('href', '/renewals?county=Cook')
  })

  it('encodes county names containing a space', async () => {
    renderCounty('Rock%20Island')
    await screen.findByRole('heading', { level: 1 })
    const calls = vi.mocked(globalThis.fetch).mock.calls.map(([url]) => String(url))
    expect(calls.some((url) => url.includes('Rock%20Island'))).toBe(true)
  })
})

describe('Method notes', () => {
  it('explains why there is no risk score', async () => {
    renderAt(<Method />, '/method')
    expect(await screen.findByText(/why there is no risk score/i)).toBeInTheDocument()
    expect(screen.getByText(/a lookup/i)).toBeInTheDocument()
  })

  it('discloses the duplicated county spelling rather than hiding it', async () => {
    renderAt(<Method />, '/method')
    await screen.findByText(/counting rules worth knowing/i)
    expect(screen.getByText('Vermilion')).toBeInTheDocument()
    expect(screen.getByText('Vermillion')).toBeInTheDocument()
  })
})

describe('Application shell', () => {
  it('exposes a skip link before the navigation', async () => {
    render(
      <MemoryRouter initialEntries={['/']} future={routerFuture}>
        <App />
      </MemoryRouter>,
    )
    expect(await screen.findByRole('link', { name: /skip to content/i })).toBeInTheDocument()
  })

  it('captions the whole tool with the as-of date in US format', async () => {
    render(
      <MemoryRouter initialEntries={['/']} future={routerFuture}>
        <App />
      </MemoryRouter>,
    )
    // The audience is an Illinois state agency, so dates read month-first.
    // The date appears in the masthead and again in the footer provenance
    // line; the masthead one is the machine-readable <time> element.
    const matches = await screen.findAllByText(/July 1, 2026/)
    const stamp = matches.find((element) => element.tagName === 'TIME')
    expect(stamp).toBeDefined()
    expect(stamp).toHaveAttribute('datetime', '2026-07-01')
  })

  it('renders a not-found page for an unknown route', async () => {
    render(
      <MemoryRouter initialEntries={['/nowhere']} future={routerFuture}>
        <App />
      </MemoryRouter>,
    )
    expect(await screen.findByRole('heading', { name: /page not found/i })).toBeInTheDocument()
  })
})
