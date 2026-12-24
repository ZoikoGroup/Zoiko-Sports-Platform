import {
  ArrowRight,
  Building2,
  CalendarDays,
  ChevronRight,
  Clock,
  Info,
  KeyRound,
  Layers,
  Lock,
  Mail,
  RefreshCw,
  Search,
  ShieldCheck,
  UserPlus,
  UsersRound,
  type LucideIcon,
} from 'lucide-react'
import { useMemo, useRef, useState, type RefObject } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError } from '../../../api/client'
import { useAuth } from '../../../auth/AuthContext'
import { emptyTeamAccess } from '../api/empty'
import { organizerApi } from '../api/organizerApi'
import type { AccessActivityItem, AccessRequest, AccessRequestKind, CompetitionOption, PermissionGroup, TeamAccessData, TeamActionResult, TeamMember } from '../api/types'
import { useAccessActivity, useCompetitionOptions, useTeamAccess } from '../api/useOrganizerOverview'
import { useAvailability } from '../components/availability'
import { EmptyMessage, Metric, NotConnectedNotice, ResourceView } from '../components/DataState'
import { FieldSelect } from '../components/FieldSelect'
import { formatAgo, formatCount, initials } from '../format'
import { useOrganizerIdentity } from '../layout/useWorkspaceSwitch'
import { organizerPath } from '../navigation'
import { HeroBanner } from '../overview/HeroBanner'
import { useDocumentTitle } from '../shellContext'
import {
  dueText,
  filterMembers,
  isMemberStatus,
  MEMBER_STATUS_LABELS,
  MEMBER_STATUSES,
  NO_FILTERS,
  regionText,
  REQUEST_STATUS_LABELS,
  REQUEST_TITLES,
  requestScope,
  teamPermissions,
  type DirectoryFilters,
  roleNames,
  type TeamPermissions,
} from './team'
import { AccessActivityDialog, AccessRequestDialog, InviteMemberDialog, MemberDrawer, RequestAccessDialog, StepUpDialog } from './TeamDialogs'

/** "… when Team & Access is connected." */
const WHEN_CONNECTED = 'when Team & Access is connected.'

/** Rows shown before "View All Members". */
const FIRST_ROWS = 8

/** Focus a card's heading after scrolling to it. */
function reveal(heading: HTMLElement | null) {
  heading?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  heading?.focus({ preventScroll: true })
}

/* ------------------------------------------------------------- Figures */

const FIGURES: { key: keyof TeamAccessData['summary']; label: string; note: string; icon: LucideIcon; tone: string }[] = [
  { key: 'members', label: 'Team Members', note: 'Across assigned competitions', icon: UsersRound, tone: 'violet' },
  { key: 'pendingInvitations', label: 'Pending Invitations', note: 'Awaiting acceptance', icon: Mail, tone: 'blue' },
  { key: 'reviewsDue', label: 'Access Reviews Due', note: 'Decisions awaiting approval', icon: ShieldCheck, tone: 'amber' },
  { key: 'groups', label: 'Permission Groups', note: 'Role-based access groups', icon: Layers, tone: 'navy' },
]

function TeamFigures({ summary }: { summary: TeamAccessData['summary'] }) {
  return (
    <section className="org-ta-figures" aria-label="Team and access summary">
      {FIGURES.map(({ key, label, note, icon: Icon, tone }) => (
        <article key={key} className={`org-ta-figure org-ta-figure--${tone}`} data-testid={`ta-figure-${key}`}>
          <span className="org-ta-figure__icon" aria-hidden="true">
            <Icon size={30} strokeWidth={1.9} />
          </span>
          <p className="org-ta-figure__body">
            <strong className="org-ta-figure__value">
              <Metric value={summary[key]} />
            </strong>
            <span className="org-ta-figure__label">{label}</span>
            <span className="org-ta-figure__note">{note}</span>
          </p>
        </article>
      ))}
    </section>
  )
}

/* ----------------------------------------------------------- Directory */

interface DirectoryProps {
  data: TeamAccessData
  competitions: CompetitionOption[]
  competitionsNote: string | null
  canView: boolean
  onOpen: (member: TeamMember) => void
}

function TeamDirectory({ data, competitions, competitionsNote, canView, onOpen }: DirectoryProps) {
  const live = useAvailability() === 'live'
  const [filters, setFilters] = useState<DirectoryFilters>(NO_FILTERS)
  const [expanded, setExpanded] = useState(false)
  const roles = useMemo(
    () => [...new Map([...data.assignableRoles, ...data.members.flatMap((m) => m.roles)].map((r) => [r.code, r.name]))].map(([code, name]) => ({ code, name })),
    [data],
  )
  const rows = filterMembers(data.members, filters)
  const shown = expanded ? rows : rows.slice(0, FIRST_ROWS)
  const set = (changes: Partial<DirectoryFilters>) => setFilters((f) => ({ ...f, ...changes }))
  const filtered = JSON.stringify(filters) !== JSON.stringify(NO_FILTERS)

  return (
    <section className="org-card org-ta-directory" aria-labelledby="ta-directory-title" data-testid="ta-directory">
      <header className="org-card__head org-ta-head">
        <UsersRound className="org-card__icon" size={26} aria-hidden="true" />
        <div className="org-ta-head__titles">
          <h2 id="ta-directory-title" className="org-card__title">
            Team Directory
            {live && canView && <span className="org-ed-count">{formatCount(data.members.length)}</span>}
          </h2>
          <p className="org-ta-head__sub">Manage team members, roles, and workspace access.</p>
        </div>
        {rows.length > FIRST_ROWS && (
          <button type="button" className="org-card__link org-card__link--button" aria-expanded={expanded} onClick={() => setExpanded((v) => !v)}>
            {expanded ? 'Show Fewer' : 'View All Members'} <ArrowRight size={16} aria-hidden="true" />
          </button>
        )}
      </header>

      {!canView ? (
        <p className="org-empty" data-testid="ta-directory-restricted">
          Your role doesn&apos;t include seeing the organization&apos;s members.
        </p>
      ) : (
        <>
          <div className="org-ta-filters" role="group" aria-label="Filter team members">
            <label className="org-field-search org-ta-filters__search">
              <Search size={18} aria-hidden="true" />
              <span className="visually-hidden">Search team members</span>
              <input type="search" placeholder="Search team members…" value={filters.query} onChange={(e) => set({ query: e.target.value })} />
            </label>
            <FieldSelect
              label="Role"
              value={filters.role ?? 'all'}
              options={[{ value: 'all', label: 'All Roles' }, ...roles.map((r) => ({ value: r.code, label: r.name }))]}
              onChange={(v) => set({ role: v === 'all' ? null : v })}
              disabled={!live}
              note={`Roles appear ${WHEN_CONNECTED}`}
            />
            <FieldSelect
              label="Competition"
              value={filters.competition && competitions.some((c) => c.id === filters.competition) ? filters.competition : 'all'}
              options={[{ value: 'all', label: 'All Competitions' }, ...competitions.map((c) => ({ value: c.id, label: c.name }))]}
              onChange={(v) => set({ competition: v === 'all' ? null : v })}
              disabled={competitionsNote !== null}
              note={competitionsNote ?? undefined}
            />
            <FieldSelect
              label="Permission group"
              value={filters.group ?? 'all'}
              options={[{ value: 'all', label: 'All Access' }, ...data.groups.map((g) => ({ value: g.id, label: g.name }))]}
              onChange={(v) => set({ group: v === 'all' ? null : v })}
              disabled={!live}
              note={`Permission groups appear ${WHEN_CONNECTED}`}
            />
            <FieldSelect
              label="Status"
              value={filters.status ?? 'all'}
              options={[{ value: 'all', label: 'All Statuses' }, ...MEMBER_STATUSES.map((s) => ({ value: s, label: MEMBER_STATUS_LABELS[s] }))]}
              onChange={(v) => set({ status: isMemberStatus(v) ? v : null })}
            />
          </div>

          {data.members.length === 0 ? (
            <div className="org-ta-placeholder" data-testid="ta-directory-empty">
              <UsersRound size={30} aria-hidden="true" />
              <EmptyMessage className="org-ta-placeholder__text" unavailable={`Your team members, their roles and access appear ${WHEN_CONNECTED}`}>
                No team members yet. Use Invite Team Member to add the first.
              </EmptyMessage>
            </div>
          ) : rows.length === 0 ? (
            <div className="org-empty">
              <p>No team members match these filters.</p>
              {filtered && (
                <button type="button" className="org-btn org-btn--secondary" onClick={() => setFilters(NO_FILTERS)}>
                  Clear filters
                </button>
              )}
            </div>
          ) : (
            <div className="org-ta-table__scroll">
              <table className="org-table org-ta-table">
                <caption className="visually-hidden">Team members, with their role, permission group, region and status</caption>
                <thead>
                  <tr>
                    <th scope="col">Team Member</th>
                    <th scope="col">Role</th>
                    <th scope="col">Permission Group</th>
                    <th scope="col">Region</th>
                    <th scope="col">Status</th>
                    <th scope="col">
                      <span className="visually-hidden">Details</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((m) => (
                    <tr key={m.id} data-testid="ta-member-row">
                      <th scope="row">
                        <span className="org-ta-person">
                          <span className="org-ta-avatar" aria-hidden="true">
                            {initials(m.name || m.email)}
                          </span>
                          <span className="org-ta-person__text">
                            <strong>{m.name || m.email}</strong>
                            <span>{m.title ?? m.email}</span>
                          </span>
                        </span>
                      </th>
                      <td>{roleNames(m)}</td>
                      <td>{m.group?.name ?? <span className="org-po-muted">None</span>}</td>
                      <td>{regionText(m.regions)}</td>
                      <td>
                        <span className={`org-ta-status org-ta-status--${m.status}`}>{MEMBER_STATUS_LABELS[m.status]}</span>
                      </td>
                      <td className="org-table__go">
                        <button type="button" className="org-card__tool" onClick={() => onOpen(m)} aria-label={`Details for ${m.name || m.email}`}>
                          <ChevronRight size={20} aria-hidden="true" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  )
}

/* ------------------------------------------------- Pending approvals */

const REQUEST_ICONS: Record<AccessRequestKind, LucideIcon> = {
  'role-change': ShieldCheck,
  invitation: Mail,
  'access-request': KeyRound,
  'ownership-transfer': Building2,
}

interface PendingProps {
  requests: AccessRequest[]
  canView: boolean
  headingRef: RefObject<HTMLHeadingElement | null>
  onReview: (request: AccessRequest) => void
}

function PendingAccess({ requests, canView, headingRef, onReview }: PendingProps) {
  const live = useAvailability() === 'live'
  return (
    <section className="org-card org-ta-pending" aria-labelledby="ta-pending-title" data-testid="ta-pending">
      <header className="org-card__head org-ta-head">
        <Clock className="org-card__icon" size={26} aria-hidden="true" />
        <div className="org-ta-head__titles">
          <h2 id="ta-pending-title" className="org-card__title" ref={headingRef} tabIndex={-1}>
            Pending Access &amp; Approvals
            {live && canView && requests.length > 0 && <span className="org-ed-count">{formatCount(requests.length)}</span>}
          </h2>
          <p className="org-ta-head__sub">Review access requests, role changes, and invitations.</p>
        </div>
        <Link className="org-card__link org-ta-link" to={organizerPath('action-center')}>
          All Tasks <ArrowRight size={16} aria-hidden="true" />
        </Link>
      </header>
      {!canView ? (
        <p className="org-empty">Your role doesn&apos;t include seeing access requests.</p>
      ) : requests.length === 0 ? (
        <EmptyMessage className="org-ta-card__empty" unavailable={`Access requests, role changes and invitations to approve appear ${WHEN_CONNECTED}`}>
          Nothing is waiting for a decision.
        </EmptyMessage>
      ) : (
        <ul className="org-ta-requests">
          {requests.map((r) => {
            const Icon = REQUEST_ICONS[r.kind]
            return (
              <li key={r.id} className="org-ta-request" data-testid="ta-request">
                <span className="org-ta-request__icon" aria-hidden="true">
                  <Icon size={22} />
                </span>
                <span className="org-ta-request__text">
                  <strong>{REQUEST_TITLES[r.kind]}</strong>
                  <span>
                    {r.person} · {requestScope(r)}
                  </span>
                  <span className="org-ta-request__due">{r.status === 'awaiting-nominee' ? REQUEST_STATUS_LABELS[r.status] : dueText(r.dueAt)}</span>
                </span>
                <button type="button" className="org-btn org-ta-review" onClick={() => onReview(r)} aria-label={`Review: ${REQUEST_TITLES[r.kind]}, ${r.person}`}>
                  {r.canDecide || r.canAccept ? 'Review' : 'View'}
                </button>
              </li>
            )
          })}
        </ul>
      )}
      <p className="org-ta-note">
        <Info size={18} aria-hidden="true" />
        Access is scoped to assigned organizations, competitions, and resources.
      </p>
    </section>
  )
}

/* ---------------------------------------------------- Permission groups */

const GROUP_ICONS: LucideIcon[] = [Layers, CalendarDays, Building2, KeyRound]

function PermissionGroups({ groups, canView }: { groups: PermissionGroup[]; canView: boolean }) {
  return (
    <section className="org-card org-ta-groups" aria-labelledby="ta-groups-title" data-testid="ta-groups">
      <header className="org-card__head org-ta-head">
        <ShieldCheck className="org-card__icon" size={26} aria-hidden="true" />
        <div className="org-ta-head__titles">
          <h2 id="ta-groups-title" className="org-card__title">
            Permission Groups
          </h2>
          <p className="org-ta-head__sub">Define roles and permission-scoped access for your team.</p>
        </div>
      </header>
      {!canView ? (
        <p className="org-empty">Your role doesn&apos;t include seeing permission groups.</p>
      ) : groups.length === 0 ? (
        <EmptyMessage className="org-ta-card__empty" unavailable={`Permission groups and their members appear ${WHEN_CONNECTED}`}>
          No permission groups yet.
        </EmptyMessage>
      ) : (
        <ul className="org-ta-tiles">
          {groups.map((g, index) => {
            const Icon = GROUP_ICONS[index % GROUP_ICONS.length]
            return (
              <li key={g.id} className="org-ta-tile" data-testid="ta-group" title={g.description}>
                <Icon className="org-ta-tile__icon" size={30} aria-hidden="true" />
                <span className="org-ta-tile__text">
                  <strong>{g.name}</strong>
                  <span>
                    {formatCount(g.members)} {g.members === 1 ? 'member' : 'members'}
                  </span>
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

/* ------------------------------------------------------ Workspace access */

interface AccessProps {
  reviewsDue: number | null
  permissions: TeamPermissions
  activity: { status: 'loading' | 'ready' | 'unavailable' | 'error'; items: AccessActivityItem[]; retry: () => void }
  onReviewAccess: () => void
  onOpenActivity: () => void
  onRequestAccess: () => void
}

function WorkspaceAccess({ reviewsDue, permissions, activity, onReviewAccess, onOpenActivity, onRequestAccess }: AccessProps) {
  const { roleName, organization } = useOrganizerIdentity()
  const latest = activity.items[0]
  const activityText = !permissions.activity
    ? "Your role can't see activity"
    : activity.status === 'loading'
      ? 'Loading…'
      : activity.status === 'error'
        ? "Couldn't load activity"
        : activity.status === 'unavailable'
          ? 'Not connected yet'
          : latest
            ? `Updated ${formatAgo(latest.at).toLowerCase()}`
            : 'No access changes yet'
  const can = [permissions.view && 'see the team', permissions.invite && 'invite people', permissions.manage && 'change access'].filter(Boolean) as string[]

  return (
    <section className="org-card org-ta-access" aria-labelledby="ta-access-title" data-testid="ta-access">
      <header className="org-card__head org-ta-head">
        <Lock className="org-card__icon" size={26} aria-hidden="true" />
        <div className="org-ta-head__titles">
          <h2 id="ta-access-title" className="org-card__title">
            Workspace Access
          </h2>
          <p className="org-ta-head__sub">Monitor and review team access across competitions, organizations, and resources.</p>
        </div>
        <button type="button" className="org-card__link org-card__link--button org-ta-link" onClick={onReviewAccess}>
          Review Access <ArrowRight size={16} aria-hidden="true" />
        </button>
      </header>
      <ul className="org-ta-tiles">
        <li className="org-ta-tile" data-testid="ta-access-reviews">
          <KeyRound className="org-ta-tile__icon" size={30} aria-hidden="true" />
          <span className="org-ta-tile__text">
            <strong>Access Reviews</strong>
            <span>
              {reviewsDue === null ? (
                <>
                  <Metric value={null} /> reviews due
                </>
              ) : (
                `${formatCount(reviewsDue)} ${reviewsDue === 1 ? 'review' : 'reviews'} due`
              )}
            </span>
          </span>
        </li>
        <li className="org-ta-tile" data-testid="ta-access-activity">
          <button
            type="button"
            className="org-ta-tile__button"
            onClick={activity.status === 'error' ? activity.retry : onOpenActivity}
            disabled={!permissions.activity || activity.status === 'loading' || activity.status === 'unavailable'}
          >
            <RefreshCw className="org-ta-tile__icon" size={30} aria-hidden="true" />
            <span className="org-ta-tile__text">
              <strong>Recent Access Activity</strong>
              <span data-testid="ta-activity-status">
                {activityText}
                {activity.status === 'error' && ' · Try again'}
              </span>
            </span>
          </button>
        </li>
      </ul>
      <p className="org-ta-you" data-testid="ta-you">
        <ShieldCheck size={18} aria-hidden="true" />
        <span>
          You act as <strong>{roleName}</strong>
          {organization && (
            <>
              {' '}
              for <strong>{organization}</strong>
            </>
          )}
          . {can.length ? `Your role can ${can.join(', ').replace(/, ([^,]*)$/, ' and $1')}.` : 'Your role has no team permissions.'}
          {!permissions.invite && !permissions.manage && ' Inviting people and changing access need a role that manages access.'}
        </span>
      </p>
      <button type="button" className="org-btn org-btn--secondary org-ta-ask" onClick={onRequestAccess}>
        <KeyRound size={18} aria-hidden="true" />
        Request a Role
      </button>
    </section>
  )
}

/* ------------------------------------------------------------------ Page */

interface ViewProps {
  data: TeamAccessData
  refresh: () => Promise<unknown>
}

function TeamAccessView({ data, refresh }: ViewProps) {
  const live = useAvailability() === 'live'
  const { session } = useAuth()
  const permissions = teamPermissions(session)
  const { roleName, organization } = useOrganizerIdentity()
  const [dialog, setDialog] = useState<'invite' | 'activity' | 'ask' | null>(null)
  const [stepUp, setStepUp] = useState<{ confirm: (password: string) => Promise<void>; cancel: () => void } | null>(null)
  const [chosen, setRequest] = useState<AccessRequest | null>(null)
  // A notification opens a request with ?request=<id>; it shows while that request is still open.
  const [params, setParams] = useSearchParams()
  const linked = params.get('request')
  const request = chosen ?? data.requests.find((r) => r.id === linked) ?? null
  const closeRequest = () => {
    setRequest(null)
    if (linked)
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          next.delete('request')
          return next
        },
        { replace: true },
      )
  }
  const [member, setMember] = useState<TeamMember | null>(null)
  const [announcement, setAnnouncement] = useState('')
  const pendingHeading = useRef<HTMLHeadingElement>(null)

  const options = useCompetitionOptions()
  const competitions = options.status === 'ready' ? options.data : []
  const competitionsNote = options.status === 'loading' ? 'Loading your competitions…' : options.status === 'ready' ? null : 'Your competitions could not be loaded'

  const feed = useAccessActivity()
  const activity = {
    status: permissions.activity ? feed.status : ('unavailable' as const),
    items: feed.status === 'ready' ? feed.data : [],
    retry: feed.reload,
  }

  const done = async (message: string) => {
    setAnnouncement(message)
    await refresh()
    void feed.refresh({ quiet: true })
  }

  /**
   * Runs a team action; when the server asks for the password again (403 step_up_required), asks
   * for it and runs the action once more. Cancelling leaves the action's dialog open with the reason.
   */
  function stepped<T>(run: () => Promise<T>): Promise<T> {
    return run().catch((failure: unknown) => {
      if (!(failure instanceof ApiError) || failure.code !== 'step_up_required') throw failure
      return new Promise<T>((resolve, reject) => {
        setStepUp({
          confirm: async (password) => {
            await organizerApi.stepUp(password)
            setStepUp(null)
            run().then(resolve, reject)
          },
          cancel: () => {
            setStepUp(null)
            reject(new ApiError('step_up_canceled', 'Confirm your password to continue.', 403))
          },
        })
      })
    })
  }

  /** "Invitation sent …", or that it now waits for a second owner. */
  const outcome = (result: TeamActionResult, doneText: string) =>
    result.awaitingApproval
      ? result.request.awaitsSecurity
        ? 'Sent for approval: no other owner can approve it, so Zoiko Security decides.'
        : 'Sent for approval: a second owner decides it.'
      : doneText

  const me = data.members.find((m) => m.isYou)
  const isOwner = Boolean(me?.roles.some((r) => r.code === 'org_owner'))
  const held = new Set(me?.roles.map((r) => r.code) ?? [])
  const requestable = data.groups.filter((g) => g.id !== 'org_owner' && !held.has(g.id) && g.description).map((g) => ({ code: g.id, name: g.name }))

  return (
    <div className="org-overview org-ta" data-testid="team-access-page">
      <HeroBanner eyebrow="Global Competition Operations / Dashboard 09" title="Team & Access" subtitle="Coordinate your event teams and manage permission-scoped access." art="ball">
        <button type="button" className="org-btn org-btn--primary" onClick={() => setDialog('invite')}>
          <UserPlus size={22} aria-hidden="true" />
          Invite Team Member
        </button>
        <button type="button" className="org-btn org-btn--ghost" onClick={() => reveal(pendingHeading.current)}>
          <ShieldCheck size={22} aria-hidden="true" />
          Review Access
        </button>
      </HeroBanner>

      <NotConnectedNotice />
      <p className="visually-hidden" role="status">
        {announcement}
      </p>

      <TeamFigures summary={live && permissions.view ? data.summary : emptyTeamAccess().summary} />

      <div className="org-ta__row org-ta__row--main">
        <TeamDirectory data={data} competitions={competitions} competitionsNote={competitionsNote} canView={permissions.view} onOpen={setMember} />
        <PendingAccess requests={data.requests} canView={permissions.view} headingRef={pendingHeading} onReview={setRequest} />
      </div>

      <div className="org-ta__row org-ta__row--foot">
        <PermissionGroups groups={data.groups} canView={permissions.view} />
        <WorkspaceAccess
          reviewsDue={live && permissions.view ? data.summary.reviewsDue : null}
          permissions={permissions}
          activity={activity}
          onReviewAccess={() => reveal(pendingHeading.current)}
          onOpenActivity={() => setDialog('activity')}
          onRequestAccess={() => setDialog('ask')}
        />
      </div>

      <InviteMemberDialog
        open={dialog === 'invite'}
        canInvite={permissions.invite}
        roleName={roleName}
        organization={organization}
        roles={data.assignableRoles}
        rolesLive={live}
        onClose={() => setDialog(null)}
        onInvite={async (input) => {
          const result = await stepped(() => organizerApi.inviteTeamMember(input))
          setDialog(null)
          await done(outcome(result, `Invitation sent to ${input.email}.`))
        }}
      />
      <AccessRequestDialog
        request={request}
        roleName={roleName}
        onClose={() => closeRequest()}
        onDecide={async (id, decision) => {
          const decided = await stepped(() => organizerApi.decideAccessRequest(id, decision))
          closeRequest()
          await done(
            decided.status === 'canceled'
              ? `Request canceled: ${decided.decisionNote || 'it no longer applies.'}`
              : decision.approve
                ? decided.status === 'approved'
                  ? 'Access request approved.'
                  : 'Approved: it now waits for a second owner.'
                : 'Access request declined.',
          )
        }}
        onAccept={async (id) => {
          await organizerApi.acceptAccessRequest(id)
          closeRequest()
          await done('Ownership accepted: a second owner approves the transfer.')
        }}
        onCancel={async (id) => {
          await organizerApi.cancelAccessRequest(id)
          closeRequest()
          await done('Request withdrawn.')
        }}
      />
      <RequestAccessDialog
        open={dialog === 'ask'}
        roles={requestable}
        onClose={() => setDialog(null)}
        onAsk={async (input) => {
          await organizerApi.requestAccess(input)
          setDialog(null)
          await done('Request sent: an owner or an access administrator decides it.')
        }}
      />
      <MemberDrawer
        member={member}
        canManage={permissions.manage}
        canInvite={permissions.invite}
        isOwner={isOwner}
        roles={data.assignableRoles}
        onClose={() => setMember(null)}
        onChangeRoles={async (target, roles) => {
          const result = await stepped(() => organizerApi.changeMemberRoles(target, roles))
          setMember(null)
          await done(outcome(result, 'Roles changed.'))
        }}
        onRemove={async (target) => {
          await organizerApi.removeMember(target)
          setMember(null)
          await done(target.status === 'invited' ? 'Invitation withdrawn.' : 'Access removed.')
        }}
        onResend={async (target) => {
          await organizerApi.resendInvitation(target)
          setMember(null)
          await done(`Invitation sent again to ${target.email}.`)
        }}
        onTransfer={async (target) => {
          await stepped(() => organizerApi.transferOwnership(target))
          setMember(null)
          await done(`Ownership offered to ${target.name || target.email}: they accept, then a second owner approves.`)
        }}
      />
      <AccessActivityDialog open={dialog === 'activity'} items={activity.items} onClose={() => setDialog(null)} />
      <StepUpDialog open={stepUp !== null} onConfirm={(password) => stepUp?.confirm(password) ?? Promise.resolve()} onCancel={() => stepUp?.cancel()} />
    </div>
  )
}

function TeamAccessSkeleton() {
  return (
    <div className="org-overview" aria-busy="true">
      <span role="status" className="visually-hidden">
        Loading your team
      </span>
      <div className="org-skeleton org-skeleton--hero" />
      <div className="org-ta-figures">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="org-skeleton org-skeleton--kpi" />
        ))}
      </div>
      <div className="org-ta__row org-ta__row--main">
        <div className="org-skeleton org-skeleton--card-lg" />
        <div className="org-skeleton org-skeleton--card-lg" />
      </div>
    </div>
  )
}

/**
 * Team & Access: the organization's members, their roles and permission groups, invitations
 * and access requests. Live: members, open invitations, roles as permission groups and the roles
 * the signed-in member may give (backend P12.16), inviting with one or more roles, resending,
 * withdrawing, changing roles and ending access, access requests and their decisions, ownership
 * transfer and the password step-up before a privileged grant (P12.3, D-058), the competition
 * filter (P5.6) and Recent Access Activity (the activity feed, P4.4).
 */
export function TeamAccessPage() {
  useDocumentTitle('Team & Access')
  const team = useTeamAccess()
  return (
    <ResourceView resource={team} skeleton={<TeamAccessSkeleton />} errorTitle="We couldn't load your team" empty={emptyTeamAccess}>
      {(data) => <TeamAccessView data={data} refresh={team.refresh} />}
    </ResourceView>
  )
}
