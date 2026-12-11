import { newIdempotencyKey } from '../../../api/client'
import { call, type OperationFor } from '../../../api/resource'
import { ORGANIZER_ENDPOINTS as API } from './endpoints'
import {
  toReadinessDetail,
  toReadinessSetupOptions,
  toVenuesData,
  venuesQuery,
  type ReadinessDetailResponse,
  type ReadinessSetupOptionsResponse,
  type VenuesResponse,
} from './venuesMapping'
import type {
  ActionCenterData,
  CompetitionOption,
  CompetitionsData,
  EventDayData,
  FixtureChangeInput,
  FixturesData,
  NewCompetition,
  NewCompetitionEvent,
  NewFixture,
  NewReadinessSetup,
  NewParticipantOrganization,
  OrganizerOverview,
  ParticipantInvite,
  ParticipantsData,
  PublishInput,
  ReadinessSetupOptions,
  VenueOption,
  VenueReadiness,
  VenuesData,
  VenuesFilters,
} from './types'

/** A cursor page of the API (platform convention: backend/platform_core/pagination.py). */
interface Page<T> {
  next: string | null
  previous: string | null
  results: T[]
}

/**
 * Organizer data access. Screens only talk to this module.
 *
 * Each method runs its operation from endpoints.ts. While an operation is not
 * defined, the call rejects with NotConnectedError: reads render their "not
 * connected" state, actions show that they are not available. Responses are
 * expected in the view-model shapes of types.ts; if the agreed API differs,
 * map the response here so that no component changes.
 *
 * Actions resolve when the server has accepted them; screens then refresh
 * their data from the server instead of predicting the result locally.
 */
const at = <Args extends unknown[]>(operation: OperationFor<Args> | null, ...args: Args) => (operation ? operation(...args) : null)

export const organizerApi = {
  overview: (signal?: AbortSignal) => call<OrganizerOverview>(API.overview, undefined, { signal }),
  actionCenter: (signal?: AbortSignal) => call<ActionCenterData>(API.actionCenter, undefined, { signal }),
  competitions: (signal?: AbortSignal) => call<CompetitionsData>(API.competitions, undefined, { signal }),
  fixtures: (signal?: AbortSignal) => call<FixturesData>(API.fixtures, undefined, { signal }),
  /** Venues & Readiness for one choice of filters (totals follow them, backend P12.13). */
  venues: (filters: VenuesFilters = {}, signal?: AbortSignal): Promise<VenuesData> =>
    call<VenuesResponse>(at(API.venues, venuesQuery(filters)), undefined, { signal }).then(toVenuesData),
  /** One venue's readiness for one event with its checks: the details panel (backend P12.13). */
  readinessDetail: (readinessId: string, signal?: AbortSignal): Promise<VenueReadiness> =>
    call<ReadinessDetailResponse>(at(API.readinessDetail, readinessId), undefined, { signal }).then(toReadinessDetail),
  eventDay: (signal?: AbortSignal) => call<EventDayData>(API.eventDay, undefined, { signal }),
  participants: (signal?: AbortSignal) => call<ParticipantsData>(API.participants, undefined, { signal }),

  /**
   * POST /api/v1/competitions/ (backend P5.6). The backend stores the name and the sport code
   * (lower case with underscores: ice-hockey → ice_hockey); country and dates wait for C02.
   * One Idempotency-Key per submission.
   */
  createCompetition: (input: NewCompetition) =>
    call<unknown>(
      API.createCompetition,
      { name: input.name.trim(), sport: input.sport.replace(/-/g, '_') },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ),
  /**
   * POST /api/v1/competitions/{id}/events/ (backend P5.6): the backend takes region codes with
   * underscores (north-america → north_america) and the start as a UTC instant with its zone.
   * One Idempotency-Key per submission.
   */
  createEvent: (input: NewCompetitionEvent) =>
    call<unknown>(
      at(API.createEvent, input.competitionId),
      {
        name: input.name.trim(),
        venue_id: input.venueId,
        city: input.city.trim(),
        country: input.country,
        region: input.region.replace(/-/g, '_'),
        time_zone: input.timeZone,
        starts_at: input.startsAt,
      },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ),
  /** The competitions the Create Event form offers (GET /api/v1/competitions/, backend P5.6). */
  competitionOptions: (signal?: AbortSignal): Promise<CompetitionOption[]> =>
    call<Page<{ id: string; name: string }>>(API.competitionOptions, undefined, { signal }).then((page) =>
      page.results.map(({ id, name }) => ({ id, name })),
    ),
  /** The venues an event can be scheduled at (GET /api/v1/events/venue-options/, backend P5.8). */
  venueOptions: (signal?: AbortSignal): Promise<VenueOption[]> =>
    call<Page<VenueOption>>(API.venueOptions, undefined, { signal }).then((page) =>
      page.results.map(({ id, name, country }) => ({ id, name, country })),
    ),

  createFixture: (input: NewFixture) => call<unknown>(API.createFixture, input),
  proposeFixtureChange: (fixtureId: string, input: FixtureChangeInput) =>
    call<unknown>(at(API.proposeFixtureChange, fixtureId), input),
  requestFixtureApproval: (fixtureId: string, version: number) =>
    call<unknown>(at(API.requestFixtureApproval, fixtureId), { version }),
  publishFixtureChange: (fixtureId: string, input: PublishInput) => call<unknown>(at(API.publishFixtureChange, fixtureId), input),
  discardFixtureChange: (fixtureId: string) => call<unknown>(at(API.discardFixtureChange, fixtureId)),

  /** Asks the venue to update its readiness (it appears in the venue's activity feed). One key per submission. */
  requestReadinessUpdate: (readinessId: string, message: string) =>
    call<unknown>(at(API.requestReadinessUpdate, readinessId), { message }, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** Accepts a venue's submitted check, or sends it back with a reason (the venue's feed shows it). One key per submission. */
  reviewReadinessCheck: (checkId: string, review: { accepted: boolean; note?: string }) =>
    call<unknown>(at(API.reviewReadinessCheck, checkId), { accepted: review.accepted, note: review.note ?? '' }, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** The events a venue checklist can be set up for, and the suggested checks (backend P12.12). */
  readinessSetupOptions: (signal?: AbortSignal): Promise<ReadinessSetupOptions> =>
    call<ReadinessSetupOptionsResponse>(API.readinessSetupOptions, undefined, { signal }).then(toReadinessSetupOptions),
  /**
   * Gives an upcoming event's venue its checklist (backend P12.12); resolves with the readiness,
   * or the existing one if the venue already had a checklist for that event. One key per submission.
   */
  setUpReadiness: (input: NewReadinessSetup): Promise<VenueReadiness> =>
    call<ReadinessDetailResponse>(
      API.setUpReadiness,
      {
        event_id: input.eventId,
        checks: input.checks.map(({ title, critical }) => ({ title: title.trim(), critical })),
        due_at: input.dueAt,
      },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ).then(toReadinessDetail),

  /** Adds an organization reference to the organizer's directory. One key per submission. */
  addParticipantOrganization: (input: NewParticipantOrganization) =>
    call<unknown>(API.addParticipantOrganization, input, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** Invites an organization to take part in a competition. One key per submission. */
  inviteParticipant: (input: ParticipantInvite) =>
    call<unknown>(API.inviteParticipant, input, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
}
