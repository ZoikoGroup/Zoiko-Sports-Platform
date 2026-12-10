/**
 * Venue Workspace data (backend P12.11 and P12.5, decision D-050).
 *
 * GET /api/v1/venue/readiness/        the venue's events and the organizers' update requests
 * GET /api/v1/venue/readiness/{id}/   one event's checklist: every check, shared or private
 * POST /api/v1/readiness-checks/{id}/evidence/   the venue submits evidence for a check
 *
 * The API uses the backend's snake_case names; the screens use the camelCase shapes below.
 */
import { newIdempotencyKey } from '../../api/client'
import { call } from '../../api/resource'

export type ReadinessStatus = 'ready' | 'pending_review' | 'needs_attention'

export const STATUS_LABELS: Record<ReadinessStatus, string> = {
  ready: 'Ready',
  pending_review: 'Pending Review',
  needs_attention: 'Needs Attention',
}

/** The organizer pages' status pill classes use hyphens. */
export const statusClass = (status: ReadinessStatus) => `org-status org-status--vr-${status.replace(/_/g, '-')}`

export interface VenueEvent {
  /** The readiness record (this venue for one event). */
  id: string
  eventId: string
  event: string
  competition: string
  organizer: string
  city: string
  timeZone: string
  startsAt: string
  status: ReadinessStatus
  /** Every check, shared and private; null without a checklist. */
  checks: { complete: number; total: number } | null
  /** Checks waiting for the venue: open, overdue or sent back. */
  toDo: number
  issue: string | null
}

export interface UpdateRequest {
  id: string
  readinessId: string
  event: string
  organizer: string
  message: string
  createdAt: string
}

export interface VenueReadinessData {
  generatedAt: string
  venue: string
  summary: { total: number; ready: number; pendingReview: number; needsAttention: number }
  events: VenueEvent[]
  eventsTotal: number
  requests: UpdateRequest[]
}

export interface VenueCheck {
  id: string
  title: string
  state: 'complete' | 'pending' | 'attention'
  /** Accepted, Submitted, Open, Changes requested or Overdue. */
  label: string
  critical: boolean
  /** False: private to the venue; the organizer never sees it. */
  shared: boolean
  /** The organizer's reason when changes were requested. */
  note: string
  dueAt: string | null
  submittedAt: string | null
  evidenceItems: number
  canSubmit: boolean
}

export interface VenueChecklist extends VenueEvent {
  checkList: VenueCheck[]
  requests: UpdateRequest[]
}

interface ApiEvent {
  id: string
  event_id: string
  event: string
  competition: string
  organizer: string
  city: string
  time_zone: string
  starts_at: string
  status: ReadinessStatus
  checks: { complete: number; total: number } | null
  to_do: number
  issue: string | null
}

interface ApiRequest {
  id: string
  readiness_id: string
  event: string
  organizer: string
  message: string
  created_at: string
}

interface ApiScreen {
  generated_at: string
  venue: string
  summary: { total: number; ready: number; pending_review: number; needs_attention: number }
  events: ApiEvent[]
  events_total: number
  requests: ApiRequest[]
}

interface ApiChecklist extends ApiEvent {
  check_list: {
    id: string
    title: string
    state: VenueCheck['state']
    label: string
    critical: boolean
    shared: boolean
    note: string
    due_at: string | null
    submitted_at: string | null
    evidence_items: number
    can_submit: boolean
  }[]
  requests: ApiRequest[]
}

const toEvent = (e: ApiEvent): VenueEvent => ({
  id: e.id,
  eventId: e.event_id,
  event: e.event,
  competition: e.competition,
  organizer: e.organizer,
  city: e.city,
  timeZone: e.time_zone,
  startsAt: e.starts_at,
  status: e.status,
  checks: e.checks,
  toDo: e.to_do,
  issue: e.issue,
})

const toRequest = (r: ApiRequest): UpdateRequest => ({
  id: r.id,
  readinessId: r.readiness_id,
  event: r.event,
  organizer: r.organizer,
  message: r.message,
  createdAt: r.created_at,
})

export const venueApi = {
  readiness: (signal?: AbortSignal): Promise<VenueReadinessData> =>
    call<ApiScreen>({ method: 'GET', path: '/api/v1/venue/readiness/' }, undefined, { signal }).then((r) => ({
      generatedAt: r.generated_at,
      venue: r.venue,
      summary: { total: r.summary.total, ready: r.summary.ready, pendingReview: r.summary.pending_review, needsAttention: r.summary.needs_attention },
      events: r.events.map(toEvent),
      eventsTotal: r.events_total,
      requests: r.requests.map(toRequest),
    })),

  checklist: (readinessId: string, signal?: AbortSignal): Promise<VenueChecklist> =>
    call<ApiChecklist>({ method: 'GET', path: `/api/v1/venue/readiness/${encodeURIComponent(readinessId)}/` }, undefined, { signal }).then((r) => ({
      ...toEvent(r),
      checkList: r.check_list.map((c) => ({
        id: c.id,
        title: c.title,
        state: c.state,
        label: c.label,
        critical: c.critical,
        shared: c.shared,
        note: c.note,
        dueAt: c.due_at,
        submittedAt: c.submitted_at,
        evidenceItems: c.evidence_items,
        canSubmit: c.can_submit,
      })),
      requests: r.requests.map(toRequest),
    })),

  /** The check goes to Submitted and waits for the organizer's review. One key per submission. */
  submitEvidence: (checkId: string, title: string) =>
    call<unknown>(
      { method: 'POST', path: `/api/v1/readiness-checks/${encodeURIComponent(checkId)}/evidence/` },
      { title: title.trim() },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ),
}
