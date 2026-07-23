/**
 * Shared display pieces.
 *
 * Every metric on screen carries a caption explaining what it counts. The
 * audience knows the child welfare system far better than they know this
 * dataset, so the burden of explanation sits on the number, not the reader.
 */

import type { ReactNode } from 'react'
import { TRIAGE_TIERS, type TriageTier } from '../api/types'

interface CardProps {
  title?: string
  subtitle?: string
  actions?: ReactNode
  children: ReactNode
  className?: string
}

export function Card({ title, subtitle, actions, children, className = '' }: CardProps) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-ink-100 px-5 py-4">
          <div>
            {title && <h2 className="text-base font-semibold text-ink-900">{title}</h2>}
            {subtitle && <p className="mt-0.5 max-w-2xl text-sm text-ink-500">{subtitle}</p>}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="px-5 py-4">{children}</div>
    </section>
  )
}

export type Sentiment = 'neutral' | 'good' | 'warn' | 'bad'

const SENTIMENT_TEXT: Record<Sentiment, string> = {
  neutral: 'text-ink-900',
  good: 'text-signal-routine',
  warn: 'text-signal-reach',
  bad: 'text-signal-act',
}

interface StatProps {
  label: string
  value: string
  caption?: string
  sentiment?: Sentiment
  emphasis?: boolean
}

export function Stat({ label, value, caption, sentiment = 'neutral', emphasis = false }: StatProps) {
  return (
    <div className="card px-5 py-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-ink-500">{label}</p>
      <p
        className={`mt-1.5 font-semibold tabular-nums ${emphasis ? 'text-3xl' : 'text-2xl'} ${SENTIMENT_TEXT[sentiment]}`}
      >
        {value}
      </p>
      {caption && <p className="mt-1 text-sm leading-snug text-ink-500">{caption}</p>}
    </div>
  )
}

const TIER_STYLE: Record<TriageTier, string> = {
  'Act now': 'bg-red-50 text-signal-act ring-red-600/20',
  'Reach out': 'bg-amber-50 text-signal-reach ring-amber-600/20',
  'Confirm renewal': 'bg-blue-50 text-signal-confirm ring-blue-600/20',
  Routine: 'bg-emerald-50 text-signal-routine ring-emerald-600/20',
}

export function TierBadge({ tier }: { tier: TriageTier | null }) {
  if (!tier) {
    return (
      <span className="inline-flex rounded-md bg-ink-100 px-2 py-0.5 text-xs font-medium text-ink-600 ring-1 ring-inset ring-ink-300">
        License ended
      </span>
    )
  }
  return (
    <span
      className={`inline-flex rounded-md px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${TIER_STYLE[tier]}`}
    >
      {tier}
    </span>
  )
}

export const TIER_DESCRIPTIONS: Record<TriageTier, string> = {
  'Act now': 'License expires within 90 days and the home has gone quiet.',
  'Reach out': 'The home has gone quiet, but there is still time to re-engage it.',
  'Confirm renewal': 'Actively fostering, license expires within 90 days. Paperwork only.',
  Routine: 'Actively fostering, with time before renewal.',
}

export { TRIAGE_TIERS }

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-16 text-ink-500" role="status">
      <span
        className="h-4 w-4 animate-spin rounded-full border-2 border-ink-300 border-t-ink-700"
        aria-hidden="true"
      />
      <span className="text-sm">{label}…</span>
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="card border-red-200 bg-red-50/60 px-5 py-8 text-center" role="alert">
      <p className="font-medium text-signal-act">We could not load this</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-ink-600">{message}</p>
      {onRetry && (
        <button type="button" className="btn mt-4" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="py-12 text-center">
      <p className="font-medium text-ink-700">{title}</p>
      {hint && <p className="mx-auto mt-1 max-w-sm text-sm text-ink-500">{hint}</p>}
    </div>
  )
}

/** A short explanatory note attached to a figure or method. */
export function Note({ children }: { children: ReactNode }) {
  return (
    <p className="mt-3 border-l-2 border-ink-200 pl-3 text-sm leading-relaxed text-ink-500">
      {children}
    </p>
  )
}

export function PageHeader({
  title,
  lede,
  actions,
}: {
  title: string
  lede: string
  actions?: ReactNode
}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink-950">{title}</h1>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-ink-600">{lede}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

/** Horizontal proportion bar used in ranked tables. */
export function Bar({ share, tone = 'ink' }: { share: number; tone?: 'ink' | 'warn' }) {
  const width = Math.max(0, Math.min(1, share)) * 100
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-ink-100" aria-hidden="true">
      <div
        className={`h-full rounded-full ${tone === 'warn' ? 'bg-signal-reach' : 'bg-ink-500'}`}
        style={{ width: `${width}%` }}
      />
    </div>
  )
}
