# Repo Structure Analysis & Visualization System

Parses a local Git repository, maps its file dependency structure, and
renders it as an interactive, draggable graph in the browser — with
AI-generated, plain-English summaries available on click.

```
┌──────────────┐     GET /graph      ┌──────────────────┐
│   Backend    │ ──────────────────► │     Frontend      │
│  (FastAPI)   │                     │ (React+ReactFlow) │
│              │ ◄────────────────── │                    │
│  analyzer.py │   POST /summarize   │  draggable canvas  │
│  summarizer  │                     │  + AI side panel   │
└──────┬───────┘                     └──────────────────┘
       │
       ▼
  Anthropic API
  (claude-sonnet-4-6)
```

## What it does

- **Backend** walks a local directory, parses Python (`import`) and
  C/C++ (`#include`) dependencies without executing any code, computes
  lines-of-code per file, and serves the result as a graph (nodes + edges)
  over a REST API.
- **Frontend** fetches that graph and renders it on an infinite,
  draggable, zoomable canvas (React Flow), auto-laid-out with Dagre.
  External dependencies (stdlib, third-party) can be toggled on/off.
- **AI summaries**: clicking a file node sends its contents to Claude
  with a "explain in 3 simple sentences" prompt. Results are cached on
  disk by content hash, so a file is only ever re-summarized if its
  contents actually change.

## Project structure

```
repo_visualizer/
├── backend/
│   ├── analyzer.py        # directory traversal + dependency parsing engine
│   ├── main.py             # FastAPI app: GET /graph, POST /summarize
│   ├── summarizer.py        # Claude API call + prompt
│   ├── cache.py             # content-hash based summary cache
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── App.jsx           # main app shell, repo input, canvas
    │   ├── FileNode.jsx      # custom React Flow node
    │   ├── SidePanel.jsx     # file details + AI summary panel
    │   ├── layout.js          # Dagre auto-layout
    │   ├── api.js              # backend API client
    │   └── styles.css
    ├── package.json
    └── vite.config.js
```

## Setup

### Backend

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env        # then fill in your ANTHROPIC_API_KEY
export $(cat .env | xargs)  # or use a tool like python-dotenv / direnv
uvicorn main:app --reload --port 8000
```

API docs available at `http://localhost:8000/docs` once running.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, enter an absolute path to any local repo
(e.g. `/home/you/projects/some-repo`), and click **Analyze**.

## Notes / current scope

- Dependency parsing supports **Python** (via `ast`, handles absolute and
  relative imports) and **C/C++** (via `#include` parsing, both quoted
  and angle-bracket forms — angle-bracket system headers will correctly
  show as unresolved/external).
- The AI summarizer defaults to Anthropic's API. To switch providers,
  only `backend/summarizer.py`'s `_call_llm()` function needs to change —
  the rest of the app (caching, endpoint, frontend) is provider-agnostic.
- The on-disk summary cache (`backend/.summary_cache.json`) is
  gitignored; delete it any time to force fresh summaries.
- No database is used — this is intentionally scoped as a single-user,
  local-analysis tool, not a hosted multi-tenant service.

## Possible next steps

- Multi-language support beyond Python/C++ (e.g. JS/TS `import`)
- Complexity metrics beyond raw LoC (cyclomatic complexity, etc.)
- Persisting/sharing a generated graph (e.g. export to JSON/PNG)
