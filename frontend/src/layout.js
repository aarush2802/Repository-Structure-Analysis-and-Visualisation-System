import dagre from 'dagre'

const NODE_WIDTH = 200
const NODE_HEIGHT = 56

/**
 * The backend (Step 2) only returns *structure* (which file imports which) —
 * it has no idea where things should sit on screen. Dagre computes a clean
 * hierarchical layout from that structure, which we then hand to React Flow
 * as concrete x/y positions. Users can still drag nodes around afterward;
 * this just gives them a sane starting arrangement instead of a pile at (0,0).
 */
export function layoutGraph(rawNodes, rawEdges, { includeExternal }) {
  const dagreGraph = new dagre.graphlib.Graph()
  dagreGraph.setDefaultEdgeLabel(() => ({}))
  dagreGraph.setGraph({ rankdir: 'LR', nodesep: 40, ranksep: 110 })

  const visibleEdges = includeExternal
    ? rawEdges
    : rawEdges.filter((e) => e.resolved)

  // External targets (e.g. "os", "iostream") aren't in rawNodes at all —
  // they only exist as edge targets. If the user wants to see them, we
  // synthesize lightweight "external" nodes for them on the fly.
  const externalNodeIds = new Set()
  if (includeExternal) {
    for (const edge of visibleEdges) {
      if (!edge.resolved) externalNodeIds.add(edge.target)
    }
  }

  const allNodeIds = new Set([...rawNodes.map((n) => n.id), ...externalNodeIds])
  for (const id of allNodeIds) {
    dagreGraph.setNode(id, { width: NODE_WIDTH, height: NODE_HEIGHT })
  }
  for (const edge of visibleEdges) {
    dagreGraph.setEdge(edge.source, edge.target)
  }

  dagre.layout(dagreGraph)

  const nodeById = Object.fromEntries(rawNodes.map((n) => [n.id, n]))

  const flowNodes = [...allNodeIds].map((id) => {
    const pos = dagreGraph.node(id)
    const fileNode = nodeById[id]

    if (fileNode) {
      return {
        id,
        position: { x: pos.x - NODE_WIDTH / 2, y: pos.y - NODE_HEIGHT / 2 },
        data: { fileNode, isExternal: false },
        type: 'fileNode',
      }
    }

    // Synthetic external dependency node (e.g. "os", "<iostream>")
    return {
      id,
      position: { x: pos.x - NODE_WIDTH / 2, y: pos.y - NODE_HEIGHT / 2 },
      data: { fileNode: { id, name: id, language: 'external' }, isExternal: true },
      type: 'fileNode',
    }
  })

  const flowEdges = visibleEdges.map((edge, i) => ({
    id: `e${i}-${edge.source}-${edge.target}`,
    source: edge.source,
    target: edge.target,
    animated: false,
    style: edge.resolved
      ? { stroke: 'var(--edge-internal)', strokeWidth: 1.5 }
      : { stroke: 'var(--edge-external)', strokeWidth: 1, strokeDasharray: '4 3' },
  }))

  return { flowNodes, flowEdges }
}
