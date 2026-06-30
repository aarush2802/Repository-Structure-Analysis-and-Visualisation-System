import React, { memo } from 'react'
import { Handle, Position } from 'reactflow'

const LANGUAGE_META = {
  python: { label: 'PY', color: 'var(--lang-python)' },
  c_cpp: { label: 'C++', color: 'var(--lang-cpp)' },
  external: { label: 'EXT', color: 'var(--lang-external)' },
  unknown: { label: '?', color: 'var(--lang-unknown)' },
}

function FileNode({ data, selected }) {
  const { fileNode, isExternal } = data
  const meta = LANGUAGE_META[fileNode.language] || LANGUAGE_META.unknown

  return (
    <div
      className={`file-node ${isExternal ? 'file-node--external' : ''} ${
        selected ? 'file-node--selected' : ''
      }`}
      style={{ '--lang-color': meta.color }}
    >
      <Handle type="target" position={Position.Left} />
      <div className="file-node__badge">{meta.label}</div>
      <div className="file-node__body">
        <div className="file-node__name" title={fileNode.path || fileNode.name}>
          {fileNode.name}
        </div>
        {!isExternal && (
          <div className="file-node__meta">
            {fileNode.loc} loc
            {fileNode.parse_error && (
              <span className="file-node__error" title={fileNode.parse_error}>
                ⚠ parse error
              </span>
            )}
          </div>
        )}
      </div>
      <Handle type="source" position={Position.Right} />
    </div>
  )
}

export default memo(FileNode)
