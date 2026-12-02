import ShareMenu from './ShareMenu.jsx'

export default function ShareBar({
  year,
  onYearChange,
  periodMode,
  onPeriodModeChange,
  getShareUrl,
  onExportCsv,
  onResetAll,
  canExport = true,
  isSimulating,
}) {
  return (
    <div className="pe-command-bar" role="region" aria-label="Réglages globaux d’affichage et partage">
      <div className="pe-command-group">
        <span className="pe-command-label">Législation</span>
        <div className="pe-segmented" role="group" aria-label="Année de législation">
          {['2024', '2025'].map((y) => (
            <button
              key={y}
              type="button"
              className={`pe-seg-btn${year === y ? ' active' : ''}`}
              aria-pressed={year === y}
              onClick={() => onYearChange(y)}
            >
              {y}
            </button>
          ))}
        </div>

        <span className="pe-command-divider" aria-hidden="true" />

        <span className="pe-command-label">Affichage</span>
        <div className="pe-segmented" role="group" aria-label="Fréquence des montants">
          <button
            type="button"
            className={`pe-seg-btn${periodMode === 'month' ? ' active' : ''}`}
            aria-pressed={periodMode === 'month'}
            onClick={() => onPeriodModeChange('month')}
          >
            € / mois
          </button>
          <button
            type="button"
            className={`pe-seg-btn${periodMode === 'year' ? ' active' : ''}`}
            aria-pressed={periodMode === 'year'}
            onClick={() => onPeriodModeChange('year')}
          >
            € / an
          </button>
        </div>

        {isSimulating && (
          <span className="pe-live-pill" role="status" aria-live="polite">
            Calcul…
          </span>
        )}
      </div>

      <div className="pe-command-actions">
        <button type="button" className="pe-btn pe-btn-ghost" onClick={onResetAll}>
          Réinitialiser
        </button>
        <button
          type="button"
          className="pe-btn pe-btn-secondary"
          onClick={onExportCsv}
          disabled={!canExport}
        >
          Exporter CSV
        </button>
        <ShareMenu
          getShareUrl={getShareUrl}
          title="PolicyEngine France — Studio socio-fiscal"
          text="Simulation socio-fiscale et patrimoniale (PolicyEngine France)"
          label="Partager le scénario"
        />
      </div>
    </div>
  )
}
