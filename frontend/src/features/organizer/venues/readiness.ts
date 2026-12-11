import type { ReadinessCheck, ReadinessStatus, RegionalReadiness, RegionId, VenueReadiness } from '../api/types'

/** The venue submitted evidence for this check and it waits for the organizer's review (backend label "Submitted"). */
export const awaitsReview = (check: ReadinessCheck) => check.state === 'pending' && check.label === 'Submitted'

export const READINESS_STATUSES: ReadinessStatus[] = ['ready', 'pending-review', 'needs-attention']

export const READINESS_LABELS: Record<ReadinessStatus, string> = {
  ready: 'Ready',
  'pending-review': 'Pending Review',
  'needs-attention': 'Needs Attention',
}

export const isReadinessStatus = (value: string | null): value is ReadinessStatus =>
  value !== null && (READINESS_STATUSES as string[]).includes(value)

/** "New York, US" — ISO codes as people write them (GB → UK). */
export const placeLabel = (v: Pick<VenueReadiness, 'city' | 'country'>) => `${v.city}, ${v.country === 'GB' ? 'UK' : v.country}`

/** Whole-number percentage, or null when there is nothing to measure. */
export const percent = (part: number, total: number) => (total > 0 ? Math.round((part / total) * 100) : null)

/** The regional snapshot's groups, as in the approved design, built from the platform's six regions. */
export const REGION_GROUPS: { key: string; label: string; regions: RegionId[] }[] = [
  { key: 'north-america', label: 'North America', regions: ['north-america'] },
  { key: 'europe', label: 'Europe', regions: ['europe'] },
  { key: 'asia-pacific', label: 'Asia-Pacific', regions: ['asia', 'oceania'] },
  { key: 'rest-of-world', label: 'Rest of World', regions: ['south-america', 'africa'] },
]

/**
 * Ready and total per region group, in the design's fixed order (empty groups included), from the
 * server's per-region totals (they follow the Competition filter, not the Region one).
 */
export const regionGroupTotals = (regions: RegionalReadiness[]) =>
  REGION_GROUPS.map((group) => {
    const inGroup = regions.filter((r) => group.regions.includes(r.region))
    return { ...group, ready: inGroup.reduce((n, r) => n + r.ready, 0), total: inGroup.reduce((n, r) => n + r.total, 0) }
  })

/** Venue tiles: one steady colour per venue (as in the design); status is shown by its own badge. */
const VENUE_TONES = ['blue', 'violet', 'green', 'orange'] as const
export type VenueTone = (typeof VENUE_TONES)[number]

export function venueTone(venueId: string): VenueTone {
  let hash = 0
  for (const char of venueId) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  return VENUE_TONES[hash % VENUE_TONES.length]
}

/** The order of the readiness framework card (process stages, not data). */
export const FRAMEWORK_STAGES = [
  { key: 'planning', label: 'Planning', tone: 'blue' },
  { key: 'evidence', label: 'Evidence Submitted', tone: 'violet' },
  { key: 'review', label: 'Review', tone: 'orange' },
  { key: 'ready', label: 'Ready', tone: 'green' },
] as const
