import { newIdempotencyKey } from '../../../api/client'
import { call, type OperationFor } from '../../../api/resource'
import { ORGANIZER_ENDPOINTS as API } from './endpoints'
import { toVenuesData, type VenuesResponse } from './venuesMapping'
import type {
  ActionCenterData,
  CompetitionsData,
  EventDayData,
  FixtureChangeInput,
  FixturesData,
  NewCompetition,
  NewCompetitionEvent,
  NewFixture,
  NewParticipantOrganization,
  OrganizerOverview,
  ParticipantInvite,
  ParticipantsData,
  PublishInput,
  VenuesData,
} from './types'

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
  venues: (signal?: AbortSignal): Promise<VenuesData> =>
    call<VenuesResponse>(API.venues, undefined, { signal }).then(toVenuesData),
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
  createEvent: ({ competitionId, ...input }: NewCompetitionEvent) => call<unknown>(at(API.createEvent, competitionId), input),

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

  /** Adds an organization reference to the organizer's directory. One key per submission. */
  addParticipantOrganization: (input: NewParticipantOrganization) =>
    call<unknown>(API.addParticipantOrganization, input, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** Invites an organization to take part in a competition. One key per submission. */
  inviteParticipant: (input: ParticipantInvite) =>
    call<unknown>(API.inviteParticipant, input, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
}
