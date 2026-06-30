import React, { useEffect, useState } from 'react'
import { fetchSummary } from './api.js'

export default function SidePanel({ node, repoRoot, onClose }) {
  const [summaryState, setSummaryState] = useState({
    status: 'idle', // idle | loading | ready | error
    summary: '',
    cached: false,
    error: '',
  })

  // Re-fetch whenever the selected node changes. Keying the effect on the
  // node id (not the whole object) avoids redundant calls on re-renders
  // that don't actually change which file is selected.
  useEffect(() => {
    if (!node || node.data.isExternal) {
      setSummaryState({ status: 'idle', summary: '', cached: false, error: '' })
      return
    }

    let cancelled = false
    setSummaryState({ status: 'loading', summary: '', cached: false, error: '' })

    fetchSummary(repoRoot, node.data.fileNode.path)
      .then(({ summary, cached }) => {
        if (!cancelled) setSummaryState({ status: 'ready', summary, cached, error: '' })
      })
      .catch((err) => {
        if (!cancelled) setSummaryState({ status: 'error', summary: '', cached: false, error: err.message })
      })

    return () => {
      cancelled = true
    }
  }, [node?.id, repoRoot]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!node) return null
  const { fileNode, isExternal } = node.data

  return (
    <aside className="side-panel">
      <div className="side-panel__header">
        <h2>{fileNode.name}</h2>
        <button className="side-panel__close" onClick={onClose} aria-label="Close panel">
          ✕
        </button>
      </div>

      {isExternal ? (
        <p className="side-panel__note">
          External dependency — not part of this repo, so no metrics or summary apply.
        </p>
      ) : (
        <>
          <dl className="side-panel__stats">
            <div>
              <dt>Path</dt>
              <dd>{fileNode.path}</dd>
            </div>
            <div>
              <dt>Language</dt>
              <dd>{fileNode.language}</dd>
            </div>
            <div>
              <dt>Lines of code</dt>
              <dd>{fileNode.loc}</dd>
            </div>
          </dl>

          {fileNode.parse_error && (
            <p className="side-panel__error">Parse error: {fileNode.parse_error}</p>
          )}

          <div className="side-panel__summary">
            <h3>
              AI Summary
              {summaryState.status === 'ready' && summaryState.cached && (
                <span className="side-panel__cache-badge" title="Served from local cache, no API call made">
                  cached
                </span>
              )}
            </h3>

            {summaryState.status === 'loading' && (
              <p className="side-panel__placeholder">Generating summary…</p>
            )}
            {summaryState.status === 'error' && (
              <p className="side-panel__error">{summaryState.error}</p>
            )}
            {summaryState.status === 'ready' && (
              <p className="side-panel__summary-text">{summaryState.summary}</p>
            )}
          </div>
        </>
      )}
    </aside>
  )
}
