import { Plus, X } from 'lucide-react'
import { useEffect, useId, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { describeError } from '../../../api/resource'
import { organizerApi } from '../api/organizerApi'
import type { NewReadinessSetup, ReadinessSetupEvent, ReadinessSetupOptions } from '../api/types'
import { Dialog } from '../components/Dialog'
import { DialogFrame, Field } from '../components/FormDialog'
import { useSubmission } from '../components/useSubmission'
import { formatLocalDateTime, localStartToInstant } from '../format'
import { organizerPath } from '../navigation'

/** What the form sends: the checklist, and the event it is for (for the confirmation). */
export interface ReadinessSetupSubmission {
  input: NewReadinessSetup
  event: ReadinessSetupEvent
}

interface Props {
  open: boolean
  onClose: () => void
  /** Resolves once the server has set the checklist up. */
  onSetUp: (submission: ReadinessSetupSubmission) => Promise<void>
}

type Choices = { status: 'loading' } | { status: 'ready'; options: ReadinessSetupOptions } | { status: 'failed'; message: string }

interface Item {
  key: string
  title: string
  critical: boolean
  included: boolean
  /** Added by the organizer (it can be removed); suggested items are only unticked. */
  custom: boolean
}

const CHOICES_FAILED = "We couldn't load the events and suggested checks. Close the form and try again."
const MAX_CHECKS = 100

/** The events and suggested checks the form offers, loaded from the server each time it opens. */
function useSetupChoices(open: boolean): Choices {
  const [choices, setChoices] = useState<Choices>({ status: 'loading' })
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    organizerApi
      .readinessSetupOptions(controller.signal)
      .then((options) => setChoices({ status: 'ready', options }))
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

/** "Hyderabad T20 Cup 2026 · Hyderabad · Sat, Dec 13, 2026, 7:30 PM IST" */
function eventLine(event: ReadinessSetupEvent) {
  const when = formatLocalDateTime(event.startsAt, event.timeZone)
  return `${event.competition} · ${event.city} · ${when.date}, ${when.time}`
}

function optionLabel(event: ReadinessSetupEvent) {
  const date = new Intl.DateTimeFormat('en-US', { timeZone: event.timeZone, month: 'short', day: 'numeric' }).format(new Date(event.startsAt))
  return `${event.name} — ${event.venue} (${date})`
}

/**
 * Set Up Readiness (backend P12.12): the organizer picks an upcoming event whose venue has no
 * checklist yet, keeps or unticks the suggested checks, marks the safety-critical ones, adds its
 * own, and optionally sets when they are due. Every check is shared with the organizer.
 */
export function SetUpReadinessDialog({ open, onClose, onSetUp }: Props) {
  const id = useId()
  const choices = useSetupChoices(open)
  const options = choices.status === 'ready' ? choices.options : null
  const events = options?.events ?? []
  const [chosenEvent, setChosenEvent] = useState('')
  // The organizer's list once it changes anything; until then, the suggested checklist.
  const [edited, setEdited] = useState<Item[] | null>(null)
  const [newTitle, setNewTitle] = useState('')
  const [newCritical, setNewCritical] = useState(false)
  const [due, setDue] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onSetUp, reset)
  // Default to the soonest event the server lists.
  const event = events.find((e) => e.id === chosenEvent) ?? events[0] ?? null
  const items: Item[] = edited ?? (options?.suggestedChecks ?? []).map((check, index) => ({ key: `s${index}`, ...check, included: true, custom: false }))
  const included = items.filter((item) => item.included)
  const setItems = (next: (prev: Item[]) => Item[]) => setEdited(next(items))

  function reset() {
    setChosenEvent('')
    setEdited(null)
    setNewTitle('')
    setNewCritical(false)
    setDue('')
    setErrors({})
  }

  const change = (key: string, changes: Partial<Item>) => setItems((prev) => prev.map((item) => (item.key === key ? { ...item, ...changes } : item)))

  function addCheck() {
    const title = newTitle.trim()
    let problem = ''
    if (!title) problem = 'Enter a check to add.'
    else if (title.length > 200) problem = 'Keep a check to 200 characters.'
    else if (items.some((item) => item.title.toLowerCase() === title.toLowerCase())) problem = `“${title}” is already on the list.`
    else if (included.length >= MAX_CHECKS) problem = `A checklist has at most ${MAX_CHECKS} checks.`
    setErrors((prev) => ({ ...prev, add: problem }))
    if (problem) return
    setItems((prev) => [...prev, { key: `c${Date.now()}`, title, critical: newCritical, included: true, custom: true }])
    setNewTitle('')
    setNewCritical(false)
  }

  function addOnEnter(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== 'Enter') return
    event.preventDefault()
    addCheck()
  }

  function submit(formEvent: FormEvent<HTMLFormElement>) {
    formEvent.preventDefault()
    const next: Record<string, string> = {}
    if (!event) next.event = 'Choose an event.'
    if (included.length === 0) next.checks = 'Keep at least one check.'
    let dueAt: string | null = null
    if (due && event) {
      const [date, time] = due.split('T')
      dueAt = localStartToInstant(date, time, event.timeZone)
      if (!dueAt) next.due = "This time doesn't exist in the event's time zone (the clocks go forward). Choose another time."
      else if (new Date(dueAt) <= new Date() || new Date(dueAt) > new Date(event.startsAt)) next.due = 'Choose a time between now and the start of the event.'
    }
    setErrors(next)
    if (Object.keys(next).length || !event) {
      formEvent.currentTarget.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    void submission.submit({
      input: { eventId: event.id, checks: included.map(({ title, critical }) => ({ title, critical })), dueAt },
      event,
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
  const nothingToSetUp = options !== null && events.length === 0

  return (
    <Dialog open={open} onClose={close} labelledBy={`${id}-title`}>
      <DialogFrame
        titleId={`${id}-title`}
        title="Set Up Readiness"
        onClose={close}
        onSubmit={submit}
        submitLabel="Set Up Checklist"
        saving={submission.saving}
        error={submission.error || (choices.status === 'failed' ? choices.message : '')}
      >
        <Field id={`${id}-event`} label="Event" error={errors.event}>
          <select id={`${id}-event`} value={event?.id ?? ''} onChange={(e) => setChosenEvent(e.target.value)} disabled={nothingToSetUp} {...invalid('event')} data-autofocus>
            {loading && <option value="">Loading events…</option>}
            {nothingToSetUp && <option value="">No events need a checklist</option>}
            {events.map((e) => (
              <option key={e.id} value={e.id}>
                {optionLabel(e)}
              </option>
            ))}
          </select>
        </Field>

        {nothingToSetUp ? (
          <div className="org-po-hint org-vr-setup__none" data-testid="setup-nothing">
            <p>Every upcoming event&apos;s venue already has a checklist. Schedule a new event first, then set up its venue&apos;s checklist here.</p>
            <Link className="org-btn org-btn--secondary" to={`${organizerPath('competitions')}?new=event`}>
              Create Event
            </Link>
          </div>
        ) : (
          event && (
            <p className="org-po-hint" data-testid="setup-event">
              <strong>{event.venue}</strong> · {eventLine(event)}
              {options && options.eventsTotal > events.length && ` (showing the first ${events.length} of ${options.eventsTotal} events)`}
            </p>
          )
        )}

        {options && !nothingToSetUp && (
          <>
            <fieldset className="org-vr-setup__checks" aria-describedby={errors.checks ? `${id}-checks-error` : undefined}>
              <legend>
                Checklist <span className="org-vr-setup__count">({included.length} selected)</span>
              </legend>
              <ul className="org-vr-setup__list" data-testid="setup-checks">
                {items.map((item) => (
                  <li key={item.key} className="org-vr-setup__item">
                    <label className="org-vr-setup__include">
                      <input type="checkbox" checked={item.included} onChange={(e) => change(item.key, { included: e.target.checked })} />
                      <span>{item.title}</span>
                    </label>
                    <label className="org-vr-setup__critical">
                      <input
                        type="checkbox"
                        checked={item.critical}
                        disabled={!item.included}
                        onChange={(e) => change(item.key, { critical: e.target.checked })}
                        aria-label={`${item.title} is safety-critical`}
                      />
                      <span aria-hidden="true">Critical</span>
                    </label>
                    {item.custom && (
                      <button type="button" className="org-icon-button" onClick={() => setItems((prev) => prev.filter((i) => i.key !== item.key))} aria-label={`Remove ${item.title}`}>
                        <X size={18} aria-hidden="true" />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
              {errors.checks && (
                <p className="org-form__error" id={`${id}-checks-error`}>
                  {errors.checks}
                </p>
              )}
              <div className="org-vr-setup__add">
                <label className="visually-hidden" htmlFor={`${id}-add`}>
                  Add a check
                </label>
                <input
                  id={`${id}-add`}
                  value={newTitle}
                  maxLength={200}
                  placeholder="Add a check, e.g. Police permission letter"
                  onChange={(e) => setNewTitle(e.target.value)}
                  onKeyDown={addOnEnter}
                  {...invalid('add')}
                />
                <label className="org-vr-setup__critical">
                  <input type="checkbox" checked={newCritical} onChange={(e) => setNewCritical(e.target.checked)} />
                  <span>Critical</span>
                </label>
                <button type="button" className="org-btn org-btn--secondary" onClick={addCheck}>
                  <Plus size={18} aria-hidden="true" />
                  Add
                </button>
              </div>
              {errors.add && (
                <p className="org-form__error" id={`${id}-add-error`}>
                  {errors.add}
                </p>
              )}
            </fieldset>

            <Field id={`${id}-due`} label="Checks due by (optional)" error={errors.due}>
              <input id={`${id}-due`} type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} {...invalid('due')} />
            </Field>
            <p className="org-po-hint">
              {event ? `The due time is local to the event (${event.timeZone.replace(/_/g, ' ')}). ` : ''}
              Every check is shared with you. The venue submits evidence for each check, and you review it on this page.
            </p>
          </>
        )}
      </DialogFrame>
    </Dialog>
  )
}
