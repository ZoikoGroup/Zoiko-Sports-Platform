/**
 * Team & Access dialogs: invite a team member, review an access request, ask for a role, confirm
 * your password, a member's details (change roles, resend or withdraw an invitation, transfer
 * ownership, remove access) and the recent access activity. Every action is sent to the server and
 * shows its answer (backend P12.16, P12.3). What the signed-in member may do follows their role's
 * permissions (invitation.manage, membership.manage), the server's per-member `manageable` and
 * per-request flags (D-058: owners give any role but ownership, access administrators only the
 * everyday roles; a privileged role from an owner waits for a second owner); the server enforces
 * the same rules.
 */
import { CircleAlert, Clock, ShieldCheck, X } from 'lucide-react'
import { useId, useState, type FormEvent, type ReactNode } from 'react'
import type { AccessActivityItem, AccessAsk, AccessDecision, AccessRequest, TeamInvite, TeamMember, TeamRole } from '../api/types'
import { Dialog } from '../components/Dialog'
import { DialogFrame, Field } from '../components/FormDialog'
import { useSubmission } from '../components/useSubmission'
import { formatAgo, formatRelativeDay, initials } from '../format'
import { dueText, EMAIL, MEMBER_STATUS_LABELS, orderRoles, regionText, REQUEST_STATUS_LABELS, REQUEST_TITLES, requestScope, roleNames } from './team'

const NAME_MAX = 120
const MESSAGE_MAX = 500
const OWNER = 'org_owner'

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

function ErrorBanner({ error }: { error: string }) {
  return error ? (
    <p className="org-banner org-banner--critical" role="alert">
      <CircleAlert size={20} aria-hidden="true" />
      <span>{error}</span>
    </p>
  ) : null
}

/* ------------------------------------------------------- Role picker */

interface RolePickerProps {
  id: string
  legend: string
  /** Roles that can be ticked. */
  roles: TeamRole[]
  /** Roles held that the signed-in member can't give or take: shown ticked, unchangeable. */
  locked?: TeamRole[]
  selected: Set<string>
  onChange: (selected: Set<string>) => void
  disabled?: boolean
  error?: string
  /** Mark privileged roles: an owner's grant of one waits for a second owner. */
  showApproval?: boolean
}

/** Checkboxes for one or more roles; privileged ones say they need approval. */
function RolePicker({ id, legend, roles, locked = [], selected, onChange, disabled, error, showApproval = true }: RolePickerProps) {
  const toggle = (code: string) => {
    const next = new Set(selected)
    if (next.has(code)) next.delete(code)
    else next.add(code)
    onChange(next)
  }
  return (
    <fieldset className={`org-ta-scope${error ? ' is-invalid' : ''}`} aria-describedby={error ? `${id}-error` : undefined} data-testid="ta-role-picker">
      <legend>{legend}</legend>
      <div className="org-ta-scope__list org-ta-scope__list--roles">
        {locked.map((r) => (
          <label key={r.code} className="org-ta-scope__option">
            <input type="checkbox" checked disabled />
            {r.name}
            <span className="org-ta-tag">Kept</span>
          </label>
        ))}
        {roles.map((r) => (
          <label key={r.code} className="org-ta-scope__option">
            <input type="checkbox" checked={selected.has(r.code)} onChange={() => toggle(r.code)} disabled={disabled} aria-invalid={Boolean(error)} />
            {r.name}
            {showApproval && r.privileged && <span className="org-ta-tag org-ta-tag--approval">Needs approval</span>}
          </label>
        ))}
      </div>
      {error && (
        <p className="org-form__error" id={`${id}-error`}>
          {error}
        </p>
      )}
    </fieldset>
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
  onClose: () => void
  onInvite: (input: TeamInvite) => Promise<void>
}

export function InviteMemberDialog({ open, canInvite, roleName, organization, roles, rolesLive, onClose, onInvite }: InviteProps) {
  const id = useId()
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [message, setMessage] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const submission = useSubmission(onInvite, reset)
  const codes = orderRoles(selected, [], roles)
  const needsApproval = roles.some((r) => r.privileged && selected.has(r.code))

  function reset() {
    setEmail('')
    setName('')
    setSelected(new Set())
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
    if (rolesLive && !codes.length) next.roles = roles.length ? 'Choose at least one role to give them.' : 'Your role cannot assign any role here.'
    setErrors(next)
    if (Object.keys(next).length) {
      const form = event.currentTarget
      requestAnimationFrame(() => form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus())
      return
    }
    void submission.submit({
      email: email.trim(),
      name: name.trim() || null,
      roles: codes,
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
        <DialogFrame
          titleId={titleId}
          title="Invite Team Member"
          onClose={close}
          onSubmit={submit}
          submitLabel={needsApproval ? 'Ask for Approval' : 'Send Invitation'}
          saving={submission.saving}
          error={submission.error}
        >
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
          {rolesLive ? (
            <RolePicker id={`${id}-roles`} legend="Roles" roles={roles} selected={selected} onChange={setSelected} error={errors.roles} />
          ) : (
            <p className="org-form__note org-ta-hint">Roles load when Team &amp; Access is connected.</p>
          )}
          <p className="org-form__note org-ta-hint" data-testid="ta-invite-roles-note">
            You can give only the roles your own role may assign. A role marked <strong>Needs approval</strong> asks for your password, then waits for a second
            owner before the invitation is sent.
          </p>
          <div className="org-ta-scope" data-testid="ta-invite-scope">
            <p className="org-form__note">
              <strong>Competitions:</strong> the roles cover every competition of the organization. Limiting access to some competitions comes later.
            </p>
          </div>
          <Field id={`${id}-message`} label="Message (optional)">
            <textarea id={`${id}-message`} value={message} maxLength={MESSAGE_MAX} rows={3} onChange={(e) => setMessage(e.target.value)} />
          </Field>
          <p className="org-po-hint org-ta-hint">The invitation link works once and for 72 hours. Access starts only once it is accepted.</p>
        </DialogFrame>
      )}
    </Dialog>
  )
}

/* ---------------------------------------------------- Access request */

interface RequestProps {
  request: AccessRequest | null
  roleName: string
  onClose: () => void
  onDecide: (requestId: string, decision: AccessDecision) => Promise<void>
  onAccept: (requestId: string) => Promise<void>
  onCancel: (requestId: string) => Promise<void>
}

type RequestAction = 'approve' | 'decline' | 'accept' | 'cancel'

/** Kinds whose approval needs the password again (a second owner's decision). */
const STEP_UP_KINDS = new Set(['role-change', 'invitation', 'ownership-transfer'])

/** Why the signed-in member can't act on an open request. */
function waitingText(request: AccessRequest, roleName: string): ReactNode {
  if (request.awaitsSecurity) return 'No other owner can approve this request: Zoiko Security decides it.'
  if (request.status === 'awaiting-nominee') return `Waiting for ${request.person} to accept the ownership.`
  if (request.kind === 'access-request' && request.canCancel) return 'An owner or an access administrator decides your request within 72 hours.'
  if (request.kind === 'access-request')
    return (
      <>
        Your role, <strong>{roleName}</strong>, can&apos;t decide this request. An owner, or an access administrator who may give these roles, decides it.
      </>
    )
  return 'A second owner decides this request: neither the owner who asked for it nor the member concerned can approve it.'
}

export function AccessRequestDialog({ request, roleName, onClose, onDecide, onAccept, onCancel }: RequestProps) {
  const id = useId()
  const [note, setNote] = useState('')
  const [action, setAction] = useState<RequestAction | null>(null)
  const submission = useSubmission(
    (chosen: RequestAction) => {
      if (!request) return Promise.resolve()
      if (chosen === 'accept') return onAccept(request.id)
      if (chosen === 'cancel') return onCancel(request.id)
      return onDecide(request.id, { approve: chosen === 'approve', note: note.trim() || null })
    },
    () => setNote(''),
  )

  const close = () => {
    setNote('')
    setAction(null)
    submission.clearError()
    onClose()
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const chosen = ((event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') ?? 'decline') as RequestAction
    setAction(chosen)
    void submission.submit(chosen)
  }

  const titleId = `${id}-title`
  const title = request ? REQUEST_TITLES[request.kind] : 'Access request'
  const label = (value: RequestAction, text: string) => (submission.saving && action === value ? 'Saving…' : text)
  const facts = request && (
    <dl className="org-facts" data-testid="ta-request-facts">
      <div>
        <dt>{request.kind === 'invitation' ? 'Invitee' : request.kind === 'ownership-transfer' ? 'Nominee' : 'Member'}</dt>
        <dd>{request.person}</dd>
      </div>
      <div>
        <dt>Asked by</dt>
        <dd>{request.requestedBy}</dd>
      </div>
      <div className="org-ta-facts__wide">
        <dt>{request.kind === 'ownership-transfer' ? 'Becomes' : 'Roles'}</dt>
        <dd>{requestScope(request)}</dd>
      </div>
      {request.reason && (
        <div className="org-ta-facts__wide">
          <dt>Reason</dt>
          <dd>{request.reason}</dd>
        </div>
      )}
      <div>
        <dt>Status</dt>
        <dd>{REQUEST_STATUS_LABELS[request.status]}</dd>
      </div>
      <div>
        <dt>Lapses</dt>
        <dd>{dueText(request.dueAt).replace('Review by', 'If undecided,')}</dd>
      </div>
    </dl>
  )
  const acts = request && (request.canDecide || request.canAccept || request.canCancel)

  return (
    <Dialog open={request !== null} onClose={close} labelledBy={titleId}>
      {request &&
        (!acts ? (
          <InfoFrame titleId={titleId} title={title} onClose={close}>
            {facts}
            <RoleNotice>{waitingText(request, roleName)}</RoleNotice>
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
            {request.canDecide && (
              <>
                {STEP_UP_KINDS.has(request.kind) && <p className="org-form__note">Approving asks for your password first.</p>}
                <div className="org-form__field">
                  <label htmlFor={`${id}-note`}>Note (optional)</label>
                  <textarea id={`${id}-note`} value={note} maxLength={MESSAGE_MAX} rows={3} onChange={(e) => setNote(e.target.value)} data-autofocus />
                </div>
              </>
            )}
            {!request.canDecide && !request.canAccept && <RoleNotice>{waitingText(request, roleName)}</RoleNotice>}
            {request.canAccept && <p className="org-form__note">You were nominated to own the organization. Once you accept, a second owner approves the transfer.</p>}
            <ErrorBanner error={submission.error} />
            <footer className="org-form__actions">
              {request.canCancel && (
                <button type="submit" value="cancel" className="org-btn org-btn--secondary" disabled={submission.saving}>
                  {label('cancel', 'Withdraw request')}
                </button>
              )}
              {(request.canDecide || request.canAccept) && (
                <button type="submit" value="decline" className="org-btn org-btn--secondary" disabled={submission.saving}>
                  {label('decline', 'Decline')}
                </button>
              )}
              {request.canAccept && (
                <button type="submit" value="accept" className="org-btn org-btn--primary" disabled={submission.saving}>
                  {label('accept', 'Accept ownership')}
                </button>
              )}
              {request.canDecide && (
                <button type="submit" value="approve" className="org-btn org-btn--primary" disabled={submission.saving}>
                  {label('approve', 'Approve')}
                </button>
              )}
            </footer>
          </form>
        ))}
    </Dialog>
  )
}

/* ---------------------------------------------------- Request access */

interface AskProps {
  open: boolean
  /** Roles of the organization the signed-in member doesn't hold yet. */
  roles: TeamRole[]
  onClose: () => void
  onAsk: (input: AccessAsk) => Promise<void>
}

export function RequestAccessDialog({ open, roles, onClose, onAsk }: AskProps) {
  const id = useId()
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const submission = useSubmission(onAsk, reset)

  function reset() {
    setSelected(new Set())
    setReason('')
    setError('')
  }

  const close = () => {
    reset()
    submission.clearError()
    onClose()
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const codes = orderRoles(selected, [], roles)
    if (!codes.length) {
      setError('Choose at least one role to ask for.')
      return
    }
    setError('')
    void submission.submit({ roles: codes, reason: reason.trim() || null })
  }

  const titleId = `${id}-title`
  return (
    <Dialog open={open} onClose={close} labelledBy={titleId}>
      {roles.length === 0 ? (
        <InfoFrame titleId={titleId} title="Request Access" onClose={close}>
          <p className="org-drawer__empty">There is no other role to ask for here.</p>
        </InfoFrame>
      ) : (
        <DialogFrame titleId={titleId} title="Request Access" onClose={close} onSubmit={submit} submitLabel="Send Request" saving={submission.saving} error={submission.error}>
          <RolePicker id={`${id}-roles`} legend="Roles you need" roles={roles} selected={selected} onChange={setSelected} error={error} showApproval={false} />
          <Field id={`${id}-reason`} label="Why you need them (optional)">
            <textarea id={`${id}-reason`} value={reason} maxLength={MESSAGE_MAX} rows={3} onChange={(e) => setReason(e.target.value)} />
          </Field>
          <p className="org-po-hint org-ta-hint">An owner or an access administrator decides within 72 hours; nothing changes until then.</p>
        </DialogFrame>
      )}
    </Dialog>
  )
}

/* ------------------------------------------------------------ Step-up */

interface StepUpProps {
  open: boolean
  onConfirm: (password: string) => Promise<void>
  onCancel: () => void
}

/** Re-enter the password before a privileged grant or an ownership transfer (valid 5 minutes). */
export function StepUpDialog({ open, onConfirm, onCancel }: StepUpProps) {
  const id = useId()
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const submission = useSubmission(onConfirm, () => setPassword(''))

  const close = () => {
    setPassword('')
    setError('')
    submission.clearError()
    onCancel()
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!password) {
      setError('Enter your password.')
      return
    }
    setError('')
    void submission.submit(password)
  }

  const titleId = `${id}-title`
  return (
    <Dialog open={open} onClose={close} labelledBy={titleId}>
      <DialogFrame titleId={titleId} title="Confirm It's You" onClose={close} onSubmit={submit} submitLabel="Confirm" saving={submission.saving} error={submission.error}>
        <p className="org-form__note org-ta-hint">Giving a privileged role or transferring ownership needs your password again.</p>
        <Field id={`${id}-password`} label="Password" error={error}>
          <input
            id={`${id}-password`}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? `${id}-password-error` : undefined}
            data-autofocus
          />
        </Field>
      </DialogFrame>
    </Dialog>
  )
}

/* ------------------------------------------------------ Member details */

interface MemberProps {
  member: TeamMember | null
  canManage: boolean
  canInvite: boolean
  /** The signed-in member owns the organization: they may transfer ownership. */
  isOwner: boolean
  roles: TeamRole[]
  onClose: () => void
  onChangeRoles: (member: TeamMember, roles: string[]) => Promise<void>
  onRemove: (member: TeamMember) => Promise<void>
  onResend: (member: TeamMember) => Promise<void>
  onTransfer: (member: TeamMember) => Promise<void>
}

type MemberAction = 'remove' | 'transfer' | 'resend'

export function MemberDrawer({ member, canManage, canInvite, isOwner, roles, onClose, onChangeRoles, onRemove, onResend, onTransfer }: MemberProps) {
  const [selected, setSelected] = useState<Set<string> | null>(null)
  const [confirming, setConfirming] = useState<'remove' | 'transfer' | null>(null)
  const change = useSubmission((codes: string[]) => (member ? onChangeRoles(member, codes) : Promise.resolve()), () => setSelected(null))
  const act = useSubmission(
    ({ kind, target }: { kind: MemberAction; target: TeamMember }) => (kind === 'remove' ? onRemove(target) : kind === 'transfer' ? onTransfer(target) : onResend(target)),
    () => setConfirming(null),
  )
  const m = member
  const invited = m?.status === 'invited'
  const current = m?.roles.map((r) => r.code) ?? []
  const offered = new Set(roles.map((r) => r.code))
  // Roles held that the signed-in member can't give (ownership, say) stay as they are.
  const locked = m?.roles.filter((r) => !offered.has(r.code)) ?? []
  const ticked = selected ?? new Set(current.filter((code) => offered.has(code)))
  const keep = new Set([...locked.map((r) => r.code), ...ticked])
  const chosen = orderRoles(keep, current, roles)
  const unchanged = chosen.length === current.length && chosen.every((code, i) => code === current[i])
  const needsApproval = roles.some((r) => r.privileged && ticked.has(r.code) && !current.includes(r.code))
  // The role's permission, narrowed by the server per member (never your own access).
  const canChange = canManage && !invited && Boolean(m?.manageable)
  const canEnd = (invited ? canInvite : canManage) && Boolean(m?.manageable)
  const canResend = invited && canInvite && Boolean(m?.manageable)
  const canTransfer = Boolean(m && isOwner && canManage && m.status === 'active' && !m.isYou && !m.roles.some((r) => r.code === OWNER))
  const why = !m || canChange || canEnd
    ? null
    : m.isYou
      ? "This is you: you can't change your own access here."
      : (invited ? canInvite : canManage)
        ? "This member holds a role your role can't give: only an owner can change their access."
        : 'Your role can see this member but not change their access.'

  const close = () => {
    setSelected(null)
    setConfirming(null)
    change.clearError()
    act.clearError()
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
              <dd>{roleNames(m)}</dd>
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
              <dt>{invited ? 'Invitation expires' : 'Access ends'}</dt>
              <dd>{m.expiresAt ? formatRelativeDay(m.expiresAt) : 'No end date'}</dd>
            </div>
            <div className="org-ta-facts__wide">
              <dt>Competitions</dt>
              <dd>{m.competitions.length ? m.competitions.map((c) => c.name).join(', ') : 'All competitions'}</dd>
            </div>
          </dl>

          {canChange && (
            <form
              className="org-ta-drawer__form"
              onSubmit={(e) => {
                e.preventDefault()
                if (!unchanged && chosen.length) void change.submit(chosen)
              }}
            >
              <RolePicker id="ta-drawer-roles" legend="Change roles" roles={roles} locked={locked} selected={ticked} onChange={setSelected} disabled={roles.length === 0} />
              {needsApproval && <p className="org-form__note">A role marked Needs approval asks for your password, then waits for a second owner.</p>}
              {chosen.length === 0 && <p className="org-form__note">A member keeps at least one role. To end their access, use Remove access.</p>}
              <div className="org-ta-drawer__row">
                <button type="submit" className="org-btn org-btn--secondary" disabled={change.saving || unchanged || chosen.length === 0}>
                  {change.saving ? 'Saving…' : needsApproval ? 'Ask for approval' : 'Save roles'}
                </button>
              </div>
              {change.error && (
                <p className="org-form__error" role="alert">
                  {change.error}
                </p>
              )}
            </form>
          )}

          {(canEnd || canResend || canTransfer) && (
            <div className="org-drawer__actions">
              {confirming ? (
                <>
                  <p className="org-ta-drawer__confirm">
                    {confirming === 'transfer'
                      ? `Nominate ${m.name || m.email} to own the organization in your place? They accept, then a second owner approves; you keep your other roles.`
                      : invited
                        ? 'Withdraw this invitation? The link stops working at once.'
                        : `End ${m.name || m.email}'s access? It stops at once.`}
                  </p>
                  <button type="button" className="org-btn org-btn--secondary" onClick={() => setConfirming(null)}>
                    Keep
                  </button>
                  <button
                    type="button"
                    className={`org-btn ${confirming === 'transfer' ? 'org-btn--primary' : 'org-btn--danger'}`}
                    disabled={act.saving}
                    onClick={() => void act.submit({ kind: confirming, target: m })}
                  >
                    {act.saving ? 'Saving…' : confirming === 'transfer' ? 'Nominate as owner' : invited ? 'Withdraw invitation' : 'Remove access'}
                  </button>
                </>
              ) : (
                <>
                  {canResend && (
                    <button type="button" className="org-btn org-btn--secondary" disabled={act.saving} onClick={() => void act.submit({ kind: 'resend', target: m })}>
                      {act.saving ? 'Saving…' : 'Resend invitation'}
                    </button>
                  )}
                  {canTransfer && (
                    <button type="button" className="org-btn org-btn--secondary" onClick={() => setConfirming('transfer')}>
                      Transfer ownership
                    </button>
                  )}
                  {canEnd && (
                    <button type="button" className="org-btn org-btn--secondary" onClick={() => setConfirming('remove')}>
                      {invited ? 'Withdraw invitation' : 'Remove access'}
                    </button>
                  )}
                </>
              )}
              {act.error && (
                <p className="org-form__error" role="alert">
                  {act.error}
                </p>
              )}
            </div>
          )}
          {why && <p className="org-drawer__empty">{why}</p>}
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
          <p className="org-drawer__empty">No invitations, access requests or membership changes yet.</p>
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
