/**
 * Reports & Analytics: "Create Report" and "Export Report". Both send to the server and show its
 * answer; until the reports module exists (backend P12.4) that answer is that the action isn't
 * available yet, and nothing is kept in the browser.
 */
import { useId, useRef, useState, type FormEvent } from 'react'
import type { NewReport, ReportExport, ReportKind, ReportsFilters, SavedReport } from '../api/types'
import { Dialog } from '../components/Dialog'
import { DialogFrame, Field } from '../components/FormDialog'
import { useSubmission } from '../components/useSubmission'
import { formatPeriod, regionScope, REPORT_KIND_LABELS, REPORT_KINDS } from './reports'

const NAME_MAX = 120

/** What the current filters cover, in words ("All authorized competitions · Global · Nov 1, 2026 – Dec 14, 2026"). */
function FiltersSummary({ filters, competitionName }: { filters: ReportsFilters; competitionName: string | null }) {
  return (
    <p className="org-rp-dialog__scope">
      <strong>Covers:</strong> {competitionName ?? 'All authorized competitions'} · {regionScope(filters.region)} · {formatPeriod(filters.from, filters.to)}
    </p>
  )
}

interface CreateProps {
  open: boolean
  filters: ReportsFilters
  competitionName: string | null
  onClose: () => void
  onCreate: (input: NewReport) => Promise<void>
}

export function CreateReportDialog({ open, filters, competitionName, onClose, onCreate }: CreateProps) {
  const id = useId()
  const [name, setName] = useState('')
  const [kind, setKind] = useState<ReportKind>('competition')
  const [error, setError] = useState('')
  const nameInput = useRef<HTMLInputElement>(null)
  const submission = useSubmission(onCreate, reset)

  function reset() {
    setName('')
    setKind('competition')
    setError('')
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = name.trim()
    const problem = !trimmed ? 'Give the report a name.' : trimmed.length > NAME_MAX ? `Keep the name to ${NAME_MAX} characters.` : ''
    setError(problem)
    if (problem) {
      nameInput.current?.focus()
      return
    }
    void submission.submit({ name: trimmed, kind, filters })
  }

  const close = () => {
    reset()
    submission.clearError()
    onClose()
  }

  return (
    <Dialog open={open} onClose={close} labelledBy={`${id}-title`}>
      <DialogFrame titleId={`${id}-title`} title="Create Report" onClose={close} onSubmit={submit} submitLabel="Create Report" saving={submission.saving} error={submission.error}>
        <Field id={`${id}-name`} label="Report name" error={error}>
          <input
            ref={nameInput}
            id={`${id}-name`}
            value={name}
            maxLength={NAME_MAX + 20}
            onChange={(e) => setName(e.target.value)}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? `${id}-name-error` : undefined}
            data-autofocus
          />
        </Field>
        <Field id={`${id}-kind`} label="Report type">
          <select id={`${id}-kind`} value={kind} onChange={(e) => setKind(e.target.value as ReportKind)}>
            {REPORT_KINDS.map((k) => (
              <option key={k} value={k}>
                {REPORT_KIND_LABELS[k]}
              </option>
            ))}
          </select>
        </Field>
        <FiltersSummary filters={filters} competitionName={competitionName} />
      </DialogFrame>
    </Dialog>
  )
}

interface ExportProps {
  open: boolean
  filters: ReportsFilters
  competitionName: string | null
  savedReports: SavedReport[]
  /** A saved report chosen with its "Open" link; null exports the current view. */
  initialReport: string | null
  onClose: () => void
  onExport: (input: ReportExport) => Promise<void>
}

export function ExportReportDialog({ open, filters, competitionName, savedReports, initialReport, onClose, onExport }: ExportProps) {
  const id = useId()
  const [chosen, setChosen] = useState<string | null>(null)
  const [format, setFormat] = useState<ReportExport['format']>('pdf')
  const submission = useSubmission(onExport, () => {
    setChosen(null)
    setFormat('pdf')
  })
  const picked = chosen ?? initialReport ?? ''
  const reportId = savedReports.some((r) => r.id === picked) ? picked : ''

  const close = () => {
    setChosen(null)
    setFormat('pdf')
    submission.clearError()
    onClose()
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submission.submit({ reportId: reportId || null, format, filters })
  }

  return (
    <Dialog open={open} onClose={close} labelledBy={`${id}-title`}>
      <DialogFrame titleId={`${id}-title`} title="Export Report" onClose={close} onSubmit={submit} submitLabel="Export" saving={submission.saving} error={submission.error}>
        <Field id={`${id}-report`} label="Report">
          <select id={`${id}-report`} value={reportId} onChange={(e) => setChosen(e.target.value)} data-autofocus>
            <option value="">Current view (the filters above)</option>
            {savedReports.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </Field>
        <fieldset className="org-rp-dialog__formats">
          <legend>Format</legend>
          {(['pdf', 'csv'] as const).map((f) => (
            <label key={f} className="org-rp-dialog__format">
              <input type="radio" name={`${id}-format`} value={f} checked={format === f} onChange={() => setFormat(f)} />
              {f === 'pdf' ? 'PDF summary' : 'CSV data'}
            </label>
          ))}
        </fieldset>
        {!reportId && <FiltersSummary filters={filters} competitionName={competitionName} />}
      </DialogFrame>
    </Dialog>
  )
}
