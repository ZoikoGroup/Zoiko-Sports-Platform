import { CircleAlert, X } from 'lucide-react'
import type { FormEvent, ReactNode } from 'react'

/** A labelled form field with its error under it (shared by the Organizer forms). */
export function Field({ id, label, error, children }: { id: string; label: string; error?: string; children: ReactNode }) {
  return (
    <div className={`org-form__field${error ? ' is-invalid' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {children}
      {error && (
        <p className="org-form__error" id={`${id}-error`}>
          {error}
        </p>
      )}
    </div>
  )
}

interface DialogFrameProps {
  titleId: string
  title: string
  onClose: () => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  submitLabel: string
  saving: boolean
  /** Why the server did not accept the submission. */
  error: string
  children: ReactNode
}

/** The form inside a centered dialog: title, fields, the server's answer, Cancel and submit. */
export function DialogFrame({ titleId, title, onClose, onSubmit, submitLabel, saving, error, children }: DialogFrameProps) {
  return (
    <form className="org-form" onSubmit={onSubmit} noValidate aria-busy={saving}>
      <header className="org-form__head">
        <h2 id={titleId}>{title}</h2>
        <button type="button" className="org-icon-button" onClick={onClose} aria-label="Close">
          <X size={22} aria-hidden="true" />
        </button>
      </header>
      <div className="org-form__grid">{children}</div>
      {error && (
        <p className="org-banner org-banner--critical" role="alert">
          <CircleAlert size={20} aria-hidden="true" />
          <span>{error}</span>
        </p>
      )}
      <footer className="org-form__actions">
        <button type="button" className="org-btn org-btn--secondary" onClick={onClose}>
          Cancel
        </button>
        <button type="submit" className="org-btn org-btn--primary" disabled={saving}>
          {saving ? 'Saving…' : submitLabel}
        </button>
      </footer>
    </form>
  )
}
