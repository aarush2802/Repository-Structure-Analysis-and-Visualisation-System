import React, { useCallback, useMemo, useState } from 'react'
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  useEdgesState,
  useNodesState,
} from 'reactflow'
import 'reactflow/dist/style.css'

import { fetchGraph } from './api.js'
import { layoutGraph } from './layout.js'
import FileNode from './FileNode.jsx'
import SidePanel from './SidePanel.jsx'

const nodeTypes = { fileNode: FileNode }

export default function App() {
  const [repoPath, setRepoPath] = useState('')
  const [rawGraph, setRawGraph] = useState(null)
  const [includeExternal, setIncludeExternal] = useState(false)
  const [selectedNode, setSelectedNode] = useState(null)
  const [status, setStatus] = useState('idle') // idle | loading | error | ready
  const [errorMessage, setErrorMessage] = useState('')

  const [nodes, setNodes, onNodesChange] = useNodesState([])
  const [edges, setEdges, onEdgesChange] = useEdgesState([])

  const applyLayout = useCallback((graph, externalFlag) => {
    const { flowNodes, flowEdges } = layoutGraph(graph.nodes, graph.edges, {
      includeExternal: externalFlag,
    })
    setNodes(flowNodes)
    setEdges(flowEdges)
  }, [setNodes, setEdges])

  const handleAnalyze = useCallback(
    async (e) => {
      e.preventDefault()
      if (!repoPath.trim()) return

      setStatus('loading')
      setErrorMessage('')
      setSelectedNode(null)

      try {
        const graph = await fetchGraph(repoPath.trim())
        setRawGraph(graph)
        applyLayout(graph, includeExternal)
        setStatus('ready')
      } catch (err) {
        setStatus('error')
        setErrorMessage(err.message)
      }
    },
    [repoPath, includeExternal, applyLayout]
  )

  const handleToggleExternal = useCallback(
    (e) => {
      const checked = e.target.checked
      setIncludeExternal(checked)
      if (rawGraph) applyLayout(rawGraph, checked)
    },
    [rawGraph, applyLayout]
  )

  const handleNodeClick = useCallback((_, node) => {
    setSelectedNode(node)
  }, [])

  const summary = rawGraph?.summary

  const placeholderMessage = useMemo(() => {
    if (status === 'idle') return 'Enter a local repo path above and click Analyze to begin.'
    if (status === 'loading') return 'Scanning repository…'
    if (status === 'error') return null
    return null
  }, [status])

  return (
    <div className="app">
      <header className="app__header">
        <h1>Repo Structure Visualizer</h1>
        <form className="app__form" onSubmit={handleAnalyze}>
          <input
            type="text"
            placeholder="/absolute/path/to/repo"
            value={repoPath}
            onChange={(e) => setRepoPath(e.target.value)}
            spellCheck={false}
          />
          <button type="submit" disabled={status === 'loading'}>
            {status === 'loading' ? 'Analyzing…' : 'Analyze'}
          </button>
          <label className="app__toggle">
            <input
              type="checkbox"
              checked={includeExternal}
              onChange={handleToggleExternal}
            />
            Show external deps
          </label>
        </form>

        {summary && (
          <div className="app__summary">
            <span>{summary.file_count} files</span>
            <span>{summary.edge_count} edges</span>
            <span>{summary.resolved_edge_count} internal</span>
            <span>{summary.total_loc} total loc</span>
          </div>
        )}
      </header>

      <main className="app__canvas">
        {status === 'error' && (
          <div className="app__banner app__banner--error">{errorMessage}</div>
        )}

        {placeholderMessage ? (
          <div className="app__placeholder">{placeholderMessage}</div>
        ) : (
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onNodeClick={handleNodeClick}
            nodeTypes={nodeTypes}
            fitView
            minZoom={0.1}
          >
            <Background gap={20} size={1} color="var(--canvas-grid)" />
            <Controls />
            <MiniMap
              nodeColor={(n) => (n.data.isExternal ? '#555' : '#7aa2f7')}
              maskColor="rgba(13,17,23,0.7)"
            />
          </ReactFlow>
        )}
      </main>

      <SidePanel node={selectedNode} repoRoot={rawGraph?.root} onClose={() => setSelectedNode(null)} />
    </div>
  )
}
