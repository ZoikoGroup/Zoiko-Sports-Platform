import { useCallback, useEffect, useState } from 'react'
import { notificationsApi, type Badges } from './api'

/** How often the bell's counts are read while the page is visible (Doc 04: no push yet, P10). */
export const POLL_MS = 60_000

/**
 * The bell's counts for the workspace the person acts in: read on mount, every minute while the
 * page is visible and when the person comes back to it. Null while unknown (never a false zero),
 * including right after a workspace switch.
 */
export function useBadges(contextId: string | null) {
  const [read, setRead] = useState<{ contextId: string; badges: Badges } | null>(null)

  const refresh = useCallback(async () => {
    if (!contextId) return
    try {
      const badges = await notificationsApi.badges()
      setRead({ contextId, badges })
    } catch {
      // Keep the last known counts; the panel says when its own read fails.
    }
  }, [contextId])

  useEffect(() => {
    if (!contextId) return
    const poll = () => {
      if (document.visibilityState === 'visible') void refresh()
    }
    const first = window.setTimeout(() => void refresh(), 0)
    const timer = window.setInterval(poll, POLL_MS)
    document.addEventListener('visibilitychange', poll)
    return () => {
      window.clearTimeout(first)
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', poll)
    }
  }, [contextId, refresh])

  return { badges: read && read.contextId === contextId ? read.badges : null, refresh }
}
