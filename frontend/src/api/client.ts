/**
 * Typed fetch wrapper and the hook every page uses to load data.
 *
 * Deliberately small. The app makes a handful of GETs against an immutable
 * dataset, so a caching library would be weight without benefit - but the two
 * things a hand-rolled hook usually gets wrong are handled explicitly here:
 * in-flight requests are aborted when the inputs change or the component
 * unmounts, and a response that arrives after a newer one is discarded rather
 * than overwriting it.
 */

import { useCallback, useEffect, useRef, useState } from 'react'

/** Same-origin in production; Vite proxies to the API in development. */
const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      signal,
      headers: { Accept: 'application/json' },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('Could not reach the server. Check your connection and try again.', 0)
  }

  if (!response.ok) {
    throw new ApiError(await readErrorDetail(response), response.status)
  }
  return (await response.json()) as T
}

async function readErrorDetail(response: Response): Promise<string> {
  if (response.status === 404) return 'We could not find that.'
  if (response.status === 503) return 'The dataset is not loaded yet. Try again shortly.'
  try {
    const body: unknown = await response.json()
    const detail = (body as { detail?: unknown }).detail
    if (typeof detail === 'string') return detail
  } catch {
    /* fall through to the generic message */
  }
  return `Request failed (${response.status}).`
}

export interface QueryState<T> {
  data: T | null
  error: string | null
  loading: boolean
  reload: () => void
}

interface SettledQuery<T> {
  path: string | null
  nonce: number
  data: T | null
  error: string | null
}

/**
 * Load `path` whenever it changes.
 *
 * `enabled` lets a page hold off until a prerequisite is known (for example,
 * waiting for a county name from the URL) without conditionally calling hooks.
 */
export function useApi<T>(path: string, enabled = true): QueryState<T> {
  const [settled, setSettled] = useState<SettledQuery<T>>({
    path: null,
    nonce: -1,
    data: null,
    error: null,
  })
  const [nonce, setNonce] = useState(0)

  // Guards against a slow earlier request resolving after a faster later one.
  const requestId = useRef(0)

  useEffect(() => {
    const id = ++requestId.current
    if (!enabled) return

    const controller = new AbortController()

    apiGet<T>(path, controller.signal)
      .then((result) => {
        if (id !== requestId.current) return
        setSettled({ path, nonce, data: result, error: null })
      })
      .catch((cause: unknown) => {
        if (cause instanceof DOMException && cause.name === 'AbortError') return
        if (id !== requestId.current) return
        setSettled({
          path,
          nonce,
          data: null,
          error: cause instanceof Error ? cause.message : 'Something went wrong.',
        })
      })

    return () => controller.abort()
  }, [path, enabled, nonce])

  const reload = useCallback(() => setNonce((value) => value + 1), [])
  const current = settled.path === path && settled.nonce === nonce

  return {
    data: enabled && current ? settled.data : null,
    error: enabled && current ? settled.error : null,
    loading: enabled && !current,
    reload,
  }
}

/** Build a query string, dropping empty values so URLs stay readable and cacheable. */
export function toQuery(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === '' || value === false) continue
    search.set(key, String(value))
  }
  const query = search.toString()
  return query ? `?${query}` : ''
}
