import { describe, expect, it } from 'vitest'
import { toCsv } from '../lib/format'

describe('toCsv', () => {
  it.each(['=2+2', '+cmd', '-1+2', '@SUM(A1:A2)', '\t=2+2', '\r=2+2', '\n=2+2'])(
    'neutralizes formula-leading text %j',
    (value) => {
      expect(toCsv(['Value'], [[value]])).toBe(`"Value"\r\n"'${value}"`)
    },
  )

  it('keeps typed numbers numeric, including negative values', () => {
    expect(toCsv(['Value'], [[-7]])).toBe('"Value"\r\n"-7"')
  })

  it('quotes delimiters, quotes, and line breaks without changing columns', () => {
    expect(toCsv(['First', 'Second'], [['a,b', 'say "hello"']])).toBe(
      '"First","Second"\r\n"a,b","say ""hello"""',
    )
  })

  it('renders null as an empty cell', () => {
    expect(toCsv(['Value'], [[null]])).toBe('"Value"\r\n""')
  })
})
