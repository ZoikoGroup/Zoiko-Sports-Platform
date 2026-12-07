/**
 * Participating Organizations: "Add Organization", "Send Invite" and an organization's details.
 * The forms send to the server and show its answer; until participation exists (backend P5.4,
 * P12.3) the answer is that saving isn't available yet, and nothing is kept in the browser.
 */
import { ArrowRight, BadgeCheck, CalendarClock, MapPin, X } from 'lucide-react'
import { useId, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { StadiumIcon } from '../../../components/icons'
import type { NewParticipantOrganization, OrganizationType, ParticipantInvite } from '../api/types'
import { Dialog } from '../components/Dialog'
import { DialogFrame, Field } from '../components/FormDialog'
import { useSubmission } from '../components/useSubmission'
import { COUNTRIES } from '../countries'
import { formatLocalDateTime, REGION_LABELS } from '../format'
import { organizerPath } from '../navigation'
import { placeLabel, READINESS_LABELS, venueTone } from '../venues/readiness'
import { countryLabel, ORGANIZATION_TYPES, STATUS_LABELS, TYPE_LABELS, type DirectoryOrganization } from './participants'

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** Competitions the organizer runs, as the forms offer them (from live data). */
export interface CompetitionOption {
  id: string
  name: string
}

interface AddProps {
  open: boolean
  competitions: CompetitionOption[]
  onClose: () => void
  onAdd: (input: NewParticipantOrganization) => Promise<void>
}

export function AddOrganizationDialog({ open, competitions, onClose, onAdd }: AddProps) {
  const id = useId()
  const [name, setName] = useState('')
  const [type, setType] = useState<OrganizationType>('club')
  const [country, setCountry] = useState(COUNTRIES[0]?.code ?? 'US')
  const [competitionId, setCompetitionId] = useState('')
  const [email, setEmail] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onAdd, reset)

  function reset() {
    setName('')
    setType('club')
    setCompetitionId('')
    setEmail('')
    setErrors({})
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next: Record<string, string> = {}
    const trimmed = name.trim()
    if (!trimmed) next.name = 'Enter the organization name.'
    else if (trimmed.length > 120) next.name = 'Use 120 characters or fewer.'
    if (email.trim() && !EMAIL.test(email.trim())) next.email = 'Enter a valid email address, or leave it empty.'
    setErrors(next)
    if (Object.keys(next).length) {
      event.currentTarget.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    void submission.submit({ name: trimmed, type, country, competitionId: competitionId || null, contactEmail: email.trim() || null })
  }

  const close = () => {
    reset()
    submission.clearError()
    onClose()
  }

  return (
    <Dialog open={open} onClose={close} labelledBy={`${id}-title`}>
      <DialogFrame titleId={`${id}-title`} title="Add Organization" onClose={close} onSubmit={submit} submitLabel="Add Organization" saving={submission.saving} error={submission.error}>
        <Field id={`${id}-name`} label="Organization name" error={errors.name}>
          <input id={`${id}-name`} value={name} maxLength={160} onChange={(e) => setName(e.target.value)} aria-invalid={Boolean(errors.name)} aria-describedby={errors.name ? `${id}-name-error` : undefined} data-autofocus />
        </Field>
        <Field id={`${id}-type`} label="Organization type">
          <select id={`${id}-type`} value={type} onChange={(e) => setType(e.target.value as OrganizationType)}>
            {ORGANIZATION_TYPES.map((t) => (
              <option key={t} value={t}>
                {TYPE_LABELS[t]}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-country`} label="Country">
          <select id={`${id}-country`} value={country} onChange={(e) => setCountry(e.target.value as typeof country)}>
            {COUNTRIES.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-competition`} label="Competition (optional)">
          <select id={`${id}-competition`} value={competitionId} onChange={(e) => setCompetitionId(e.target.value)}>
            <option value="">Not linked yet</option>
            {competitions.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-email`} label="Contact email (optional)" error={errors.email}>
          <input id={`${id}-email`} type="email" value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? `${id}-email-error` : undefined} />
        </Field>
        <p className="org-po-hint">
          Adds a reference for an organization that is not on Zoiko Sports yet. It gets no access until it is invited and accepts.
        </p>
      </DialogFrame>
    </Dialog>
  )
}

interface InviteProps {
  open: boolean
  competitions: CompetitionOption[]
  onClose: () => void
  onInvite: (input: ParticipantInvite) => Promise<void>
}

export function SendInviteDialog({ open, competitions, onClose, onInvite }: InviteProps) {
  const id = useId()
  const [email, setEmail] = useState('')
  const [type, setType] = useState<OrganizationType>('club')
  const [chosen, setChosen] = useState('')
  const [message, setMessage] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onInvite, reset)
  const competitionId = competitions.some((c) => c.id === chosen) ? chosen : (competitions[0]?.id ?? '')

  function reset() {
    setEmail('')
    setType('club')
    setMessage('')
    setErrors({})
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!EMAIL.test(email.trim())) next.email = "Enter the email address of the organization's coordinator."
    if (!competitionId) next.competition = 'Choose the competition to invite them to.'
    setErrors(next)
    if (Object.keys(next).length) {
      event.currentTarget.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
      return
    }
    void submission.submit({ email: email.trim(), type, competitionId, message: message.trim() || null })
  }

  const close = () => {
    reset()
    submission.clearError()
    onClose()
  }

  return (
    <Dialog open={open} onClose={close} labelledBy={`${id}-title`}>
      <DialogFrame titleId={`${id}-title`} title="Send Invite" onClose={close} onSubmit={submit} submitLabel="Send Invite" saving={submission.saving} error={submission.error}>
        <Field id={`${id}-email`} label="Coordinator email" error={errors.email}>
          <input id={`${id}-email`} type="email" value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? `${id}-email-error` : undefined} data-autofocus />
        </Field>
        <Field id={`${id}-type`} label="Organization type">
          <select id={`${id}-type`} value={type} onChange={(e) => setType(e.target.value as OrganizationType)}>
            {ORGANIZATION_TYPES.map((t) => (
              <option key={t} value={t}>
                {TYPE_LABELS[t]}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-competition`} label="Competition" error={errors.competition}>
          <select
            id={`${id}-competition`}
            value={competitionId}
            onChange={(e) => setChosen(e.target.value)}
            aria-invalid={Boolean(errors.competition)}
            aria-describedby={errors.competition ? `${id}-competition-error` : undefined}
          >
            {competitions.length === 0 && <option value="">No competitions available</option>}
            {competitions.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-message`} label="Message (optional)">
          <textarea id={`${id}-message`} value={message} maxLength={500} rows={3} onChange={(e) => setMessage(e.target.value)} />
        </Field>
        <p className="org-po-hint">The invitation is not access: the organization takes part only once it accepts.</p>
      </DialogFrame>
    </Dialog>
  )
}

/* ----------------------------------------------------------- Details panel */

export function OrganizationDrawer({ organization, onClose }: { organization: DirectoryOrganization | null; onClose: () => void }) {
  const o = organization
  return (
    <Dialog open={Boolean(o)} onClose={onClose} labelledBy="po-drawer-title" variant="drawer">
      {o && (
        <div className="org-drawer" data-testid="po-drawer">
          <header className="org-drawer__head">
            <span className={`org-vr-tile org-vr-tile--${venueTone(o.id)}`} aria-hidden="true">
              <StadiumIcon size={26} />
            </span>
            <div className="org-drawer__heading">
              <h2 id="po-drawer-title">{o.name}</h2>
              <span className={`org-po-type org-po-type--${o.type}`}>{TYPE_LABELS[o.type]}</span>
            </div>
            <button type="button" className="org-icon-button" onClick={onClose} aria-label="Close details">
              <X size={22} aria-hidden="true" />
            </button>
          </header>

          <dl className="org-facts">
            <div>
              <dt>On Zoiko Sports</dt>
              <dd className="org-po-registered">
                {o.registered ? (
                  <>
                    <BadgeCheck size={16} aria-hidden="true" /> Registered organization
                  </>
                ) : (
                  'Reference only (not on Zoiko Sports yet)'
                )}
              </dd>
            </div>
            <div>
              <dt>Location</dt>
              <dd>{o.region ? `${countryLabel(o.country) ?? '—'} · ${REGION_LABELS[o.region]}` : (countryLabel(o.country) ?? 'Not known')}</dd>
            </div>
            <div>
              <dt>Competitions</dt>
              <dd>{o.competitions.length ? o.competitions.map((c) => c.name).join(', ') : 'None yet'}</dd>
            </div>
            <div>
              <dt>Participation status</dt>
              <dd>{o.status ? STATUS_LABELS[o.status] : 'Not available yet'}</dd>
            </div>
            <div>
              <dt>Primary contact</dt>
              <dd>{o.contact ? `${o.contact.name} · ${o.contact.email}` : 'Not shared with you'}</dd>
            </div>
          </dl>

          {o.type === 'venue' && (
            <section aria-labelledby="po-drawer-events">
              <h3 id="po-drawer-events" className="org-drawer__section">
                Events hosted <span>({o.hosted.length})</span>
              </h3>
              {o.hosted.length === 0 ? (
                <p className="org-drawer__empty">No events hosted yet.</p>
              ) : (
                <ul className="org-drawer__list org-po-hosted" data-testid="po-hosted">
                  {o.hosted.map((h) => {
                    const { date, time } = formatLocalDateTime(h.startsAt, h.timeZone)
                    return (
                      <li key={h.id}>
                        <CalendarClock size={20} aria-hidden="true" className="org-po-hosted__icon" />
                        <span className="org-drawer__item">
                          <strong>{h.event}</strong>
                          <span>
                            {date}, {time}
                          </span>
                          <span>
                            <MapPin size={13} aria-hidden="true" /> {placeLabel(h)}
                          </span>
                        </span>
                        <Link className={`org-status org-status--vr-${h.status}`} to={`${organizerPath('venues')}?venue=${encodeURIComponent(h.id)}`}>
                          {READINESS_LABELS[h.status]}
                        </Link>
                      </li>
                    )
                  })}
                </ul>
              )}
            </section>
          )}

          <footer className="org-drawer__actions org-vr-drawer__links">
            {o.type === 'venue' && o.hosted.length > 0 && (
              <Link className="org-btn org-btn--secondary" to={`${organizerPath('event-day')}?event=${encodeURIComponent(o.hosted[0].eventId)}`}>
                Event-Day Coordination <ArrowRight size={18} aria-hidden="true" />
              </Link>
            )}
            {o.type === 'venue' && (
              <Link className="org-btn org-btn--secondary" to={organizerPath('venues')}>
                Venues &amp; Readiness <ArrowRight size={18} aria-hidden="true" />
              </Link>
            )}
          </footer>
        </div>
      )}
    </Dialog>
  )
}
