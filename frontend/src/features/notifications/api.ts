/**
 * Notifications (backend P7, notifications module): the person's own notices in the workspace
 * they act in, shared by every workspace's top bar.
 *
 * GET  /api/v1/me/badges/                              the bell's counts (polled; ETag, so unchanged = 304)
 * GET  /api/v1/me/notifications/?view=all|unread|acknowledgment   newest first, cursor pages
 * POST /api/v1/me/notifications/{id}/read/ · /unread/   read state (opening the bell changes nothing)
 * POST /api/v1/me/notifications/read-all/ {as_of}      everything up to the watermark the person saw
 * POST /api/v1/me/notifications/{id}/acknowledge/ {revision}   + Idempotency-Key; returns the receipt
 * GET|PUT /api/v1/me/notification-preferences/         the person's choices per category and channel (P7.5)
 */
import { newIdempotencyKey, request } from '../../api/client'

export type NotificationView = 'all' | 'unread' | 'acknowledgment'

export interface Acknowledgment {
  state: 'pending' | 'acknowledged' | 'waived' | 'superseded' | 'revoked'
  revision: number
  dueAt: string | null
  overdue: boolean
  acknowledgedAt: string | null
  receiptId: string | null
  reason: string
}

export interface Notification {
  id: string
  kind: string
  priority: 'critical' | 'high' | 'normal' | 'info'
  state: 'active' | 'superseded' | 'retracted' | 'expired'
  title: string
  body: string
  revision: number
  occurredAt: string
  read: boolean
  target: { type: string; id: string }
  acknowledgment: Acknowledgment | null
}

export interface Badges {
  unread: number
  needsAcknowledgment: number
  asOf: string
}

export interface NotificationPage {
  items: Notification[]
  /** The next page's path, or null on the last page. */
  next: string | null
}

export interface Receipt {
  receiptId: string
  revision: number
  acknowledgedAt: string
}

interface ApiAcknowledgment {
  state: Acknowledgment['state']
  revision: number
  due_at: string | null
  overdue: boolean
  acknowledged_at: string | null
  receipt_id: string | null
  reason: string
}

interface ApiNotification {
  id: string
  kind: string
  priority: Notification['priority']
  state: Notification['state']
  title: string
  body: string
  revision: number
  occurred_at: string
  read: boolean
  target: { type: string; id: string }
  acknowledgment: ApiAcknowledgment | null
}

export type PreferenceChannel = 'in_app' | 'email'

export interface ChannelSetting {
  enabled: boolean
  /** Required or not offered: it can't be changed. */
  locked: boolean
  offered: boolean
}

export interface PreferenceCategory {
  category: string
  name: string
  description: string
  requiredBecause: string
  inApp: ChannelSetting
  email: ChannelSetting
}

export interface NotificationPreferences {
  /** False while email is switched off for the whole platform; choices still apply later. */
  emailAvailable: boolean
  categories: PreferenceCategory[]
}

export interface PreferenceChange {
  category: string
  channel: PreferenceChannel
  enabled: boolean
}

interface ApiPreferences {
  email_available: boolean
  categories: { category: string; name: string; description: string; required_because: string; in_app: ChannelSetting; email: ChannelSetting }[]
}

function toPreferences(r: ApiPreferences): NotificationPreferences {
  return {
    emailAvailable: r.email_available,
    categories: r.categories.map((c) => ({
      category: c.category,
      name: c.name,
      description: c.description,
      requiredBecause: c.required_because,
      inApp: c.in_app,
      email: c.email,
    })),
  }
}

const BASE = '/api/v1/me/notifications/'
const PREFERENCES = '/api/v1/me/notification-preferences/'

export function toNotification(n: ApiNotification): Notification {
  const a = n.acknowledgment
  return {
    id: n.id,
    kind: n.kind,
    priority: n.priority,
    state: n.state,
    title: n.title,
    body: n.body,
    revision: n.revision,
    occurredAt: n.occurred_at,
    read: n.read,
    target: n.target,
    acknowledgment: a && {
      state: a.state,
      revision: a.revision,
      dueAt: a.due_at,
      overdue: a.overdue,
      acknowledgedAt: a.acknowledged_at,
      receiptId: a.receipt_id,
      reason: a.reason,
    },
  }
}

/** A cursor link from the API (absolute) as a same-origin path. */
function pathOf(link: string | null): string | null {
  if (!link) return null
  const url = new URL(link, window.location.origin)
  return `${url.pathname}${url.search}`
}

export const notificationsApi = {
  badges: (signal?: AbortSignal): Promise<Badges> =>
    request<{ notifications: { unread: number; needs_acknowledgment: number }; as_of: string }>('GET', '/api/v1/me/badges/', undefined, { signal }).then((r) => ({
      unread: r.notifications.unread,
      needsAcknowledgment: r.notifications.needs_acknowledgment,
      asOf: r.as_of,
    })),

  list: (view: NotificationView, next?: string | null, signal?: AbortSignal): Promise<NotificationPage> =>
    request<{ next: string | null; results: ApiNotification[] }>('GET', next ?? `${BASE}?view=${view}`, undefined, { signal }).then((r) => ({
      items: r.results.map(toNotification),
      next: pathOf(r.next),
    })),

  setRead: (id: string, read: boolean): Promise<Notification> =>
    request<ApiNotification>('POST', `${BASE}${encodeURIComponent(id)}/${read ? 'read' : 'unread'}/`).then(toNotification),

  readAll: (asOf: string | null): Promise<number> =>
    request<{ updated: number }>('POST', `${BASE}read-all/`, asOf ? { as_of: asOf } : {}).then((r) => r.updated),

  acknowledge: (id: string, revision: number, key = newIdempotencyKey()): Promise<Receipt> =>
    request<{ receipt_id: string; revision: number; acknowledged_at: string }>(
      'POST',
      `${BASE}${encodeURIComponent(id)}/acknowledge/`,
      { revision },
      { headers: { 'Idempotency-Key': key } },
    ).then((r) => ({ receiptId: r.receipt_id, revision: r.revision, acknowledgedAt: r.acknowledged_at })),

  preferences: (signal?: AbortSignal): Promise<NotificationPreferences> =>
    request<ApiPreferences>('GET', PREFERENCES, undefined, { signal }).then(toPreferences),

  savePreferences: (changes: PreferenceChange[]): Promise<NotificationPreferences> =>
    request<ApiPreferences>('PUT', PREFERENCES, { preferences: changes }).then(toPreferences),
}

/** The bell's badge: 99+ above 99 (Doc 04). */
export function badgeText(count: number): string {
  return count > 99 ? '99+' : String(count)
}
