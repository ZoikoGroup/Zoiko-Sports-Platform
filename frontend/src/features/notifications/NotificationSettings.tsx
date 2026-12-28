import { CircleAlert, Lock, RefreshCw, X } from 'lucide-react'
import { useEffect, useId, useState, type FormEvent } from 'react'
import { describeError } from '../../api/resource'
import { Dialog } from '../organizer/components/Dialog'
import { notificationsApi, type ChannelSetting, type NotificationPreferences, type PreferenceCategory, type PreferenceChange, type PreferenceChannel } from './api'

type Load = { status: 'loading' } | { status: 'ready'; data: NotificationPreferences } | { status: 'error'; message: string }

const LOAD_FAILED = "We couldn't load your notification settings. Please try again."
const CHANNELS: { value: PreferenceChannel; label: string; pick: (c: PreferenceCategory) => ChannelSetting }[] = [
  { value: 'in_app', label: 'In-app', pick: (c) => c.inApp },
  { value: 'email', label: 'Email', pick: (c) => c.email },
]

const keyOf = (category: string, channel: PreferenceChannel) => `${category}:${channel}`

interface FormProps {
  titleId: string
  onClose: () => void
}

/** The dialog's content: mounted when the dialog opens, so every opening reads the saved choices. */
function SettingsForm({ titleId, onClose }: FormProps) {
  const [attempt, setAttempt] = useState(0)
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  // Choices changed in this dialog and not saved yet, by "category:channel".
  const [draft, setDraft] = useState<Record<string, boolean>>({})
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [announcement, setAnnouncement] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    notificationsApi
      .preferences(controller.signal)
      .then((data) => setLoad({ status: 'ready', data }))
      .catch((failure: unknown) => {
        if (!controller.signal.aborted) setLoad({ status: 'error', message: describeError(failure, LOAD_FAILED) })
      })
    return () => controller.abort()
  }, [attempt])

  const changes: PreferenceChange[] =
    load.status === 'ready'
      ? load.data.categories.flatMap((c) =>
          CHANNELS.flatMap(({ value, pick }) => {
            const wanted = draft[keyOf(c.category, value)]
            return wanted === undefined || wanted === pick(c).enabled ? [] : [{ category: c.category, channel: value, enabled: wanted }]
          }),
        )
      : []

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (changes.length === 0) return
    setSaving(true)
    setError('')
    try {
      const data = await notificationsApi.savePreferences(changes)
      setLoad({ status: 'ready', data })
      setDraft({})
      setAnnouncement('Saved. Your choices apply to new notifications.')
    } catch (failure) {
      setError(describeError(failure, "We couldn't save your choices. Please try again."))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="org-form" onSubmit={(event) => void save(event)} noValidate aria-busy={saving} data-testid="notification-settings">
      <header className="org-form__head">
        <h2 id={titleId}>Notification Settings</h2>
        <button type="button" className="org-icon-button" onClick={onClose} aria-label="Close">
          <X size={22} aria-hidden="true" />
        </button>
      </header>
      <p className="org-form__note">Choose the optional notifications you get. Notifications you need for your work are always on. Changes apply to new notifications only.</p>

      {load.status === 'loading' && (
        <p className="ntf-message" role="status" aria-busy="true">
          Loading your settings…
        </p>
      )}
      {load.status === 'error' && (
        <div className="ntf-message ntf-message--error" role="alert">
          <CircleAlert size={18} aria-hidden="true" /> {load.message}{' '}
          <button
            type="button"
            className="ntf-link"
            onClick={() => {
              setLoad({ status: 'loading' })
              setAttempt((a) => a + 1)
            }}
          >
            <RefreshCw size={16} aria-hidden="true" /> Try again
          </button>
        </div>
      )}
      {load.status === 'ready' && (
        <>
          {!load.data.emailAvailable && (
            <p className="org-form__note" data-testid="notification-email-off">
              Email copies start once email is switched on for the platform. Your email choices are kept until then.
            </p>
          )}
          <div className="ntf-prefs">
            {load.data.categories.map((c) => (
              <fieldset key={c.category} className="ntf-prefs__row">
                <legend className="ntf-prefs__name">{c.name}</legend>
                <p className="ntf-prefs__description">{c.description}</p>
                <div className="ntf-prefs__channels">
                  {CHANNELS.map(({ value, label, pick }) => {
                    const setting = pick(c)
                    if (!setting.offered) {
                      return (
                        <span key={value} className="ntf-prefs__unused">
                          {label}: not used
                        </span>
                      )
                    }
                    const checked = draft[keyOf(c.category, value)] ?? setting.enabled
                    return (
                      <label key={value} className="ntf-prefs__channel">
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={setting.locked || saving}
                          aria-describedby={setting.locked ? `${titleId}-${c.category}-why` : undefined}
                          onChange={(event) => {
                            const enabled = event.target.checked
                            setAnnouncement('')
                            setDraft((current) => ({ ...current, [keyOf(c.category, value)]: enabled }))
                          }}
                        />
                        {label}
                        {setting.locked && (
                          <span className="ntf-prefs__locked">
                            <Lock size={14} aria-hidden="true" /> Always on
                          </span>
                        )}
                      </label>
                    )
                  })}
                </div>
                {c.requiredBecause && (c.inApp.locked || c.email.locked) && (
                  <p className="ntf-prefs__why" id={`${titleId}-${c.category}-why`}>
                    {c.requiredBecause}
                  </p>
                )}
              </fieldset>
            ))}
          </div>
        </>
      )}

      {/* Always rendered, so screen readers announce the text when it appears. */}
      <p className={announcement ? 'org-form__note ntf-prefs__saved' : 'visually-hidden'} role="status">
        {announcement}
      </p>
      {error && (
        <p className="org-form__error" role="alert">
          {error}
        </p>
      )}
      <footer className="org-form__actions">
        <button type="button" className="org-btn org-btn--secondary" onClick={onClose}>
          Close
        </button>
        <button type="submit" className="org-btn org-btn--primary" disabled={saving || changes.length === 0}>
          {saving ? 'Saving…' : 'Save'}
        </button>
      </footer>
    </form>
  )
}

interface NotificationSettingsProps {
  open: boolean
  onClose: () => void
}

/** Notification preferences (Doc 04 WF-04G, D-059): optional categories per channel; required ones locked. */
export function NotificationSettings({ open, onClose }: NotificationSettingsProps) {
  const titleId = `${useId()}-title`
  return (
    <Dialog open={open} onClose={onClose} labelledBy={titleId}>
      <SettingsForm titleId={titleId} onClose={onClose} />
    </Dialog>
  )
}
