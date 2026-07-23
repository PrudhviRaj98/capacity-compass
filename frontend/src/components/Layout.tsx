/**
 * Application shell: masthead, primary navigation and the as-of banner.
 *
 * The as-of date is fixed to the header rather than repeated per page. Every
 * number in this product describes a single snapshot, and a reader who forgets
 * that will misread the whole thing.
 */

import { NavLink, Outlet } from 'react-router-dom'
import { useApi } from '../api/client'
import type { Meta } from '../api/types'
import { count, longDate } from '../lib/format'

const NAV = [
  { to: '/', label: 'Overview', end: true },
  { to: '/renewals', label: 'Renewals' },
  { to: '/recruitment', label: 'Recruitment' },
  { to: '/counties', label: 'Counties' },
  { to: '/method', label: 'How this is measured' },
]

export function Layout() {
  const { data: meta } = useApi<Meta>('/api/meta')

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="skip-link">
        Skip to content
      </a>

      <header className="border-b border-ink-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-baseline gap-3">
            <span className="text-lg font-semibold tracking-tight text-ink-950">Capacity Compass</span>
            <span className="hidden text-sm text-ink-500 sm:inline">
              Foster home recruitment &amp; retention
            </span>
          </div>
          {meta && (
            <p className="text-sm text-ink-500">
              Data as of{' '}
              <time dateTime={meta.as_of_date} className="font-medium text-ink-700">
                {longDate(meta.as_of_date)}
              </time>
            </p>
          )}
        </div>

        <nav aria-label="Primary" className="mx-auto max-w-7xl px-4 sm:px-6">
          <ul className="-mb-px flex gap-1 overflow-x-auto">
            {NAV.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `inline-block whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors ${
                      isActive
                        ? 'border-ink-800 text-ink-900'
                        : 'border-transparent text-ink-500 hover:border-ink-300 hover:text-ink-700'
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </header>

      <main id="main" className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6">
        <Outlet />
      </main>

      <footer className="border-t border-ink-200 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-5 text-sm text-ink-500 sm:px-6">
          {meta ? (
            <p>
              Built from {count(meta.source_providers)} licensed foster homes,{' '}
              {count(meta.source_children)} children and {count(meta.source_placements)} placements
              covering {longDate(meta.window_start)} to {longDate(meta.as_of_date)}.
            </p>
          ) : (
            <p>Illinois DCFS foster care extract.</p>
          )}
        </div>
      </footer>
    </div>
  )
}
