/**
 * Method notes.
 *
 * In-product rather than in a README, because the person who needs to know
 * that "occupied" means days-with-a-child-placed is the person reading the
 * number, and they will not go looking for a repository.
 */

import { useApi } from '../api/client'
import type { Meta, Overview } from '../api/types'
import { Card, Loading, PageHeader } from '../components/Primitives'
import { count, longDate, percent } from '../lib/format'

export function Method() {
  const { data: meta } = useApi<Meta>('/api/meta')
  const { data: overview } = useApi<Overview>('/api/overview')

  if (!meta) return <Loading label="Loading method notes" />

  const ended = overview?.winddown.find((row) => row.cohort === 'License ended')
  const open = overview?.winddown.find((row) => row.cohort === 'License still open')

  return (
    <>
      <PageHeader
        title="How this is measured"
        lede="Every figure in this tool comes from three DCFS extracts. These notes cover what each measure counts, and the judgement calls behind the ones that are not simply a row count."
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="What the data covers">
          <Prose>
            <p>
              {count(meta.source_providers)} licensed foster homes,{' '}
              {count(meta.source_children)} children and {count(meta.source_placements)} placements,
              covering {longDate(meta.window_start)} to {longDate(meta.as_of_date)}. Every figure in
              this tool describes the position on {longDate(meta.as_of_date)}; nothing is projected
              forward.
            </p>
            <p>
              Of those placements, {count(meta.foster_home_placements)} were in a licensed foster
              home. The rest were kinship placements — which carry no provider record, because a
              relative caring for a child is not a licensed home — or congregate care, which is
              outside the scope of foster home recruitment and retention. Only foster home
              placements are attributed to a home anywhere in this tool.
            </p>
          </Prose>
        </Card>

        <Card title="What “occupied” means">
          <Prose>
            <p>
              A home is occupied on any day it has at least one child placed. Two children placed on
              the same day counts once. This follows how capacity actually works: a home hosting one
              child for a year and a home hosting four children across that year have both been
              unavailable for the same length of time.
            </p>
            <p>
              It matters more than it sounds. Roughly three in five homes host children
              concurrently, so adding up placement lengths would materially overstate how much of
              the year they were tied up.
            </p>
          </Prose>
        </Card>

        <Card title="Why utilization uses a clipped denominator">
          <Prose>
            <p>
              Around three quarters of homes hold a license that begins before this extract opens or
              ends after it closes. Dividing occupied days by the full license length would charge
              those homes for time nobody could observe, making them look less engaged than they
              are.
            </p>
            <p>
              Utilization here divides occupied days by the part of the license that falls inside
              the observation window. For over a thousand homes this is a difference of more than
              ten percentage points.
            </p>
          </Prose>
        </Card>

        <Card title="Why there is no risk score">
          <Prose>
            <p>
              Each home appears once, with a single license period. For a home still licensed, the
              expiry date is already recorded — so whether a license ends is a known fact, not
              something to predict. A model claiming to forecast it would be dressing up a lookup.
            </p>
            <p>
              What is genuinely unknown is whether a home will <em>renew</em>, and the extract
              contains no renewal decisions to learn from. So this tool sorts rather than scores:
              it puts homes into queues using two facts a worker can verify — when the license
              expires, and whether the home is still fostering.
            </p>
          </Prose>
        </Card>

        <Card title="The evidence behind the queues" className="lg:col-span-2">
          <Prose>
            <p>
              Homes are flagged on current engagement because homes that left the system had
              visibly disengaged first. Comparing every home&rsquo;s final six months against its own
              occupancy a year earlier:
            </p>
            {ended && open ? (
              <ul>
                <li>
                  <strong>{count(ended.homes)} homes whose license ended</strong> fell from{' '}
                  {percent(ended.baseline_occupancy)} occupied to {percent(ended.final_occupancy)} —
                  a drop of {Math.abs(ended.change * 100).toFixed(1)} points. {percent(ended.share_fully_idle, 1)}{' '}
                  took no placement at all in their final six months.
                </li>
                <li>
                  <strong>{count(open.homes)} homes still licensed</strong> moved the other way, from{' '}
                  {percent(open.baseline_occupancy)} to {percent(open.final_occupancy)}. Only{' '}
                  {percent(open.share_fully_idle, 1)} were fully empty over the same period.
                </li>
              </ul>
            ) : null}
            <p>
              This is a description of what happened, not a forecast. It establishes that going
              quiet precedes leaving, which is why a home that has stopped taking placements with a
              license expiring inside {meta.imminent_expiry_days} days sits at the top of the list.
              Homes licensed for under two years are excluded from that comparison, having no
              baseline period to compare against.
            </p>
          </Prose>
        </Card>

        <Card title="Counting rules worth knowing" className="lg:col-span-2">
          <Prose>
            <ul>
              <li>
                <strong>Children</strong> are counted against the county they were removed from;{' '}
                <strong>homes</strong> against the county they are licensed in. A county can
                therefore hold more homes than children — it is hosting children from elsewhere.
              </li>
              <li>
                <strong>Children in care</strong> means no discharge date has been recorded. All{' '}
                {count(overview?.children_in_care ?? 0)} such children have a placement running to
                the extract end date, which is how an open placement is stored.
              </li>
              <li>
                <strong>Age</strong> uses the child&rsquo;s most recent recorded age, not their age at
                removal, because a matching decision turns on how old they are now. Six children
                have no recorded age and are excluded from age breakdowns only.
              </li>
              <li>
                <strong>Homes accepting an age</strong> counts open licenses whose stated minimum
                and maximum age span that year. A preference is not a guarantee the home will say
                yes, so treat it as the upper bound on who could be asked.
              </li>
              <li>
                <strong>Trends</strong> are measured on the last day of each month. The final month
                is complete: the extract ends {longDate(meta.as_of_date)}.
              </li>
              <li>
                <strong>Counties</strong> are reported exactly as supplied. The extract contains
                both <em>Vermilion</em> and <em>Vermillion</em> as separate counties; they have been
                left as-is rather than merged on an assumption.
              </li>
            </ul>
          </Prose>
        </Card>
      </div>
    </>
  )
}

function Prose({ children }: { children: React.ReactNode }) {
  return (
    <div className="space-y-3 text-sm leading-relaxed text-ink-700 [&_li]:ml-4 [&_li]:list-disc [&_ul]:space-y-2">
      {children}
    </div>
  )
}
