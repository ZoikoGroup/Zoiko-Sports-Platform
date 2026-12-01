import { useCallback, useEffect, useRef, useState } from 'react'

/** How often the page fetches fresh data while it is visible, and how stale it may be on return. */
export const REFRESH_INTERVAL_MS = 60_000
const STALE_ON_RETURN_MS = 30_000

export type RefreshState = 'idle' | 'refreshing' | 'failed'

/**
 * Keeps a page's data current until live server push exists (backend P10): a quiet refresh
 * every REFRESH_INTERVAL_MS while the tab is visible, and at once when the person comes back to
 * a tab whose data is older than STALE_ON_RETURN_MS. Nothing runs while the tab is hidden.
 * A failed refresh keeps the data on screen and reports `failed`, so the page can say so.
 */
export function useAutoRefresh(refresh: (options: { quiet?: boolean }) => Promise<unknown>, enabled: boolean) {
  const [state, setState] = useState<RefreshState>('idle')
  // When the data was last fetched or attempted; set when polling starts (the page just loaded).
  const lastAttempt = useRef(0)
  const running = useRef(false)

  const run = useCallback(async () => {
    if (running.current) return
    running.current = true
    lastAttempt.current = Date.now()
    setState('refreshing')
    const data = await refresh({ quiet: true })
    running.current = false
    setState(data === null ? 'failed' : 'idle')
  }, [refresh])

  useEffect(() => {
    // No backend behind the page (not connected): nothing to poll.
    if (!enabled) return
    lastAttempt.current = Date.now()
    const visible = () => document.visibilityState === 'visible'
    const timer = window.setInterval(() => {
      if (visible()) void run()
    }, REFRESH_INTERVAL_MS)
    const onReturn = () => {
      if (visible() && Date.now() - lastAttempt.current >= STALE_ON_RETURN_MS) void run()
    }
    document.addEventListener('visibilitychange', onReturn)
    window.addEventListener('focus', onReturn)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onReturn)
      window.removeEventListener('focus', onReturn)
    }
  }, [run, enabled])

  return { state, refreshNow: run }
}
