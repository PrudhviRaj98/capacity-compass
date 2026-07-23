/**
 * Presentation helpers.
 *
 * The audience is licensing and placement staff, not analysts, so the rules
 * here lean towards words over notation: "about 4 months" rather than "127d",
 * "1 in 3" alongside a percentage, and a signed number when direction is the
 * point.
 */

const NUMBER = new Intl.NumberFormat('en-US')

export function count(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : NUMBER.format(value)
}

export function plural(value: number, singular: string, pluralForm = `${singular}s`): string {
  return value === 1 ? singular : pluralForm
}

export function percent(share: number | null | undefined, digits = 0): string {
  if (share === null || share === undefined || Number.isNaN(share)) return '—'
  return `${(share * 100).toFixed(digits)}%`
}

/** Already-scaled percentage values (the API returns change-from-peak that way). */
export function percentPoints(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
}

export function signed(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${value > 0 ? '+' : ''}${NUMBER.format(value)}`
}

export function decimal(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return value.toFixed(digits)
}

/** "1 in 3" reads faster than "34.6%" for a ratio staff quote out loud. */
export function oneIn(share: number | null | undefined): string {
  if (!share) return '—'
  return `1 in ${Math.round(1 / share)}`
}

export function monthLabel(month: string): string {
  const [year, monthPart] = month.split('-')
  if (!year || !monthPart) return month
  const date = new Date(Number(year), Number(monthPart) - 1, 1)
  return date.toLocaleDateString('en-US', { month: 'short', year: '2-digit' })
}

export function longDate(iso: string): string {
  const date = new Date(`${iso}T00:00:00`)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleDateString('en-US', { day: 'numeric', month: 'long', year: 'numeric' })
}

export function shortDate(iso: string): string {
  const date = new Date(`${iso}T00:00:00`)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleDateString('en-US', { day: 'numeric', month: 'short', year: 'numeric' })
}

/**
 * Days until a license lapses, phrased the way a worker would say it.
 *
 * Reads as the value under a "License expires" label, so it deliberately
 * omits the verb — "Tomorrow", not "Expires tomorrow".
 */
export function expiryPhrase(days: number | null): string {
  if (days === null) return 'Already ended'
  if (days <= 0) return 'Today'
  if (days === 1) return 'Tomorrow'
  if (days < 31) return `${days} days`
  const months = Math.round(days / 30)
  return months === 1 ? 'About 1 month' : `About ${months} months`
}

export function ageRange(from: number, to: number): string {
  return from === to ? `Age ${from}` : `Ages ${from}–${to}`
}

/**
 * Build a CSV that is safe to open in a spreadsheet.
 *
 * Every cell is quoted so delimiters cannot change the shape. Text beginning
 * with a formula trigger is prefixed with an apostrophe, which Excel and
 * similar tools interpret as literal text. Numeric values remain numeric.
 */
export function toCsv(headers: string[], rows: (string | number | null)[][]): string {
  const escape = (value: string | number | null): string => {
    let text = String(value ?? '')
    if (typeof value === 'string' && /^[=+\-@\t\r\n]/.test(text)) text = `'${text}`
    return `"${text.replace(/"/g, '""')}"`
  }
  return [headers.map(escape).join(','), ...rows.map((row) => row.map(escape).join(','))].join('\r\n')
}

export function downloadCsv(filename: string, contents: string): void {
  // The BOM makes Excel open UTF-8 correctly, which matters for a file people
  // will open in Excel roughly 100% of the time.
  const blob = new Blob([`\uFEFF${contents}`], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
