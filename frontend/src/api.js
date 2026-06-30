const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

/**
 * Fetches the dependency graph for a given local repo path from the
 * FastAPI backend built in Step 2.
 *
 * Throws an Error with a readable message on any failure, so callers
 * can show it directly in the UI without extra parsing.
 */
export async function fetchGraph(repoPath) {
  const url = `${API_BASE}/graph?path=${encodeURIComponent(repoPath)}`
  const response = await fetch(url)

  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      detail = body.detail || detail
    } catch {
      // response wasn't JSON; fall back to statusText
    }
    throw new Error(`Failed to load repo (${response.status}): ${detail}`)
  }

  return response.json()
}

/**
 * Requests a plain-English AI summary for a single file (Step 4).
 * `filePath` must be relative to `repoRoot`, matching the node "path"
 * field returned by fetchGraph().
 */
export async function fetchSummary(repoRoot, filePath) {
  const response = await fetch(`${API_BASE}/summarize`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ repo_root: repoRoot, file_path: filePath }),
  })

  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      detail = body.detail || detail
    } catch {
      // response wasn't JSON; fall back to statusText
    }
    throw new Error(detail)
  }

  return response.json() // { summary, cached }
}
