/**
 * Team & Access dialogs: invite a team member, decide an access request, a member's details
 * (change role, remove access) and the recent access activity. Every action is sent to the
 * server and shows its answer; until Team & Access exists (backend P12.3) that answer is that
 * the action isn't available yet. What the signed-in member may do follows their role's
 * permissions (invitation.manage, membership.manage); the server enforces the same rules.
 */
import { CircleAlert, Clock, ShieldCheck, X } from 'lucide-react'
import { useId, useState, type FormEvent, type ReactNode } from 'react'
import type { AccessActivityItem, AccessDecision, AccessRequest, CompetitionOption, TeamInvite, TeamMember, TeamRole } from '../api/types'
import { Dialog } from '../components/Dialog'
import { DialogFrame, Field } from '../components/FormDialog'
import { useSubmission } from '../components/useSubmission'
import { formatAgo, formatRelativeDay, initials } from '../format'
import { dueText, EMAIL, MEMBER_STATUS_LABELS, regionText, REQUEST_TITLES } from './team'

const NAME_MAX = 120
const MESSAGE_MAX = 500

/** A dialog without a form: a title, its content and a Close button. */
function InfoFrame({ titleId, title, onClose, children }: { titleId: string; title: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="org-form">
      <header className="org-form__head">
        <h2 id={titleId}>{title}</h2>
        <button type="button" className="org-icon-button" onClick={onClose} aria-label="Close">
          <X size={22} aria-hidden="true" />
        </button>
      </header>
      {children}
      <footer className="org-form__actions">
        <button type="button" className="org-btn org-btn--secondary" onClick={onClose}>
          Close
        </button>
      </footer>
    </div>
  )
}

/** Why the signed-in member can't take an action: their role, from the server. */
function RoleNotice({ children }: { children: ReactNode }) {
  return (
    <p className="org-banner org-banner--info" data-testid="ta-role-notice">
      <ShieldCheck size={20} aria-hidden="true" />
      <span>{children}</span>
    </p>
  )
}

/* ------------------------------------------------------------ Invite */

interface InviteProps {
  open: boolean
  /** The role grants invitation.manage. */
  canInvite: boolean
  /** The signed-in member's role and organization, for the notice when they can't invite. */
  roleName: string
  organization: string
  /** Roles they may assign; empty while Team & Access is not connected. */
  roles: TeamRole[]
  rolesLive: boolean
  competitions: CompetitionOption[]
  competitionsNote: string | null
  onClose: () => void
  onInvite: (input: TeamInvite) => Promise<void>
}

export function InviteMemberDialog({ open, canInvite, roleName, organization, roles, rolesLive, competitions, competitionsNote, onClose, onInvite }: InviteProps) {
  const id = useId()
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [role, setRole] = useState('')
  const [scope, setScope] = useState<string[]>([])
  const [message, setMessage] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onInvite, reset)
  const roleCode = roles.some((r) => r.code === role) ? role : ''

  function reset() {
    setEmail('')
    setName('')
    setRole('')
    setScope([])
    setMessage('')
    setErrors({})
  }

  const close = () => {
    reset()
    submission.clearError()
    onClose()
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!EMAIL.test(email.trim())) next.email = 'Enter the email address to send the invitation to.'
    if (name.trim().length > NAME_MAX) next.name = `Keep the name to ${NAME_MAX} characters.`
    // Without the role catalogue (not connected) the server gives the answer instead.
    if (rolesLive && !roleCode) next.role = roles.length ? 'Choose the role to give them.' : 'Your role cannot assign any role here.'
    setErrors(next)
    if (Object.keys(next).length) {
      const form = event.currentTarget
      requestAnimationFrame(() => form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus())
      return
    }
    void submission.submit({
      email: email.trim(),
      name: name.trim() || null,
      role: roleCode,
      competitionIds: scope.filter((c) => competitions.some((o) => o.id === c)),
      message: message.trim() || null,
    })
  }

  const titleId = `${id}-title`
  return (
    <Dialog open={open} onClose={close} labelledBy={titleId}>
      {!canInvite ? (
        <InfoFrame titleId={titleId} title="Invite Team Member" onClose={close}>
          <RoleNotice>
            Your role, <strong>{roleName}</strong>, can&apos;t invite people to {organization || 'this organization'}. A member whose role manages access can send
            the invitation.
          </RoleNotice>
        </InfoFrame>
      ) : (
        <DialogFrame titleId={titleId} title="Invite Team Member" onClose={close} onSubmit={submit} submitLabel="Send Invitation" saving={submission.saving} error={submission.error}>
          <Field id={`${id}-email`} label="Email address" error={errors.email}>
            <input
              id={`${id}-email`}
              type="email"
              autoComplete="off"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={Boolean(errors.email)}
              aria-describedby={errors.email ? `${id}-email-error` : undefined}
              data-autofocus
            />
          </Field>
          <Field id={`${id}-name`} label="Name (optional)" error={errors.name}>
            <input id={`${id}-name`} value={name} maxLength={NAME_MAX + 20} onChange={(e) => setName(e.target.value)} aria-invalid={Boolean(errors.name)} aria-describedby={errors.name ? `${id}-name-error` : undefined} />
          </Field>
          <Field id={`${id}-role`} label="Role" error={errors.role}>
            <select
              id={`${id}-role`}
              value={roleCode}
              onChange={(e) => setRole(e.target.value)}
              disabled={!rolesLive}
              aria-invalid={Boolean(errors.role)}
              aria-describedby={errors.role ? `${id}-role-error` : `${id}-role-note`}
            >
              <option value="">{rolesLive ? 'Choose a role' : 'Roles load when Team & Access is connected'}</option>
              {roles.map((r) => (
                <option key={r.code} value={r.code}>
                  {r.name}
                </option>
              ))}
            </select>
            {!errors.role && (
              <p className="org-form__note" id={`${id}-role-note`}>
                You can give only the roles your own role may assign.
              </p>
            )}
          </Field>
          <fieldset className="org-ta-scope">
            <legend>Competitions</legend>
            {competitionsNote ? (
              <p className="org-form__note">{competitionsNote}</p>
            ) : competitions.length === 0 ? (
              <p className="org-form__note">You have no competitions yet: the invitation covers the whole organization.</p>
            ) : (
              <>
                <p className="org-form__note">Leave all unticked to cover every competition.</p>
                <div className="org-ta-scope__list">
                  {competitions.map((c) => (
                    <label key={c.id} className="org-ta-scope__option">
                      <input
                        type="checkbox"
                        checked={scope.includes(c.id)}
                        onChange={(e) => setScope((current) => (e.target.checked ? [...current, c.id] : current.filter((x) => x !== c.id)))}
                      />
                      {c.name}
                    </label>
                  ))}
                </div>
              </>
            )}
          </fieldset>
          <Field id={`${id}-message`} label="Message (optional)">
            <textarea id={`${id}-message`} value={message} maxLength={MESSAGE_MAX} rows={3} onChange={(e) => setMessage(e.target.value)} />
          </Field>
          <p className="org-po-hint org-ta-hint">The invitation is single-use and expires after 72 hours. Access starts only once it is accepted.</p>
        </DialogFrame>
      )}
    </Dialog>
  )
}

/* ---------------------------------------------------- Access request */

interface RequestProps {
  request: AccessRequest | null
  /** The role grants membership.manage. */
  canDecide: boolean
  roleName: string
  onClose: () => void
  onDecide: (requestId: string, decision: AccessDecision) => Promise<void>
}

export function AccessRequestDialog({ request, canDecide, roleName, onClose, onDecide }: RequestProps) {
  const id = useId()
  const [note, setNote] = useState('')
  const [choice, setChoice] = useState<boolean | null>(null)
  const submission = useSubmission((decision: AccessDecision) => (request ? onDecide(request.id, decision) : Promise.resolve()), () => setNote(''))

  const close = () => {
    setNote('')
    setChoice(null)
    submission.clearError()
    onClose()
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const approve = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'approve'
    setChoice(approve)
    void submission.submit({ approve, note: note.trim() || null })
  }

  const titleId = `${id}-title`
  const title = request ? REQUEST_TITLES[request.kind] : 'Access request'
  const facts = request && (
    <dl className="org-facts">
      <div>
        <dt>Person</dt>
        <dd>{request.person}</dd>
      </div>
      <div>
        <dt>Scope</dt>
        <dd>{request.scope}</dd>
      </div>
      <div className="org-ta-facts__wide">
        <dt>Due</dt>
        <dd>{dueText(request.dueAt, request.timeZone)}</dd>
      </div>
    </dl>
  )

  return (
    <Dialog open={request !== null} onClose={close} labelledBy={titleId}>
      {request &&
        (!canDecide ? (
          <InfoFrame titleId={titleId} title={title} onClose={close}>
            {facts}
            <RoleNotice>
              Your role, <strong>{roleName}</strong>, can&apos;t decide access requests. A member whose role manages access decides it.
            </RoleNotice>
          </InfoFrame>
        ) : (
          <form className="org-form" onSubmit={submit} noValidate aria-busy={submission.saving}>
            <header className="org-form__head">
              <h2 id={titleId}>{title}</h2>
              <button type="button" className="org-icon-button" onClick={close} aria-label="Close">
                <X size={22} aria-hidden="true" />
              </button>
            </header>
            {facts}
            <div className="org-form__field">
              <label htmlFor={`${id}-note`}>Note (optional)</label>
              <textarea id={`${id}-note`} value={note} maxLength={MESSAGE_MAX} rows={3} onChange={(e) => setNote(e.target.value)} data-autofocus />
            </div>
            {submission.error && (
              <p className="org-banner org-banner--critical" role="alert">
                <CircleAlert size={20} aria-hidden="true" />
                <span>{submission.error}</span>
              </p>
            )}
            <footer className="org-form__actions">
              <button type="submit" value="decline" className="org-btn org-btn--secondary" disabled={submission.saving}>
                {submission.saving && choice === false ? 'Saving…' : 'Decline'}
              </button>
              <button type="submit" value="approve" className="org-btn org-btn--primary" disabled={submission.saving}>
                {submission.saving && choice === true ? 'Saving…' : 'Approve'}
              </button>
            </footer>
          </form>
        ))}
    </Dialog>
  )
}

/* ------------------------------------------------------ Member details */

interface MemberProps {
  member: TeamMember | null
  canManage: boolean
  canInvite: boolean
  roles: TeamRole[]
  onClose: () => void
  onChangeRole: (memberId: string, role: string) => Promise<void>
  onRemove: (memberId: string) => Promise<void>
}

export function MemberDrawer({ member, canManage, canInvite, roles, onClose, onChangeRole, onRemove }: MemberProps) {
  const [role, setRole] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)
  const change = useSubmission((code: string) => (member ? onChangeRole(member.id, code) : Promise.resolve()), () => setRole(null))
  const remove = useSubmission((id: string) => onRemove(id), () => setConfirming(false))
  const m = member
  const chosen = role ?? m?.role.code ?? ''
  const invited = m?.status === 'invited'
  const canEnd = invited ? canInvite : canManage

  const close = () => {
    setRole(null)
    setConfirming(false)
    change.clearError()
    remove.clearError()
    onClose()
  }

  return (
    <Dialog open={Boolean(m)} onClose={close} labelledBy="ta-drawer-title" variant="drawer">
      {m && (
        <div className="org-drawer" data-testid="ta-drawer">
          <header className="org-drawer__head">
            <span className="org-ta-avatar org-ta-avatar--lg" aria-hidden="true">
              {initials(m.name || m.email)}
            </span>
            <div className="org-drawer__heading">
              <h2 id="ta-drawer-title">{m.name || m.email}</h2>
              <span className={`org-ta-status org-ta-status--${m.status}`}>{MEMBER_STATUS_LABELS[m.status]}</span>
            </div>
            <button type="button" className="org-icon-button" onClick={close} aria-label="Close details">
              <X size={22} aria-hidden="true" />
            </button>
          </header>
          <dl className="org-facts">
            <div className="org-ta-facts__wide">
              <dt>Email</dt>
              <dd className="org-ta-break">{m.email}</dd>
            </div>
            <div>
              <dt>Role</dt>
              <dd>{m.role.name}</dd>
            </div>
            <div>
              <dt>Permission group</dt>
              <dd>{m.group?.name ?? 'None'}</dd>
            </div>
            <div>
              <dt>Region</dt>
              <dd>{regionText(m.regions)}</dd>
            </div>
            <div>
              <dt>Access ends</dt>
              <dd>{m.expiresAt ? formatRelativeDay(m.expiresAt) : 'No end date'}</dd>
            </div>
            <div className="org-ta-facts__wide">
              <dt>Competitions</dt>
              <dd>{m.competitions.length ? m.competitions.map((c) => c.name).join(', ') : 'All competitions'}</dd>
            </div>
          </dl>

          {canManage && !invited && (
            <form
              className="org-ta-drawer__form"
              onSubmit={(e) => {
                e.preventDefault()
                if (chosen && chosen !== m.role.code) void change.submit(chosen)
              }}
            >
              <label htmlFor="ta-drawer-role">Change role</label>
              <div className="org-ta-drawer__row">
                <select id="ta-drawer-role" value={chosen} onChange={(e) => setRole(e.target.value)} disabled={roles.length === 0}>
                  {!roles.some((r) => r.code === m.role.code) && <option value={m.role.code}>{m.role.name}</option>}
                  {roles.map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.name}
                    </option>
                  ))}
                </select>
                <button type="submit" className="org-btn org-btn--secondary" disabled={change.saving || chosen === m.role.code}>
                  {change.saving ? 'Saving…' : 'Save role'}
                </button>
              </div>
              {change.error && (
                <p className="org-form__error" role="alert">
                  {change.error}
                </p>
              )}
            </form>
          )}

          {canEnd && (
            <div className="org-drawer__actions">
              {confirming ? (
                <>
                  <p className="org-ta-drawer__confirm">{invited ? 'Withdraw this invitation? The link stops working at once.' : `End ${m.name || m.email}'s access? It stops at once.`}</p>
                  <button type="button" className="org-btn org-btn--secondary" onClick={() => setConfirming(false)}>
                    Keep
                  </button>
                  <button type="button" className="org-btn org-btn--danger" disabled={remove.saving} onClick={() => void remove.submit(m.id)}>
                    {remove.saving ? 'Saving…' : invited ? 'Withdraw invitation' : 'Remove access'}
                  </button>
                </>
              ) : (
                <button type="button" className="org-btn org-btn--secondary" onClick={() => setConfirming(true)}>
                  {invited ? 'Withdraw invitation' : 'Remove access'}
                </button>
              )}
              {remove.error && (
                <p className="org-form__error" role="alert">
                  {remove.error}
                </p>
              )}
            </div>
          )}
          {!canManage && !canEnd && <p className="org-drawer__empty">Your role can see this member but not change their access.</p>}
        </div>
      )}
    </Dialog>
  )
}

/* -------------------------------------------------- Access activity */

interface ActivityProps {
  open: boolean
  items: AccessActivityItem[]
  onClose: () => void
}

export function AccessActivityDialog({ open, items, onClose }: ActivityProps) {
  const id = useId()
  return (
    <Dialog open={open} onClose={onClose} labelledBy={`${id}-title`}>
      <InfoFrame titleId={`${id}-title`} title="Recent Access Activity" onClose={onClose}>
        {items.length === 0 ? (
          <p className="org-drawer__empty">No invitations or membership changes yet.</p>
        ) : (
          <ul className="org-ta-activity" data-testid="ta-activity-list">
            {items.slice(0, 20).map((item) => (
              <li key={item.id}>
                <Clock size={16} aria-hidden="true" />
                <span>{item.summary}</span>
                <time dateTime={item.at} title={formatRelativeDay(item.at)}>
                  {formatAgo(item.at)}
                </time>
              </li>
            ))}
          </ul>
        )}
      </InfoFrame>
    </Dialog>
  )
}
