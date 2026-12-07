import { useState } from 'react'
import { describeError } from '../../../api/resource'

const SAVE_FAILED = "We couldn't save this. Please try again."

/** Sends a validated form to the server; the dialog stays open with the reason if it is not accepted. */
export function useSubmission<T>(save: (input: T) => Promise<void>, onSaved: () => void) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  async function submit(input: T) {
    setSaving(true)
    setError('')
    try {
      await save(input)
      onSaved()
    } catch (failure) {
      setError(describeError(failure, SAVE_FAILED))
    } finally {
      setSaving(false)
    }
  }
  return { saving, error, submit, clearError: () => setError('') }
}
