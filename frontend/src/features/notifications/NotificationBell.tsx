import { Bell, Check, CircleAlert, RefreshCw, Settings } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { describeError } from '../../api/resource'
import { useAuth } from '../../auth/AuthContext'
import { Menu } from '../organizer/components/Menu'
import { formatRelativeDay } from '../organizer/format'
import { badgeText, notificationsApi, type Badges, type Notification, type NotificationView } from './api'
import { NotificationSettings } from './NotificationSettings'
import { useBadges } from './useBadges'
import './notifications.css'

const VIEWS: { value: NotificationView; label: string; empty: string }[] = [
  { value: 'all', label: 'All', empty: "You're all caught up." },
  { value: 'unread', label: 'Unread', empty: 'No unread notifications.' },
  { value: 'acknowledgment', label: 'Needs acknowledgment', empty: 'Nothing is waiting for your acknowledgment.' },
]

type ListState =
  | { status: 'loading' }
  | { status: 'ready'; items: Notification[]; next: string | null }
  | { status: 'error'; message: string }

const LOAD_FAILED = "We couldn't load your notifications. Please try again."

interface InboxProps {
  badges: Badges | null
  onChanged: () => Promise<void>
  onOpen: (notification: Notification) => void
}

function Inbox({ badges, onChanged, onOpen }: InboxProps) {
  const [view, setView] = useState<NotificationView>('all')
  const [attempt, setAttempt] = useState(0)
  // Each read is keyed by what was asked; a newer question shows "loading" until it answers.
  const key = `${view}:${attempt}`
  const [answer, setAnswer] = useState<{ key: string; list: ListState } | null>(null)
  const list: ListState = answer?.key === key ? answer.list : { status: 'loading' }
  const setList = (next: ListState) => setAnswer({ key, list: next })
  const [loadingMore, setLoadingMore] = useState(false)
  const [confirming, setConfirming] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [itemError, setItemError] = useState<{ id: string; message: string } | null>(null)
  const [announcement, setAnnouncement] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const asked = `${view}:${attempt}`
    notificationsApi
      .list(view, null, controller.signal)
      .then((page) => setAnswer({ key: asked, list: { status: 'ready', items: page.items, next: page.next } }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setAnswer({ key: asked, list: { status: 'error', message: describeError(error, LOAD_FAILED) } })
      })
    return () => controller.abort()
  }, [view, attempt])

  const replace = (updated: Notification) =>
    setAnswer((current) =>
      current && current.list.status === 'ready'
        ? { ...current, list: { ...current.list, items: current.list.items.map((n) => (n.id === updated.id ? updated : n)) } }
        : current,
    )

  async function loadMore() {
    if (list.status !== 'ready' || !list.next) return
    setLoadingMore(true)
    try {
      const page = await notificationsApi.list(view, list.next)
      setList({ status: 'ready', items: [...list.items, ...page.items], next: page.next })
    } catch (error) {
      setAnnouncement(describeError(error, LOAD_FAILED))
    } finally {
      setLoadingMore(false)
    }
  }

  async function open(n: Notification) {
    if (!n.read) await notificationsApi.setRead(n.id, true).catch(() => undefined)
    void onChanged()
    onOpen(n)
  }

  async function markUnread(n: Notification) {
    try {
      replace(await notificationsApi.setRead(n.id, false))
      setAnnouncement(`Marked “${n.title}” as unread.`)
      void onChanged()
    } catch (error) {
      setItemError({ id: n.id, message: describeError(error, "We couldn't change it. Please try again.") })
    }
  }

  async function markAllRead() {
    setBusy(true)
    try {
      const updated = await notificationsApi.readAll(badges?.asOf ?? null)
      setAnnouncement(updated === 1 ? '1 notification marked as read.' : `${updated} notifications marked as read.`)
      await onChanged()
      setAttempt((a) => a + 1)
    } catch (error) {
      setAnnouncement(describeError(error, "We couldn't mark them as read. Please try again."))
    } finally {
      setBusy(false)
    }
  }

  async function acknowledge(n: Notification) {
    setBusy(true)
    setItemError(null)
    try {
      const receipt = await notificationsApi.acknowledge(n.id, n.revision)
      replace({
        ...n,
        read: true,
        acknowledgment: n.acknowledgment && {
          ...n.acknowledgment,
          state: 'acknowledged',
          acknowledgedAt: receipt.acknowledgedAt,
          receiptId: receipt.receiptId,
        },
      })
      setConfirming(null)
      setAnnouncement(`Receipt recorded for “${n.title}”.`)
      void onChanged()
    } catch (error) {
      setConfirming(null)
      setItemError({ id: n.id, message: describeError(error, "We couldn't record your acknowledgment. Please try again.") })
    } finally {
      setBusy(false)
    }
  }

  const empty = VIEWS.find((v) => v.value === view)?.empty ?? ''

  return (
    <>
      <div className="org-notifications__head">
        <h2>Notifications</h2>
        {badges && <span data-testid="notifications-unread">{badges.unread} unread</span>}
      </div>
      <div className="ntf-tabs" role="group" aria-label="Show">
        {VIEWS.map((v) => (
          <button
            key={v.value}
            type="button"
            className="ntf-tab"
            aria-pressed={view === v.value}
            onClick={() => {
              setConfirming(null)
              setItemError(null)
              setView(v.value)
            }}
          >
            {v.label}
            {v.value === 'acknowledgment' && badges && badges.needsAcknowledgment > 0 && ` (${badges.needsAcknowledgment})`}
          </button>
        ))}
      </div>
      <p className="visually-hidden" role="status">
        {announcement}
      </p>

      {list.status === 'loading' && (
        <p className="ntf-message" role="status" aria-busy="true" data-testid="notifications-loading">
          Loading notifications…
        </p>
      )}
      {list.status === 'error' && (
        <div className="ntf-message ntf-message--error" role="alert">
          <CircleAlert size={18} aria-hidden="true" /> {list.message}{' '}
          <button type="button" className="ntf-link" onClick={() => setAttempt((a) => a + 1)}>
            <RefreshCw size={16} aria-hidden="true" /> Try again
          </button>
        </div>
      )}
      {list.status === 'ready' && (
        <ul className="org-notifications__list" data-testid="notification-list">
          {list.items.length === 0 && <li className="ntf-message">{empty}</li>}
          {list.items.map((n) => (
            <NotificationItem
              key={n.id}
              notification={n}
              confirming={confirming === n.id}
              busy={busy}
              error={itemError?.id === n.id ? itemError.message : null}
              onOpen={() => void open(n)}
              onUnread={() => void markUnread(n)}
              onConfirm={() => {
                setItemError(null)
                setConfirming(n.id)
              }}
              onCancel={() => setConfirming(null)}
              onAcknowledge={() => void acknowledge(n)}
            />
          ))}
        </ul>
      )}

      <div className="ntf-footer">
        {list.status === 'ready' && list.next && (
          <button type="button" className="ntf-link" onClick={() => void loadMore()} disabled={loadingMore}>
            {loadingMore ? 'Loading…' : 'Load more'}
          </button>
        )}
        {badges && badges.unread > 0 && (
          <button type="button" className="ntf-link" onClick={() => void markAllRead()} disabled={busy}>
            <Check size={16} aria-hidden="true" /> Mark all as read
          </button>
        )}
      </div>
    </>
  )
}

interface ItemProps {
  notification: Notification
  confirming: boolean
  busy: boolean
  error: string | null
  onOpen: () => void
  onUnread: () => void
  onConfirm: () => void
  onCancel: () => void
  onAcknowledge: () => void
}

function NotificationItem({ notification: n, confirming, busy, error, onOpen, onUnread, onConfirm, onCancel, onAcknowledge }: ItemProps) {
  const confirmRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (confirming) confirmRef.current?.focus()
  }, [confirming])
  const ack = n.acknowledgment
  const pending = ack?.state === 'pending' && n.state === 'active'

  return (
    <li className={n.read ? undefined : 'is-unread'} data-testid="notification">
      <button type="button" className="ntf-open" onClick={onOpen}>
        <span className="org-notifications__title">
          {!n.read && <span className="visually-hidden">Unread: </span>}
          {n.title}
        </span>
        <span className="org-notifications__detail">{n.body}</span>
        <span className="org-notifications__time">
          {formatRelativeDay(n.occurredAt)}
          {n.state === 'superseded' && ' · Replaced by a newer notification'}
          {n.state === 'retracted' && ' · No longer needs you'}
        </span>
      </button>
      <div className="ntf-actions">
        {pending && !confirming && (
          <button type="button" className="org-btn org-btn--primary ntf-small" onClick={onConfirm}>
            Confirm receipt
          </button>
        )}
        {n.read && (
          <button type="button" className="ntf-link" onClick={onUnread} aria-label={`Mark “${n.title}” as unread`}>
            Mark unread
          </button>
        )}
      </div>
      {pending && confirming && (
        <div className="ntf-confirm" role="group" aria-label={`Confirm receipt of ${n.title}`}>
          <p>
            Confirm you received this (revision {n.revision}). This records a receipt only: it doesn't answer or change the
            request.
          </p>
          <div className="ntf-actions">
            <button ref={confirmRef} type="button" className="org-btn org-btn--primary ntf-small" onClick={onAcknowledge} disabled={busy}>
              {busy ? 'Recording…' : 'Confirm'}
            </button>
            <button type="button" className="org-btn org-btn--secondary ntf-small" onClick={onCancel} disabled={busy}>
              Cancel
            </button>
          </div>
        </div>
      )}
      {ack?.state === 'acknowledged' && ack.acknowledgedAt && (
        <p className="ntf-receipt" data-testid="notification-receipt">
          <Check size={16} aria-hidden="true" /> Receipt recorded {formatRelativeDay(ack.acknowledgedAt)}
          {ack.receiptId && ` · ${ack.receiptId.slice(0, 8)}`}
        </p>
      )}
      {ack && ['superseded', 'revoked', 'waived'].includes(ack.state) && ack.reason && <p className="ntf-note">{ack.reason}</p>}
      {error && (
        <p className="ntf-message ntf-message--error" role="alert">
          {error}
        </p>
      )}
    </li>
  )
}

interface NotificationBellProps {
  /** Where opening a notification leads in this workspace, or null to stay put. */
  pathFor: (notification: Notification) => string | null
  /** Navigates (the workspace's router). */
  navigate: (path: string) => void
  /** Extra content under the list, e.g. a link to the Action Center. */
  footer?: (close: () => void) => ReactNode
}

/** The top bar's bell: unread count, and the inbox in a panel (Doc 04 WF-04A–E). */
export function NotificationBell({ pathFor, navigate, footer }: NotificationBellProps) {
  const { session } = useAuth()
  const contextId = session?.authenticated ? (session.context?.id ?? null) : null
  const { badges, refresh } = useBadges(contextId)
  const unread = badges?.unread ?? 0
  const [settingsOpen, setSettingsOpen] = useState(false)

  return (
    <>
      <Menu
        label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
        kind="dialog"
        align="end"
        triggerClassName="org-icon-button"
        panelClassName="org-notifications"
        trigger={
          <>
            <Bell size={24} aria-hidden="true" />
            {unread > 0 && (
              <span className="org-icon-button__count" aria-hidden="true" data-testid="notification-count">
                {badgeText(unread)}
              </span>
            )}
          </>
        }
      >
        {(close) => (
          <>
            <Inbox
              badges={badges}
              onChanged={refresh}
              onOpen={(n) => {
                const path = pathFor(n)
                close()
                if (path) navigate(path)
              }}
            />
            <div className="ntf-footer">
              <button
                type="button"
                className="ntf-link"
                onClick={() => {
                  close()
                  setSettingsOpen(true)
                }}
              >
                <Settings size={16} aria-hidden="true" /> Notification settings
              </button>
            </div>
            {footer?.(close)}
          </>
        )}
      </Menu>
      <NotificationSettings open={settingsOpen} onClose={() => setSettingsOpen(false)} />
    </>
  )
}
