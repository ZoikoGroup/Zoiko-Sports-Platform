import { useEffect, useId, useMemo, useState, type FormEvent } from 'react'
import { describeError } from '../../../api/resource'
import { organizerApi } from '../api/organizerApi'
import type { CompetitionOption, NewCompetition, NewCompetitionEvent, ReferenceCountry, ReferenceSport, VenueOption } from '../api/types'
import { Dialog } from '../components/Dialog'
import { DialogFrame, Field } from '../components/FormDialog'
import { useSubmission } from '../components/useSubmission'
import { browserTimeZone, localStartToInstant, REGION_LABELS, timeZoneNames } from '../format'

const DEFAULT_COUNTRY = 'US'

type Loaded<T> = { status: 'loading' } | ({ status: 'ready' } & T) | { status: 'failed'; message: string }

/** Loads a form's choices from the server each time it opens; nothing is offered until they arrive. */
function useChoices<T extends object>(open: boolean, load: (signal: AbortSignal) => Promise<T>, failed: string): Loaded<T> {
  const [choices, setChoices] = useState<Loaded<T>>({ status: 'loading' })
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    load(controller.signal)
      .then((value) => setChoices({ status: 'ready', ...value }))
      .catch((failure: unknown) => {
        if (!controller.signal.aborted) setChoices({ status: 'failed', message: describeError(failure, failed) })
      })
    return () => {
      controller.abort()
      setChoices({ status: 'loading' })
    }
  }, [open, load, failed])
  return choices
}

/** The pilot sports first (D-055), then the rest of Doc 14's catalogue, each by label. */
function SportOptions({ sports }: { sports: ReferenceSport[] }) {
  const groups = [
    { label: 'Pilot sports', sports: sports.filter((s) => s.enabled) },
    { label: 'Other sports', sports: sports.filter((s) => !s.enabled) },
  ].filter((group) => group.sports.length > 0)
  return (
    <>
      {groups.map((group) => (
        <optgroup key={group.label} label={group.label}>
          {group.sports.map((s) => (
            <option key={s.key} value={s.key}>
              {s.label}
            </option>
          ))}
        </optgroup>
      ))}
    </>
  )
}

interface CompetitionChoices {
  sports: ReferenceSport[]
  countries: ReferenceCountry[]
}

const REFERENCE_FAILED = "We couldn't load the sports and countries. Close the form and try again."
const loadCompetitionChoices = (signal: AbortSignal): Promise<CompetitionChoices> =>
  Promise.all([organizerApi.sports(signal), organizerApi.countries(signal)]).then(([sports, countries]) => ({ sports, countries }))

interface CreateCompetitionProps {
  open: boolean
  onClose: () => void
  /** Resolves once the server has created the competition. */
  onCreate: (input: NewCompetition) => Promise<void>
}

export function CreateCompetitionDialog({ open, onClose, onCreate }: CreateCompetitionProps) {
  const id = useId()
  const choices = useChoices(open, loadCompetitionChoices, REFERENCE_FAILED)
  const sports = choices.status === 'ready' ? choices.sports : []
  const countries = choices.status === 'ready' ? choices.countries : []
  const loading = choices.status === 'loading'
  const [name, setName] = useState('')
  const [chosenSport, setSport] = useState('')
  const [country, setCountry] = useState(DEFAULT_COUNTRY)
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onCreate, reset)
  // Until one is chosen, the first pilot sport (the list shows them first).
  const sport = chosenSport || (sports.find((s) => s.enabled) ?? sports[0])?.key || ''

  function reset() {
    setName('')
    setSport('')
    setStart('')
    setEnd('')
    setErrors({})
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!name.trim()) next.name = 'Enter a competition name.'
    if (!sport) next.sport = 'Choose a sport.'
    if (!start) next.start = 'Choose a start date.'
    if (!end) next.end = 'Choose an end date.'
    else if (start && end < start) next.end = 'The end date must be on or after the start date.'
    setErrors(next)
    if (Object.keys(next).length) {
      event.currentTarget.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    void submission.submit({ name: name.trim(), sport, country, startDate: start, endDate: end })
  }

  const close = () => {
    reset()
    submission.clearError()
    onClose()
  }

  return (
    <Dialog open={open} onClose={close} labelledBy={`${id}-title`}>
      <DialogFrame
        titleId={`${id}-title`}
        title="Create Competition"
        onClose={close}
        onSubmit={submit}
        submitLabel="Create Competition"
        saving={submission.saving}
        error={submission.error || (choices.status === 'failed' ? choices.message : '')}
      >
        <Field id={`${id}-name`} label="Competition name" error={errors.name}>
          <input id={`${id}-name`} value={name} onChange={(e) => setName(e.target.value)} aria-invalid={Boolean(errors.name)} aria-describedby={errors.name ? `${id}-name-error` : undefined} data-autofocus />
        </Field>
        <Field id={`${id}-sport`} label="Sport" error={errors.sport}>
          <select id={`${id}-sport`} value={sport} onChange={(e) => setSport(e.target.value)} disabled={loading} aria-invalid={Boolean(errors.sport)} aria-describedby={errors.sport ? `${id}-sport-error` : undefined}>
            {loading && <option value="">Loading sports…</option>}
            <SportOptions sports={sports} />
          </select>
        </Field>
        <Field id={`${id}-country`} label="Country">
          <select id={`${id}-country`} value={country} onChange={(e) => setCountry(e.target.value)} disabled={loading}>
            {loading && <option value={country}>Loading countries…</option>}
            {countries.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-start`} label="Start date" error={errors.start}>
          <input id={`${id}-start`} type="date" value={start} onChange={(e) => setStart(e.target.value)} aria-invalid={Boolean(errors.start)} aria-describedby={errors.start ? `${id}-start-error` : undefined} />
        </Field>
        <Field id={`${id}-end`} label="End date" error={errors.end}>
          <input id={`${id}-end`} type="date" value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} aria-invalid={Boolean(errors.end)} aria-describedby={errors.end ? `${id}-end-error` : undefined} />
        </Field>
        <p className="org-po-hint" data-testid="competition-saved-fields">
          The name and sport are saved now. Country and dates are not saved yet: they come with the competition details (backend P5.2).
        </p>
      </DialogFrame>
    </Dialog>
  )
}

interface CreateEventProps {
  open: boolean
  onClose: () => void
  /** Resolves once the server has created the event. */
  onCreate: (input: NewCompetitionEvent) => Promise<void>
}

interface EventChoices {
  competitions: CompetitionOption[]
  venues: VenueOption[]
  countries: ReferenceCountry[]
}

const CHOICES_FAILED = "We couldn't load the competitions, venues and countries. Close the form and try again."
const loadEventChoices = (signal: AbortSignal): Promise<EventChoices> =>
  Promise.all([organizerApi.competitionOptions(signal), organizerApi.venueOptions(signal), organizerApi.countries(signal)]).then(
    ([competitions, venues, countries]) => ({ competitions, venues, countries }),
  )

export function CreateEventDialog({ open, onClose, onCreate }: CreateEventProps) {
  const id = useId()
  const choices = useChoices(open, loadEventChoices, CHOICES_FAILED)
  const competitions = choices.status === 'ready' ? choices.competitions : []
  const venues = choices.status === 'ready' ? choices.venues : []
  const countries = choices.status === 'ready' ? choices.countries : []
  const [chosenCompetition, setChosenCompetition] = useState('')
  const [name, setName] = useState('')
  const [venueId, setVenueId] = useState('')
  const [city, setCity] = useState('')
  const [country, setCountry] = useState(DEFAULT_COUNTRY)
  const [timeZone, setTimeZone] = useState(browserTimeZone)
  const [date, setDate] = useState('')
  const [time, setTime] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onCreate, reset)
  const allZones = useMemo(() => timeZoneNames(), [])
  // Default to the first competition the server lists.
  const competition = competitions.find((c) => c.id === chosenCompetition) ?? competitions[0] ?? null
  const place = countries.find((c) => c.code === country) ?? null
  // The region follows the country (UN M49, worked out by the server); it is never chosen.
  const region = place?.region ?? null
  const countryZones = place?.timeZones ?? []
  const otherZones = allZones.filter((zone) => !countryZones.includes(zone))

  function reset() {
    setName('')
    setVenueId('')
    setCity('')
    setDate('')
    setTime('')
    setErrors({})
  }

  /** A new country offers its own zones first; the zone changes only if it isn't one of them. */
  function chooseCountry(code: string) {
    setCountry(code)
    const zones = countries.find((c) => c.code === code)?.timeZones ?? []
    if (zones.length > 0 && !zones.includes(timeZone)) setTimeZone(zones[0])
  }

  function chooseVenue(value: string) {
    setVenueId(value)
    // A venue that registered its country fills it in; it can still be changed.
    const venueCountry = venues.find((v) => v.id === value)?.country ?? null
    if (venueCountry && countries.some((c) => c.code === venueCountry)) chooseCountry(venueCountry)
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!competition) next.competition = 'Choose a competition.'
    if (!name.trim()) next.name = 'Enter an event name.'
    if (!venueId) next.venue = 'Choose a venue.'
    if (!city.trim()) next.city = 'Enter the city.'
    if (place && !region) next.country = "Events can't be scheduled here yet: this country or area has no UN M49 region."
    if (!date) next.date = 'Choose a date.'
    if (!time) next.time = 'Choose a start time.'
    const startsAt = date && time ? localStartToInstant(date, time, timeZone) : null
    if (date && time && !startsAt) next.time = "This time doesn't exist in that time zone (the clocks go forward). Choose another time."
    setErrors(next)
    if (Object.keys(next).length || !competition || !startsAt) {
      event.currentTarget.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    void submission.submit({
      competitionId: competition.id,
      competitionName: competition.name,
      name: name.trim(),
      venueId,
      city: city.trim(),
      country,
      timeZone,
      startsAt,
    })
  }

  const close = () => {
    reset()
    submission.clearError()
    onClose()
  }

  const invalid = (key: string) => ({
    'aria-invalid': Boolean(errors[key]),
    'aria-describedby': errors[key] ? `${id}-${key}-error` : undefined,
  })
  const loading = choices.status === 'loading'
  const zoneLabel = (zone: string) => zone.replace(/_/g, ' ')

  return (
    <Dialog open={open} onClose={close} labelledBy={`${id}-title`}>
      <DialogFrame
        titleId={`${id}-title`}
        title="Create Event"
        onClose={close}
        onSubmit={submit}
        submitLabel="Create Event"
        saving={submission.saving}
        error={submission.error || (choices.status === 'failed' ? choices.message : '')}
      >
        <Field id={`${id}-competition`} label="Competition" error={errors.competition}>
          <select id={`${id}-competition`} value={competition?.id ?? ''} onChange={(e) => setChosenCompetition(e.target.value)} disabled={loading} {...invalid('competition')}>
            {loading && <option value="">Loading competitions…</option>}
            {!loading && competitions.length === 0 && <option value="">No competitions available</option>}
            {competitions.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-name`} label="Event name" error={errors.name}>
          <input id={`${id}-name`} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} {...invalid('name')} data-autofocus />
        </Field>
        <Field id={`${id}-venue`} label="Venue" error={errors.venue}>
          <select id={`${id}-venue`} value={venueId} onChange={(e) => chooseVenue(e.target.value)} disabled={loading} {...invalid('venue')}>
            <option value="">{loading ? 'Loading venues…' : venues.length === 0 ? 'No venues available' : 'Choose a venue'}</option>
            {venues.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-city`} label="City" error={errors.city}>
          <input id={`${id}-city`} value={city} maxLength={100} onChange={(e) => setCity(e.target.value)} {...invalid('city')} />
        </Field>
        <Field id={`${id}-country`} label="Country" error={errors.country}>
          <select id={`${id}-country`} value={country} onChange={(e) => chooseCountry(e.target.value)} disabled={loading} {...invalid('country')}>
            {loading && <option value={country}>Loading countries…</option>}
            {countries.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <p className="org-po-hint" data-testid="event-region">
          Region: {loading ? '…' : region ? REGION_LABELS[region] : 'none (not in a UN M49 region)'}
        </p>
        <Field id={`${id}-zone`} label="Time zone">
          <select id={`${id}-zone`} value={timeZone} onChange={(e) => setTimeZone(e.target.value)}>
            {countryZones.length > 0 && (
              <optgroup label={`Time zones in ${place?.name ?? country}`}>
                {countryZones.map((zone) => (
                  <option key={zone} value={zone}>
                    {zoneLabel(zone)}
                  </option>
                ))}
              </optgroup>
            )}
            <optgroup label={countryZones.length > 0 ? 'Other time zones' : 'Time zones'}>
              {otherZones.map((zone) => (
                <option key={zone} value={zone}>
                  {zoneLabel(zone)}
                </option>
              ))}
            </optgroup>
          </select>
        </Field>
        <Field id={`${id}-date`} label="Date" error={errors.date}>
          <input id={`${id}-date`} type="date" value={date} onChange={(e) => setDate(e.target.value)} {...invalid('date')} />
        </Field>
        <Field id={`${id}-time`} label="Start time" error={errors.time}>
          <input id={`${id}-time`} type="time" value={time} onChange={(e) => setTime(e.target.value)} {...invalid('time')} />
        </Field>
        <p className="org-po-hint">The date and start time are local to the event&apos;s time zone. New events start as Scheduled.</p>
      </DialogFrame>
    </Dialog>
  )
}
