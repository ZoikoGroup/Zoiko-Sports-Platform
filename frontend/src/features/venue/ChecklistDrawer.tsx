import { CircleAlert, CircleCheck, Clock, Lock, ShieldAlert, TriangleAlert, Upload, X, type LucideIcon } from 'lucide-react'
import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { describeError, useResource } from '../../api/resource'
import { useAuth } from '../../auth/AuthContext'
import { hasPermission } from '../../auth/roles'
import { Dialog } from '../organizer/components/Dialog'
import { formatLocalDateTime } from '../organizer/format'
import { STATUS_LABELS, statusClass, venueApi, type VenueCheck, type VenueChecklist } from './api'

const LOAD_FAILED = "We couldn't load this checklist. Please try again."

const CHECK_ICONS: Record<VenueCheck['state'], LucideIcon> = {
  complete: CircleCheck,
  pending: Clock,
  attention: TriangleAlert,
}

interface Props {
  /** The readiness record to show (?event=…), or null when closed. */
  readinessId: string | null
  onClose: () => void
  /** After the server accepted evidence: announce it and refresh the page behind. */
  onSubmitted: (message: string) => Promise<void>
}

/** One check's "Submit evidence" form: a title for now (file upload comes with backend P12.8). */
function EvidenceForm({ check, onSubmit, onCancel }: { check: VenueCheck; onSubmit: (title: string) => Promise<void>; onCancel: () => void }) {
  const id = useId()
  const [title, setTitle] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const field = useRef<HTMLInputElement>(null)

  // The form opens inside an open dialog: focus its field (the dialog only autofocuses on open).
  useEffect(() => field.current?.focus(), [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!title.trim()) {
      setError('Describe the evidence, e.g. “Fire NOC 2026, valid to March 2027”.')
      field.current?.focus()
      return
    }
    setSaving(true)
    setError(null)
    try {
      await onSubmit(title)
    } catch (failure) {
      setError(describeError(failure, "We couldn't submit this evidence. Please try again."))
      setSaving(false)
    }
  }

  return (
    <form className="vn-evidence" onSubmit={submit} noValidate data-testid="evidence-form">
      <label htmlFor={`${id}-title`}>Evidence for “{check.title}”</label>
      <div className="vn-evidence__row">
        <input
          id={`${id}-title`}
          ref={field}
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="e.g. Fire NOC 2026, valid to March 2027"
          aria-invalid={error !== null}
          aria-describedby={error ? `${id}-error` : undefined}
        />
        <button type="submit" className="org-btn org-btn--primary" disabled={saving}>
          {saving ? 'Submitting…' : 'Submit'}
        </button>
        <button type="button" className="org-btn org-btn--secondary" onClick={onCancel}>
          Cancel
        </button>
      </div>
      {error && (
        <p className="org-form__error" id={`${id}-error`} role="alert">
          <CircleAlert size={18} aria-hidden="true" /> {error}
        </p>
      )}
    </form>
  )
}

function CheckRow({ check, timeZone, canSubmit, open, onOpen, onClose, onSubmit }: {
  check: VenueCheck
  timeZone: string
  canSubmit: boolean
  open: boolean
  onOpen: () => void
  onClose: () => void
  onSubmit: (title: string) => Promise<void>
}) {
  const Icon = CHECK_ICONS[check.state]
  const due = check.dueAt ? formatLocalDateTime(check.dueAt, timeZone) : null
  return (
    <li className="vn-check" data-testid="vn-check">
      <div className="vn-check__head">
        <Icon className={`org-vr-checks__icon org-vr-checks__icon--${check.state}`} size={20} aria-hidden="true" />
        <span className="vn-check__title">
          <strong>{check.title}</strong>
          <span className="vn-check__tags">
            {check.critical && (
              <span className="vn-tag vn-tag--critical">
                <ShieldAlert size={14} aria-hidden="true" /> Critical
              </span>
            )}
            {!check.shared && (
              <span className="vn-tag" title="Only your venue sees this check">
                <Lock size={14} aria-hidden="true" /> Private
              </span>
            )}
            {due && (
              <span className="vn-tag">
                Due {due.date}, {due.time}
              </span>
            )}
            <span className="vn-tag">{check.evidenceItems === 1 ? '1 evidence item' : `${check.evidenceItems} evidence items`}</span>
          </span>
        </span>
        <span className={`org-status org-status--check-${check.state}`}>{check.label}</span>
      </div>
      {check.note && (
        <p className="org-info org-info--attention vn-check__note" role="note">
          <TriangleAlert size={18} aria-hidden="true" /> Organizer: {check.note}
        </p>
      )}
      {canSubmit && check.canSubmit && !open && (
        <button type="button" className="org-btn org-btn--secondary vn-check__submit" onClick={onOpen} aria-label={`Submit evidence for ${check.title}`}>
          <Upload size={18} aria-hidden="true" /> {check.label === 'Submitted' ? 'Add evidence' : 'Submit evidence'}
        </button>
      )}
      {open && <EvidenceForm check={check} onSubmit={onSubmit} onCancel={onClose} />}
    </li>
  )
}

function Checklist({ record, onClose, onSubmitted, refresh }: {
  record: VenueChecklist
  onClose: () => void
  onSubmitted: (message: string) => Promise<void>
  refresh: () => Promise<unknown>
}) {
  const { session } = useAuth()
  const canSubmit = hasPermission(session, 'readiness.submit')
  const [openCheck, setOpenCheck] = useState<string | null>(null)
  const when = formatLocalDateTime(record.startsAt, record.timeZone)

  async function submit(check: VenueCheck, title: string) {
    await venueApi.submitEvidence(check.id, title)
    setOpenCheck(null)
    await Promise.all([refresh(), onSubmitted(`Evidence submitted for ${check.title}.`)])
  }

  return (
    <div className="org-drawer" data-testid="vn-checklist">
      <header className="org-drawer__head">
        <div className="org-drawer__heading">
          <h2 id="vn-drawer-title">{record.event}</h2>
          <span className={statusClass(record.status)}>{STATUS_LABELS[record.status]}</span>
        </div>
        <button type="button" className="org-icon-button" onClick={onClose} aria-label="Close checklist">
          <X size={22} aria-hidden="true" />
        </button>
      </header>

      {record.issue && (
        <p className="org-info org-info--attention" role="note">
          <TriangleAlert size={20} aria-hidden="true" />
          {record.issue}
        </p>
      )}

      <dl className="org-facts">
        <div>
          <dt>Competition</dt>
          <dd>{record.competition}</dd>
        </div>
        <div>
          <dt>Organizer</dt>
          <dd>{record.organizer}</dd>
        </div>
        <div>
          <dt>Local time</dt>
          <dd>
            {when.date}, {when.time}
          </dd>
        </div>
        <div>
          <dt>Checks complete</dt>
          <dd>{record.checks ? `${record.checks.complete} of ${record.checks.total}` : 'No checks yet'}</dd>
        </div>
      </dl>

      <section aria-labelledby="vn-drawer-checks">
        <h3 id="vn-drawer-checks" className="org-drawer__section">
          Checklist <span>({record.checkList.length})</span>
        </h3>
        <ul className="vn-checks">
          {record.checkList.map((check) => (
            <CheckRow
              key={check.id}
              check={check}
              timeZone={record.timeZone}
              canSubmit={canSubmit}
              open={openCheck === check.id}
              onOpen={() => setOpenCheck(check.id)}
              onClose={() => setOpenCheck(null)}
              onSubmit={(title) => submit(check, title)}
            />
          ))}
        </ul>
      </section>

      {record.requests.length > 0 && (
        <section aria-labelledby="vn-drawer-requests">
          <h3 id="vn-drawer-requests" className="org-drawer__section">
            Update requests
          </h3>
          <ul className="vn-requests__list">
            {record.requests.map((r) => (
              <li key={r.id}>
                <p className="vn-requests__message">“{r.message}”</p>
                <p className="vn-requests__meta">
                  {r.organizer} · {formatLocalDateTime(r.createdAt, record.timeZone).date}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

/** The checklist of one event, in a side panel: every check, and evidence submission. */
export function ChecklistDrawer({ readinessId, onClose, onSubmitted }: Props) {
  const load = useCallback(
    async (signal: AbortSignal): Promise<{ id: string | null; record: VenueChecklist | null }> => {
      if (!readinessId) return { id: null, record: null }
      try {
        return { id: readinessId, record: await venueApi.checklist(readinessId, signal) }
      } catch (failure) {
        // Another venue's record, a cancelled event's or a mistyped link: nothing to open.
        if (failure instanceof ApiError && failure.status === 404) return { id: readinessId, record: null }
        throw failure
      }
    },
    [readinessId],
  )
  const state = useResource(load, LOAD_FAILED)
  const current = state.status === 'ready' && state.data.id === readinessId ? state.data : null
  const record = current?.record ?? null
  const notFound = current !== null && current.record === null

  return (
    <Dialog open={readinessId !== null && !notFound} onClose={onClose} labelledBy="vn-drawer-title" variant="drawer">
      {record ? (
        <Checklist record={record} onClose={onClose} onSubmitted={onSubmitted} refresh={() => state.refresh({ quiet: true })} />
      ) : (
        <div className="org-drawer">
          <header className="org-drawer__head">
            <h2 id="vn-drawer-title">Checklist</h2>
            <button type="button" className="org-icon-button" onClick={onClose} aria-label="Close checklist">
              <X size={22} aria-hidden="true" />
            </button>
          </header>
          {state.status === 'error' ? (
            <p className="org-drawer__empty" role="alert">
              {state.error}{' '}
              <button type="button" className="org-card__link" onClick={state.reload}>
                Try again
              </button>
            </p>
          ) : (
            <p className="org-drawer__empty" role="status">
              Loading the checklist…
            </p>
          )}
        </div>
      )}
    </Dialog>
  )
}
