import { useCallback } from 'react'
import { describeError, useResource } from '../../../api/resource'
import { organizerApi } from './organizerApi'
import type { VenueReadiness, VenuesFilters } from './types'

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
      if (!readinessId) return { id: null, record: null, error: null }
      try {
        return { id: readinessId, record: await organizerApi.readinessDetail(readinessId, signal), error: null }
      } catch (failure) {
        if (signal.aborted) throw failure
        return { id: readinessId, record: null, error: describeError(failure, fallback) }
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
    refresh: resource.refresh,
  }
}

interface DetailRead {
  id: string | null
  record: VenueReadiness | null
  error: string | null
}

/** Event-day coordination data (backend P12.2: not connected yet). */
export const useEventDay = () =>
  useResource(organizerApi.eventDay, "We couldn't load event-day coordination. Please try again.")

/** Participating organizations (backend P5 participation and P12.3: not connected yet). */
export const useParticipants = () =>
  useResource(organizerApi.participants, "We couldn't load participating organizations. Please try again.")
