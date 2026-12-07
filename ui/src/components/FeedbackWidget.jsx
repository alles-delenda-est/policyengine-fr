import { useCallback, useEffect, useRef, useState } from 'react'
import { buildFeedbackPageTag } from '../lib/shareLinks.js'
import './FeedbackWidget.css'

// Public-by-design Supabase PostgREST endpoint & INSERT-only publishable anon key (same backend as CapiModel).
const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL || 'https://sqsqkspbwlvplbrypgpe.supabase.co'
const SUPABASE_ANON_KEY =
  import.meta.env.VITE_SUPABASE_ANON_KEY || 'sb_publishable_5YWOmdPqypr5KtxeNZffgQ_chgjlFVT'

export default function FeedbackWidget({ appName = 'policyengine-fr', getScenarioHash }) {
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState('')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [includeScenario, setIncludeScenario] = useState(true)
  const [honeypot, setHoneypot] = useState('')
  const [status, setStatus] = useState('idle') // idle | loading | success | error

  const triggerRef = useRef(null)
  const textareaRef = useRef(null)
  const closeTimerRef = useRef(null)
  const focusTimerRef = useRef(null)

  const reset = useCallback(() => {
    setMessage('')
    setName('')
    setEmail('')
    setHoneypot('')
    setIncludeScenario(true)
    setStatus('idle')
  }, [])

  const close = useCallback(() => {
    setOpen(false)
    clearTimeout(closeTimerRef.current)
    closeTimerRef.current = setTimeout(() => {
      reset()
      triggerRef.current?.focus()
    }, 150)
  }, [reset])

  useEffect(() => () => {
    clearTimeout(closeTimerRef.current)
    clearTimeout(focusTimerRef.current)
  }, [])

  useEffect(() => {
    if (!open) return undefined
    clearTimeout(closeTimerRef.current)
    focusTimerRef.current = setTimeout(() => textareaRef.current?.focus(), 0)
    const onKeyDown = (e) => {
      if (e.key === 'Escape') close()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => {
      clearTimeout(focusTimerRef.current)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open, close])

  const submit = useCallback(
    async (e) => {
      e.preventDefault()
      if (!message.trim()) return
      if (honeypot.trim()) {
        setStatus('success')
        return
      }
      setStatus('loading')
      const hash = typeof getScenarioHash === 'function' ? getScenarioHash() : window.location.hash
      const controller = new AbortController()
      const timeoutId = setTimeout(() => controller.abort(), 10_000)
      try {
        const res = await fetch(`${SUPABASE_URL}/rest/v1/feedback`, {
          method: 'POST',
          signal: controller.signal,
          headers: {
            'Content-Type': 'application/json',
            apikey: SUPABASE_ANON_KEY,
            Authorization: `Bearer ${SUPABASE_ANON_KEY}`,
            Prefer: 'return=minimal',
          },
          body: JSON.stringify({
            message: message.trim(),
            name: name.trim() || null,
            email: email.trim() || null,
            page: buildFeedbackPageTag(appName, { includeScenario, hash }),
          }),
        })
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        setStatus('success')
      } catch {
        setStatus('error')
      } finally {
        clearTimeout(timeoutId)
      }
    },
    [message, name, email, honeypot, includeScenario, appName, getScenarioHash]
  )

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className="pe-fbw-trigger"
        onClick={() => setOpen(true)}
        aria-label="Envoyer un retour ou signaler un problème"
        title="Votre avis / Feedback"
      >
        <span aria-hidden="true">✉</span>
        <span>Votre avis</span>
      </button>

      {open && (
        <div className="pe-fbw-overlay" onClick={close}>
          <div
            className="pe-fbw-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="pe-fbw-title"
            onClick={(e) => e.stopPropagation()}
          >
            <button type="button" className="pe-fbw-close" onClick={close} aria-label="Fermer">
              ×
            </button>

            {status === 'success' ? (
              <div className="pe-fbw-success">
                <div className="pe-fbw-success-icon" aria-hidden="true">
                  ✓
                </div>
                <h3 id="pe-fbw-title">Merci !</h3>
                <p>Votre commentaire a bien été enregistré.</p>
                <button type="button" className="pe-fbw-btn pe-fbw-btn-primary" onClick={close}>
                  Fermer
                </button>
              </div>
            ) : (
              <form onSubmit={submit} noValidate>
                <h3 id="pe-fbw-title">Votre avis</h3>
                <p className="pe-fbw-sub">
                  Questions, anomalies de calcul ou suggestions — tout est utile.
                </p>

                <label className="pe-fbw-field">
                  <span>
                    Message <em className="pe-fbw-req">*</em>
                  </span>
                  <textarea
                    ref={textareaRef}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder="Décrivez votre remarque ou question…"
                    maxLength={2000}
                    rows={4}
                    required
                    disabled={status === 'loading'}
                  />
                </label>

                <div className="pe-fbw-row2">
                  <label className="pe-fbw-field">
                    <span>
                      Nom <em className="pe-fbw-opt">optionnel</em>
                    </span>
                    <input
                      type="text"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Votre nom"
                      maxLength={100}
                      disabled={status === 'loading'}
                    />
                  </label>

                  <label className="pe-fbw-field">
                    <span>
                      Email <em className="pe-fbw-opt">optionnel</em>
                    </span>
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="votre@email.fr"
                      maxLength={254}
                      disabled={status === 'loading'}
                    />
                  </label>
                </div>

                <label className="pe-fbw-check">
                  <input
                    type="checkbox"
                    checked={includeScenario}
                    onChange={(e) => setIncludeScenario(e.target.checked)}
                    disabled={status === 'loading'}
                  />
                  <span>Joindre le scénario actif (lien d’état dans l’URL, sans données personnelles)</span>
                </label>

                <input
                  type="text"
                  className="pe-fbw-hp"
                  tabIndex={-1}
                  autoComplete="off"
                  aria-hidden="true"
                  value={honeypot}
                  onChange={(e) => setHoneypot(e.target.value)}
                />

                {status === 'error' && (
                  <p className="pe-fbw-error" role="alert">
                    Impossible d’enregistrer le retour pour le moment. Réessayez dans un instant.
                  </p>
                )}

                <button
                  type="submit"
                  className="pe-fbw-btn pe-fbw-btn-primary"
                  disabled={!message.trim() || status === 'loading'}
                >
                  {status === 'loading' ? 'Envoi…' : 'Envoyer'}
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </>
  )
}
