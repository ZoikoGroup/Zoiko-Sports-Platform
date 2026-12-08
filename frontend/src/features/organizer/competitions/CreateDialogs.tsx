import { useEffect, useId, useMemo, useState, type FormEvent } from 'react'
import { describeError } from '../../../api/resource'
import { organizerApi } from '../api/organizerApi'
import type { CompetitionOption, CountryCode, NewCompetition, NewCompetitionEvent, SportId, VenueOption } from '../api/types'
import { Dialog } from '../components/Dialog'
import { DialogFrame, Field } from '../components/FormDialog'
import { useSubmission } from '../components/useSubmission'
import { COUNTRIES } from '../countries'
import { browserTimeZone, localStartToInstant, REGION_LABELS, SPORT_LABELS, timeZoneNames } from '../format'

const SPORTS = Object.keys(SPORT_LABELS) as SportId[]

interface CreateCompetitionProps {
  open: boolean
  onClose: () => void
  /** Resolves once the server has created the competition. */
  onCreate: (input: NewCompetition) => Promise<void>
}

export function CreateCompetitionDialog({ open, onClose, onCreate }: CreateCompetitionProps) {
  const id = useId()
  const [name, setName] = useState('')
  const [sport, setSport] = useState<SportId>('soccer')
  const [country, setCountry] = useState<CountryCode>('US')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onCreate, reset)

  function reset() {
    setName('')
    setStart('')
    setEnd('')
    setErrors({})
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!name.trim()) next.name = 'Enter a competition name.'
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
      <DialogFrame titleId={`${id}-title`} title="Create Competition" onClose={close} onSubmit={submit} submitLabel="Create Competition" saving={submission.saving} error={submission.error}>
        <Field id={`${id}-name`} label="Competition name" error={errors.name}>
          <input id={`${id}-name`} value={name} onChange={(e) => setName(e.target.value)} aria-invalid={Boolean(errors.name)} aria-describedby={errors.name ? `${id}-name-error` : undefined} data-autofocus />
        </Field>
        <Field id={`${id}-sport`} label="Sport">
          <select id={`${id}-sport`} value={sport} onChange={(e) => setSport(e.target.value as SportId)}>
            {SPORTS.map((s) => (
              <option key={s} value={s}>
                {SPORT_LABELS[s]}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-country`} label="Country">
          <select id={`${id}-country`} value={country} onChange={(e) => setCountry(e.target.value as CountryCode)}>
            {COUNTRIES.map((c) => (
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
          The name and sport are saved now. Country and dates are not saved yet: they wait for the company&apos;s decision on competition details.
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

type Choices =
  | { status: 'loading' }
  | { status: 'ready'; competitions: CompetitionOption[]; venues: VenueOption[] }
  | { status: 'failed'; message: string }

const CHOICES_FAILED = "We couldn't load the competitions and venues. Close the form and try again."
const isListedCountry = (code: string | null): code is CountryCode => COUNTRIES.some((c) => c.code === code)

/** The competitions and venues the form offers, loaded from the server each time it opens. */
function useEventChoices(open: boolean): Choices {
  const [choices, setChoices] = useState<Choices>({ status: 'loading' })
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    Promise.all([organizerApi.competitionOptions(controller.signal), organizerApi.venueOptions(controller.signal)])
      .then(([competitions, venues]) => setChoices({ status: 'ready', competitions, venues }))
      .catch((failure: unknown) => {
        if (!controller.signal.aborted) setChoices({ status: 'failed', message: describeError(failure, CHOICES_FAILED) })
      })
    return () => {
      controller.abort()
      setChoices({ status: 'loading' })
    }
  }, [open])
  return choices
}

export function CreateEventDialog({ open, onClose, onCreate }: CreateEventProps) {
  const id = useId()
  const choices = useEventChoices(open)
  const competitions = choices.status === 'ready' ? choices.competitions : []
  const venues = choices.status === 'ready' ? choices.venues : []
  const [chosenCompetition, setChosenCompetition] = useState('')
  const [name, setName] = useState('')
  const [venueId, setVenueId] = useState('')
  const [city, setCity] = useState('')
  const [country, setCountry] = useState<CountryCode>('US')
  const [timeZone, setTimeZone] = useState(browserTimeZone)
  const [date, setDate] = useState('')
  const [time, setTime] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onCreate, reset)
  const zones = useMemo(() => timeZoneNames(), [])
  // Default to the first competition the server lists.
  const competition = competitions.find((c) => c.id === chosenCompetition) ?? competitions[0] ?? null
  const region = COUNTRIES.find((c) => c.code === country)?.region ?? 'north-america'

  function reset() {
    setName('')
    setVenueId('')
    setCity('')
    setDate('')
    setTime('')
    setErrors({})
  }

  function chooseVenue(value: string) {
    setVenueId(value)
    // A venue that registered its country fills it in; it can still be changed.
    const venueCountry = venues.find((v) => v.id === value)?.country ?? null
    if (isListedCountry(venueCountry)) setCountry(venueCountry)
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!competition) next.competition = 'Choose a competition.'
    if (!name.trim()) next.name = 'Enter an event name.'
    if (!venueId) next.venue = 'Choose a venue.'
    if (!city.trim()) next.city = 'Enter the city.'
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
      region,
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
        <Field id={`${id}-country`} label="Country">
          <select id={`${id}-country`} value={country} onChange={(e) => setCountry(e.target.value as CountryCode)}>
            {COUNTRIES.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <p className="org-po-hint" data-testid="event-region">
          Region: {REGION_LABELS[region]}
        </p>
        <Field id={`${id}-zone`} label="Time zone">
          <select id={`${id}-zone`} value={timeZone} onChange={(e) => setTimeZone(e.target.value)}>
            {zones.map((zone) => (
              <option key={zone} value={zone}>
                {zone.replace(/_/g, ' ')}
              </option>
            ))}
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
