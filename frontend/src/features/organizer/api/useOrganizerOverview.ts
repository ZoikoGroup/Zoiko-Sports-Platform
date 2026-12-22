import { useCallback } from 'react'
import { ApiError } from '../../../api/client'
import { describeError, useResource } from '../../../api/resource'
import { organizerApi } from './organizerApi'
import type { ReportsFilters, VenueReadiness, VenuesFilters } from './types'

/** The Overview data (also feeds the shell's badges and notifications). */
export const useOrganizerOverview = () =>
  useResource(organizerApi.overview, "We couldn't load your overview. Please try again.")

/** The Action Center data. */
export const useActionCenter = () =>
  useResource(organizerApi.actionCenter, "We couldn't load the Action Center. Please try again.")

/** Competitions & Events data. */
export const useCompetitions = () =>
  useResource(organizerApi.competitions, "We couldn't load your competitions. Please try again.")

/** Fixtures & Schedule data. */
export const useFixtures = () =>
  useResource(organizerApi.fixtures, "We couldn't load your fixtures. Please try again.")

/** The server's largest readiness queue: pages that list every event ask for it (backend P12.13). */
export const MAX_VENUES = 200

/**
 * Venues & Readiness data for one choice of filters: changing a filter reads again, and the
 * page keeps showing the previous figures until the new ones arrive.
 */
export function useVenues({ competition = null, region = 'all', status = null, limit }: VenuesFilters = {}) {
  const load = useCallback(
    (signal: AbortSignal) => organizerApi.venues({ competition, region, status, limit }, signal),
    [competition, region, status, limit],
  )
  return useResource(load, "We couldn't load venue readiness. Please try again.")
}

/**
 * One readiness record with its checks (the details panel), for `readinessId` (null: none open).
 * `loading` is true until this ID's record or error arrives, so a previous venue's checks are
 * never shown for another; `refresh` reads it again after a change.
 */
export function useReadinessDetail(readinessId: string | null) {
  const fallback = "We couldn't load this venue's checks. Please try again."
  const load = useCallback(
    async (signal: AbortSignal): Promise<DetailRead> => {
      if (!readinessId) return { id: null, record: null, error: null, notFound: false }
      // An ID that is not a UUID (an old or mistyped link) cannot exist: nothing to ask for.
      if (!READINESS_ID.test(readinessId)) return { id: readinessId, record: null, error: null, notFound: true }
      try {
        return { id: readinessId, record: await organizerApi.readinessDetail(readinessId, signal), error: null, notFound: false }
      } catch (failure) {
        if (signal.aborted) throw failure
        const notFound = failure instanceof ApiError && failure.status === 404
        return { id: readinessId, record: null, error: notFound ? null : describeError(failure, fallback), notFound }
      }
    },
    [readinessId],
  )
  const resource = useResource(load, fallback)
  const current = resource.data?.id === readinessId ? resource.data : null
  return {
    record: current?.record ?? null,
    error: current?.error ?? null,
    loading: readinessId !== null && current === null,
    /** The record does not exist or is not this organizer's (404): the details stay closed. */
    notFound: current?.notFound ?? false,
    refresh: resource.refresh,
  }
}

interface DetailRead {
  id: string | null
  record: VenueReadiness | null
  error: string | null
  notFound: boolean
}

const READINESS_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

/** The organizer's events whose local start date is in [from, to] (backend P5.8). */
export function useEventsByDate(from: string, to: string) {
  const load = useCallback((signal: AbortSignal) => organizerApi.eventsByDate(from, to, signal), [from, to])
  return useResource(load, "We couldn't load your events. Please try again.")
}

/** Event-day coordination data (backend P12.2: not connected yet). */
export const useEventDay = () =>
  useResource(organizerApi.eventDay, "We couldn't load event-day coordination. Please try again.")

/** Participating organizations (backend P5 participation and P12.3: not connected yet). */
export const useParticipants = () =>
  useResource(organizerApi.participants, "We couldn't load participating organizations. Please try again.")

/**
 * Reports & Analytics for the applied filters (backend P12.4 with P9: not connected yet). Applying
 * other filters reads again; the page keeps the previous figures until the new ones arrive.
 */
export function useReports({ competition, region, from, to }: ReportsFilters) {
  const load = useCallback(
    (signal: AbortSignal) => organizerApi.reports({ competition, region, from, to }, signal),
    [competition, region, from, to],
  )
  return useResource(load, "We couldn't load reports. Please try again.")
}

/** Team & Access: members, groups, invitations and access reviews (backend P12.3: not connected yet). */
export const useTeamAccess = () =>
  useResource(organizerApi.teamAccess, "We couldn't load your team. Please try again.")

/** The organization's recent access changes, from its activity feed (backend P4.4). */
export const useAccessActivity = () =>
  useResource(organizerApi.accessActivity, "We couldn't load recent access activity.")

/** The organizer's competitions, for filters and forms (GET /api/v1/competitions/, backend P5.6). */
export const useCompetitionOptions = () =>
  useResource(organizerApi.competitionOptions, "We couldn't load your competitions. Please try again.")
