import React, { useCallback, useRef, useState } from 'react'

// Einheitliche Rückfrage ("Bist du sicher?") statt window.confirm (2026-10-05).
// Nutzung:
//   if (!(await ask({ title, text, confirmLabel }))) return
//   ... {dialog} im JSX rendern
// Mit Textfeld (2026-10-06): ask({ title, text, input: { placeholder, minLength } }) liefert
// den Text (string) oder false.
export function useConfirm() {
  const [state, setState] = useState(null)
  const [value, setValue] = useState('')
  const resolver = useRef(null)

  const ask = useCallback((options) => new Promise((resolve) => {
    resolver.current = resolve
    setValue('')
    setState(options)
  }), [])

  const close = (answer) => {
    setState(null)
    if (resolver.current) resolver.current(answer)
    resolver.current = null
  }
  const minLength = state?.input?.minLength || 0

  const dialog = state ? (
    <div className="fixed inset-0 z-[60] bg-fp-dark/80 flex items-center justify-center px-4" onClick={() => close(false)}>
      <div role="dialog" aria-modal="true" className="w-full max-w-md bg-fp-dark-50 border border-fp-amber/40 rounded-lg p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}>
        <h3 className="text-lg font-semibold text-fp-silver">{state.title || 'Bitte prüfen'}</h3>
        <p className="mt-3 text-sm text-fp-silver/80 whitespace-pre-line">{state.text}</p>
        {state.input && (
          <textarea aria-label={state.input.placeholder || state.title || 'Eingabe'} autoFocus value={value} onChange={(e) => setValue(e.target.value)} rows={3} maxLength={state.input.maxLength || 500}
            placeholder={state.input.placeholder || ''}
            className="mt-3 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
        )}
        <div className="mt-6 flex flex-wrap justify-end gap-3">
          <button type="button" onClick={() => close(false)}
            className="px-4 py-2 rounded-lg border border-fp-cyan/30 text-fp-silver text-sm hover:border-fp-cyan">
            {state.cancelLabel || 'Nochmal ändern'}
          </button>
          <button type="button" onClick={() => close(state.input ? value.trim() : true)} disabled={state.input && value.trim().length < minLength}
            className="px-4 py-2 rounded-lg bg-fp-amber text-fp-dark text-sm font-medium hover:bg-fp-cyan disabled:opacity-50">
            {state.confirmLabel || 'Ja, stimmt so'}
          </button>
        </div>
      </div>
    </div>
  ) : null

  return [dialog, ask]
}
