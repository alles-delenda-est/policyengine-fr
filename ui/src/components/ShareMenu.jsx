import { useCallback, useEffect, useRef, useState } from 'react'
import { buildShareLinks } from '../lib/shareLinks.js'

export default function ShareMenu({
  getShareUrl,
  title = 'PolicyEngine France — Studio socio-fiscal',
  text = 'Simulation socio-fiscale et patrimoniale (PolicyEngine France)',
  variant = 'primary',
  label = 'Partager le scénario',
}) {
  const [open, setOpen] = useState(false)
  const [copyState, setCopyState] = useState('idle') // idle | copied | manual
  const [shareUrl, setShareUrl] = useState('')
  const wrapRef = useRef(null)
  const triggerRef = useRef(null)
  const manualInputRef = useRef(null)

  const closeMenu = useCallback(() => setOpen(false), [])

  useEffect(() => {
    if (!open) return undefined
    const onPointerDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) closeMenu()
    }
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        closeMenu()
        triggerRef.current?.focus()
      }
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open, closeMenu])

  const handleTriggerClick = async () => {
    const nextUrl = getShareUrl()
    setShareUrl(nextUrl)

    if (!open && typeof navigator !== 'undefined' && typeof navigator.share === 'function') {
      try {
        await navigator.share({ title, text, url: nextUrl })
        return
      } catch (err) {
        if (err?.name === 'AbortError') return
      }
    }
    setOpen((prev) => !prev)
  }

  const handleCopy = async () => {
    const nextUrl = getShareUrl()
    setShareUrl(nextUrl)
    try {
      if (!navigator.clipboard?.writeText) throw new Error('no-clipboard')
      await navigator.clipboard.writeText(nextUrl)
      setCopyState('copied')
      setTimeout(() => setCopyState('idle'), 2400)
    } catch {
      setCopyState('manual')
      setTimeout(() => manualInputRef.current?.select(), 0)
    }
  }

  const activeUrl = shareUrl || (open ? getShareUrl() : '')
  const links = buildShareLinks({ url: activeUrl, title, text })
  const btnClass =
    variant === 'hero'
      ? 'pe-btn pe-btn-hero'
      : 'pe-btn pe-btn-primary'

  return (
    <div ref={wrapRef} className="pe-share-wrap">
      <button
        ref={triggerRef}
        type="button"
        className={btnClass}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={handleTriggerClick}
      >
        <span aria-hidden="true">↗</span>{' '}
        {copyState === 'copied' ? '✓ Lien copié' : label}
      </button>

      {open && (
        <div className="pe-share-popover" role="menu" aria-label="Options de partage">
          <button
            type="button"
            role="menuitem"
            className="pe-share-item"
            onClick={handleCopy}
          >
            {copyState === 'copied' ? '✓ Lien copié dans le presse-papiers' : 'Copier le lien du scénario'}
          </button>

          {links.mailtoUrl && (
            <a role="menuitem" className="pe-share-item" href={links.mailtoUrl} onClick={closeMenu}>
              Partager par e-mail
            </a>
          )}
          {links.linkedinUrl && (
            <a
              role="menuitem"
              className="pe-share-item"
              href={links.linkedinUrl}
              target="_blank"
              rel="noopener noreferrer"
              onClick={closeMenu}
            >
              Partager sur LinkedIn
            </a>
          )}
          {links.xUrl && (
            <a
              role="menuitem"
              className="pe-share-item"
              href={links.xUrl}
              target="_blank"
              rel="noopener noreferrer"
              onClick={closeMenu}
            >
              Partager sur X
            </a>
          )}

          {copyState === 'manual' && (
            <input
              ref={manualInputRef}
              className="pe-manual-url"
              readOnly
              value={activeUrl}
              aria-label="Lien du scénario à copier"
              onFocus={(e) => e.target.select()}
            />
          )}
        </div>
      )}
    </div>
  )
}
