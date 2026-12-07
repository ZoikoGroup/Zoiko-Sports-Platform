import { useResource } from '../../../api/resource'
import { organizerApi } from './organizerApi'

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

/** Venues & Readiness data. */
export const useVenues = () =>
  useResource(organizerApi.venues, "We couldn't load venue readiness. Please try again.")

/** Event-day coordination data (backend P12.2: not connected yet). */
export const useEventDay = () =>
  useResource(organizerApi.eventDay, "We couldn't load event-day coordination. Please try again.")

/** Participating organizations (backend P5 participation and P12.3: not connected yet). */
export const useParticipants = () =>
  useResource(organizerApi.participants, "We couldn't load participating organizations. Please try again.")
