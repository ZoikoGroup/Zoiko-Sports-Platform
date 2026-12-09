/**
 * GET /api/v1/organizer/venues/ (backend workspaces/organizer/venues.py) and
 * GET /api/v1/venue-readiness/{id}/ (backend readiness/api) in the Venues &
 * Readiness view model (types.ts). The API uses the backend's snake_case names
 * and codes; the page keeps its own.
 */
import type { ReadinessStatus, RegionId, VenueActivityItem, VenueReadiness, VenuesData, VenuesFilters } from './types'

type ApiRegion = 'north_america' | 'south_america' | 'europe' | 'africa' | 'asia' | 'oceania'
type ApiStatus = 'ready' | 'pending_review' | 'needs_attention'

interface ApiVenue {
  id: string
    venue_id: string
    venue: string
    event_id: string
    event: string
    competition_id: string
    competition: string
    city: string
    country: string
    region: ApiRegion
    time_zone: string
    starts_at: string
    status: ApiStatus
    evidence_items: number
  checks: { complete: number; total: number } | null
  issue: string | null
}

/** The details read: a queue row plus every shared check. */
export interface ReadinessDetailResponse extends ApiVenue {
  check_list: { id: string; title: string; state: 'complete' | 'pending' | 'attention'; label: string }[]
}

export interface VenuesResponse {
  generated_at: string
  summary: { total: number; ready: number; pending_review: number; needs_attention: number }
  venues: ApiVenue[]
  venues_total: number
  attention: { id: string; readiness_id: string; venue: string; detail: string; severity: 'high' | 'medium' | 'low' }[]
  activity: {
    id: string
    readiness_id: string
    venue: string
    summary: string
    kind: 'completed' | 'in_progress' | 'scheduled'
    at: string
    time_zone: string
  }[]
  regions: { region: ApiRegion; ready: number; total: number }[]
  competitions: { id: string; name: string }[]
}

const REGIONS: Record<ApiRegion, RegionId> = {
  north_america: 'north-america',
  south_america: 'south-america',
  europe: 'europe',
  africa: 'africa',
  asia: 'asia',
  oceania: 'oceania',
}

const STATUSES: Record<ApiStatus, ReadinessStatus> = {
  ready: 'ready',
  pending_review: 'pending-review',
  needs_attention: 'needs-attention',
}

const KINDS: Record<VenuesResponse['activity'][number]['kind'], VenueActivityItem['kind']> = {
  completed: 'completed',
  in_progress: 'in-progress',
  scheduled: 'scheduled',
}

const API_REGIONS = Object.fromEntries(Object.entries(REGIONS).map(([api, page]) => [page, api])) as Record<RegionId, ApiRegion>
const API_STATUSES = Object.fromEntries(Object.entries(STATUSES).map(([api, page]) => [page, api])) as Record<ReadinessStatus, ApiStatus>
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

/** "?competition=…&region=europe&status=pending_review&limit=50", or "" when nothing narrows the read. */
export function venuesQuery({ competition, region, status, limit }: VenuesFilters): string {
  const query = new URLSearchParams()
  // A competition ID typed into the address bar that is not an ID would answer 400: leave it out.
  if (competition && UUID.test(competition)) query.set('competition', competition)
  if (region && region !== 'all') query.set('region', API_REGIONS[region])
  if (status) query.set('status', API_STATUSES[status])
  if (limit !== undefined) query.set('limit', String(limit))
  const text = query.toString()
  return text ? `?${text}` : ''
}

function toVenue(v: ApiVenue): VenueReadiness {
  return {
    id: v.id,
    venueId: v.venue_id,
    venue: v.venue,
    eventId: v.event_id,
    event: v.event,
    competitionId: v.competition_id,
    competition: v.competition,
    city: v.city,
    country: v.country,
    region: REGIONS[v.region],
    timeZone: v.time_zone,
    startsAt: v.starts_at,
    status: STATUSES[v.status],
    evidenceItems: v.evidence_items,
    checks: v.checks,
    issue: v.issue ?? undefined,
  }
}

export const toReadinessDetail = (response: ReadinessDetailResponse): VenueReadiness => ({
  ...toVenue(response),
  checkList: response.check_list,
})

export function toVenuesData(response: VenuesResponse): VenuesData {
  return {
    generatedAt: response.generated_at,
    summary: {
      totalVenues: response.summary.total,
      ready: response.summary.ready,
      pendingReview: response.summary.pending_review,
      needsAttention: response.summary.needs_attention,
    },
    venues: response.venues.map(toVenue),
    venuesTotal: response.venues_total,
    attention: response.attention.map((a) => ({
      id: a.id,
      readinessId: a.readiness_id,
      venue: a.venue,
      detail: a.detail,
      severity: a.severity,
    })),
    activity: response.activity.map((a) => ({
      id: a.id,
      readinessId: a.readiness_id,
      venue: a.venue,
      summary: a.summary,
      kind: KINDS[a.kind],
      at: a.at,
      timeZone: a.time_zone,
    })),
    regions: response.regions.map((r) => ({ region: REGIONS[r.region], ready: r.ready, total: r.total })),
    competitions: response.competitions,
  }
}
