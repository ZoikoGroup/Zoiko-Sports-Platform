import { ArrowRight, Check, CircleAlert, CircleCheck, Clock, RefreshCw, Send, TriangleAlert, Undo2, X } from 'lucide-react'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { describeError } from '../../../api/resource'
import { StadiumIcon } from '../../../components/icons'
import type { ReadinessCheck, VenueReadiness } from '../api/types'
import { Dialog } from '../components/Dialog'
import { formatLocalDateTime, REGION_LABELS } from '../format'
import { organizerPath } from '../navigation'
import { awaitsReview, placeLabel, READINESS_LABELS, venueTone } from './readiness'

/** The reviewer's reason when a check is sent back (backend NOTE_LIMIT). */
const NOTE_LIMIT = 300

export interface CheckReview {
  accepted: boolean
  note?: string
}

const CHECK_ICONS: Record<ReadinessCheck['state'], typeof CircleCheck> = {
  complete: CircleCheck,
  pending: Clock,
  attention: TriangleAlert,
}

/** The checks' read (GET /api/v1/venue-readiness/{id}/): still loading, loaded, or failed with a message. */
export type ChecksState = 'loading' | 'ready' | { error: string }

interface VenueDrawerProps {
  /** A record is selected (?venue=…): the panel opens at once, before its details arrive. */
  open: boolean
  /** The record: its details once read, else the queue row while they load, else null. */
  venue: VenueReadiness | null
  /** Where the checks' read is; the facts above them show as soon as the row is known. */
  checks: ChecksState
  onRetryChecks: () => void
  /** Put the cursor in the request-an-update message (opened from "Request an update"). */
  focusRequest?: boolean
  /** The active role may ask the venue for an update; otherwise the form is not shown. */
  canRequest?: boolean
  /** The active role may accept or send back submitted checks (readiness.review). */
  canReview?: boolean
  /** A submitted check whose review actions get the focus (opened from Event-Day's "Review"). */
  focusReview?: string | null
  onClose: () => void
  /** Sends the request to the server; resolves when it is accepted. */
  onRequestUpdate: (venue: VenueReadiness, message: string) => Promise<void>
  /** Sends the review to the server; resolves once it is saved and the page refreshed. */
  onReview: (venue: VenueReadiness, check: ReadinessCheck, review: CheckReview) => Promise<void>
}

/** Side panel with one venue's readiness for one event: facts, checklist with reviews, and a request for an update. */
export function VenueDrawer({ open, venue, ...rest }: VenueDrawerProps) {
  return (
    <Dialog open={open} onClose={rest.onClose} labelledBy="vr-drawer-title" variant="drawer">
      {venue ? (
        <VenueDetails key={venue.id} venue={venue} {...rest} />
      ) : (
        open && <DrawerPlaceholder checks={rest.checks} onRetry={rest.onRetryChecks} onClose={rest.onClose} />
      )}
    </Dialog>
  )
}

/** The panel before anything about the record is known (it is not among the queue rows on screen). */
function DrawerPlaceholder({ checks, onRetry, onClose }: { checks: ChecksState; onRetry: () => void; onClose: () => void }) {
  return (
    <div className="org-drawer" data-testid="venue-drawer" aria-busy={checks === 'loading'}>
      <header className="org-drawer__head">
        <div className="org-drawer__heading">
          <h2 id="vr-drawer-title">Venue readiness</h2>
        </div>
        <button type="button" className="org-icon-button" onClick={onClose} aria-label="Close details">
          <X size={22} aria-hidden="true" />
        </button>
      </header>
      <ChecksNotice checks={checks} onRetry={onRetry} />
    </div>
  )
}

/** "Loading checks…", or why they could not be read with a retry; nothing once they are loaded. */
function ChecksNotice({ checks, onRetry }: { checks: ChecksState; onRetry: () => void }) {
  if (checks === 'loading') {
    return (
      <p className="org-drawer__empty" role="status" data-testid="venue-checks-loading">
        Loading readiness checks…
      </p>
    )
  }
  if (checks === 'ready') return null
  return (
    <div className="org-form__error" role="alert">
      <CircleAlert size={18} aria-hidden="true" /> {checks.error}{' '}
      <button type="button" className="org-card__link org-card__link--button" onClick={onRetry}>
        <RefreshCw size={16} aria-hidden="true" /> Try again
      </button>
    </div>
  )
}

function VenueDetails({ venue: v, checks, onRetryChecks, focusRequest = false, canRequest = false, canReview = false, focusReview = null, onClose, onRequestUpdate, onReview }: { venue: VenueReadiness } & Omit<VenueDrawerProps, 'venue' | 'open'>) {
  const [message, setMessage] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const id = useId()
  const messageField = useRef<HTMLTextAreaElement>(null)
  const { date, time } = formatLocalDateTime(v.startsAt, v.timeZone)

  // The panel may open before the record is known; focus the message once the form exists.
  useEffect(() => {
    if (focusRequest) messageField.current?.focus()
  }, [focusRequest])

  async function submit(event: FormEvent) {
    event.preventDefault()
    const text = message.trim()
    if (!text) {
      setError('Say what the venue should update.')
      return
    }
    setSending(true)
    setError(null)
    try {
      await onRequestUpdate(v, text)
      setSent(true)
      setMessage('')
    } catch (failure) {
      setError(describeError(failure, "We couldn't send this request. Please try again."))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="org-drawer" data-testid="venue-drawer" aria-busy={checks === 'loading'}>
      <header className="org-drawer__head">
        <span className={`org-vr-tile org-vr-tile--${venueTone(v.venueId)}`} aria-hidden="true">
          <StadiumIcon size={26} />
        </span>
        <div className="org-drawer__heading">
          <h2 id="vr-drawer-title">{v.venue}</h2>
          <span className={`org-status org-status--vr-${v.status}`}>{READINESS_LABELS[v.status]}</span>
        </div>
        <button type="button" className="org-icon-button" onClick={onClose} aria-label="Close details">
          <X size={22} aria-hidden="true" />
        </button>
      </header>

      {v.issue && (
        <p className="org-info org-info--attention" role="note">
          <TriangleAlert size={20} aria-hidden="true" />
          {v.issue}
        </p>
      )}

      <dl className="org-facts">
        <div>
          <dt>Event</dt>
          <dd>{v.event}</dd>
        </div>
        <div>
          <dt>Competition</dt>
          <dd>{v.competition}</dd>
        </div>
        <div>
          <dt>Location</dt>
          <dd>
            {placeLabel(v)} · {REGION_LABELS[v.region]}
          </dd>
        </div>
        <div>
          <dt>Local time</dt>
          <dd>
            {date}, {time}
          </dd>
        </div>
        <div>
          <dt>Evidence</dt>
          <dd>{v.evidenceItems === 1 ? '1 item' : `${v.evidenceItems} items`}</dd>
        </div>
        <div>
          <dt>Checks complete</dt>
          <dd>{v.checks ? `${v.checks.complete} of ${v.checks.total}` : 'No checklist yet'}</dd>
        </div>
      </dl>

      <section aria-labelledby="vr-drawer-checks">
        <h3 id="vr-drawer-checks" className="org-drawer__section">
          Readiness checks {v.checkList && <span>({v.checkList.length})</span>}
        </h3>
        {checks !== 'ready' || !v.checkList ? (
          <ChecksNotice checks={checks === 'ready' ? 'loading' : checks} onRetry={onRetryChecks} />
        ) : v.checkList.length === 0 ? (
          <p className="org-drawer__empty">The venue hasn't shared its checklist for this event yet.</p>
        ) : (
          <ul className="org-drawer__list org-vr-checks" data-testid="venue-checks">
            {v.checkList.map((check) => {
              const Icon = CHECK_ICONS[check.state]
              return (
                <li key={check.id}>
                  <Icon className={`org-vr-checks__icon org-vr-checks__icon--${check.state}`} size={20} aria-hidden="true" />
                  <span className="org-drawer__item">
                    <strong>{check.title}</strong>
                  </span>
                  <span className={`org-status org-status--check-${check.state}`}>{check.label}</span>
                  {canReview && awaitsReview(check) && (
                    <ReviewActions check={check} autoFocus={focusReview === check.id} onReview={(review) => onReview(v, check, review)} />
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </section>

      {canRequest && (
        <form className="org-vr-request" onSubmit={submit} noValidate>
          <h3 className="org-drawer__section">Request an update</h3>
          <div className={`org-form__field org-form__field--wide${error && !message.trim() ? ' is-invalid' : ''}`}>
            <label htmlFor={`${id}-message`}>Message to {v.venue}</label>
            <textarea
              id={`${id}-message`}
              ref={messageField}
              data-autofocus={focusRequest ? '' : undefined}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              rows={3}
              maxLength={500}
              placeholder="e.g. Please upload the signed safety inspection certificate."
              aria-invalid={error !== null && !message.trim()}
            />
          </div>
          {error && (
            <p className="org-form__error" role="alert">
              <CircleAlert size={18} aria-hidden="true" /> {error}
            </p>
          )}
          {sent && (
            <p className="org-vr-request__sent" role="status">
              <CircleCheck size={18} aria-hidden="true" /> Request sent. It appears in the venue's activity feed.
            </p>
          )}
          <footer className="org-drawer__actions">
            <button type="submit" className="org-btn org-btn--secondary" disabled={sending}>
              <Send size={18} aria-hidden="true" /> {sending ? 'Sending…' : 'Send request'}
            </button>
          </footer>
        </form>
      )}

      <footer className="org-drawer__actions org-vr-drawer__links">
        <Link className="org-btn org-btn--secondary" to={`${organizerPath('fixtures')}?competition=${v.competitionId}`}>
          Fixtures &amp; Schedule <ArrowRight size={18} aria-hidden="true" />
        </Link>
      </footer>
    </div>
  )
}

interface ReviewActionsProps {
  check: ReadinessCheck
  /** Focus "Accept" when the panel opens (Event-Day's "Review" link). */
  autoFocus: boolean
  onReview: (review: CheckReview) => Promise<void>
}

/** Accept a submitted check, or send it back to the venue with a reason (1–300 characters). */
function ReviewActions({ check, autoFocus, onReview }: ReviewActionsProps) {
  const [sendingBack, setSendingBack] = useState(false)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const id = useId()
  const noteField = useRef<HTMLTextAreaElement>(null)
  const acceptButton = useRef<HTMLButtonElement>(null)

  // Opened from Event-Day's "Review": the checks arrive after the panel opens, so focus here.
  useEffect(() => {
    if (autoFocus) acceptButton.current?.focus()
  }, [autoFocus])

  // "Request changes" opens the reason field and puts the cursor in it.
  useEffect(() => {
    if (sendingBack) noteField.current?.focus()
  }, [sendingBack])

  async function send(review: CheckReview) {
    setBusy(true)
    setError(null)
    try {
      await onReview(review)
    } catch (failure) {
      setError(describeError(failure, "We couldn't save this review. Please try again."))
    } finally {
      setBusy(false)
    }
  }

  function sendBack(event: FormEvent) {
    event.preventDefault()
    const reason = note.trim()
    if (!reason) {
      setError('Say what the venue should change.')
      return
    }
    void send({ accepted: false, note: reason })
  }

  return (
    <div className="org-vr-review" data-testid="check-review">
      {sendingBack ? (
        <form className="org-vr-request" onSubmit={sendBack} noValidate>
          <div className={`org-form__field org-form__field--wide${error && !note.trim() ? ' is-invalid' : ''}`}>
            <label htmlFor={`${id}-note`}>What should the venue change in “{check.title}”?</label>
            <textarea
              id={`${id}-note`}
              ref={noteField}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              rows={2}
              maxLength={NOTE_LIMIT}
              placeholder="e.g. The certificate is unsigned."
              aria-invalid={error !== null && !note.trim()}
            />
          </div>
          <div className="org-vr-review__buttons">
            <button type="submit" className="org-btn org-btn--secondary" disabled={busy}>
              <Undo2 size={18} aria-hidden="true" /> {busy ? 'Sending…' : 'Send back'}
            </button>
            <button
              type="button"
              className="org-btn org-btn--secondary"
              disabled={busy}
              onClick={() => {
                setSendingBack(false)
                setError(null)
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <div className="org-vr-review__buttons">
          <button
            type="button"
            ref={acceptButton}
            className="org-btn org-btn--secondary"
            data-autofocus={autoFocus ? '' : undefined}
            disabled={busy}
            onClick={() => void send({ accepted: true })}
            aria-label={`Accept ${check.title}`}
          >
            <Check size={18} aria-hidden="true" /> {busy ? 'Saving…' : 'Accept'}
          </button>
          <button
            type="button"
            className="org-btn org-btn--secondary"
            disabled={busy}
            onClick={() => {
              setSendingBack(true)
              setError(null)
            }}
            aria-label={`Request changes to ${check.title}`}
          >
            Request changes
          </button>
        </div>
      )}
      {error && (
        <p className="org-form__error" role="alert">
          <CircleAlert size={18} aria-hidden="true" /> {error}
        </p>
      )}
    </div>
  )
}
