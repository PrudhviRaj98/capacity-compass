import { Component, type ErrorInfo, type ReactNode } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { Card, PageHeader } from './components/Primitives'
import { Counties } from './pages/Counties'
import { CountyDetail } from './pages/CountyDetail'
import { Method } from './pages/Method'
import { Overview } from './pages/Overview'
import { Recruitment } from './pages/Recruitment'
import { Renewals } from './pages/Renewals'

/**
 * Catches render errors so one broken chart cannot blank the whole tool.
 * Class component because React has no hook equivalent for error boundaries.
 */
class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Unhandled render error', error, info.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="mx-auto max-w-lg px-4 py-24 text-center">
        <h1 className="text-xl font-semibold text-ink-900">Something went wrong</h1>
        <p className="mt-2 text-sm text-ink-600">
          Reloading the page usually clears this. If it keeps happening, the API may be unavailable.
        </p>
        <button type="button" className="btn mt-5" onClick={() => window.location.reload()}>
          Reload
        </button>
      </div>
    )
  }
}

function NotFound() {
  return (
    <>
      <PageHeader title="Page not found" lede="That address does not match anything in this tool." />
      <Card>
        <Link to="/" className="link">
          Back to the statewide overview
        </Link>
      </Card>
    </>
  )
}

export default function App() {
  return (
    <ErrorBoundary>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Overview />} />
          <Route path="renewals" element={<Renewals />} />
          <Route path="recruitment" element={<Recruitment />} />
          <Route path="counties" element={<Counties />} />
          <Route path="counties/:name" element={<CountyDetail />} />
          <Route path="method" element={<Method />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </ErrorBoundary>
  )
}
