"""
main.py
-------
Step 2: FastAPI wrapper around analyzer.py.

Exposes a single primary endpoint:

    GET /graph?path=/absolute/or/relative/path/to/repo

which returns the nodes+edges JSON that the React Flow frontend (Step 3)
will consume directly.

Run locally with:
    pip install fastapi uvicorn
    uvicorn main:app --reload --port 8000

Then visit http://localhost:8000/docs for interactive API docs.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from analyzer import build_repo_graph, RepoGraph
from summarizer import summarize_file, SummarizerError


app = FastAPI(
    title="Repo Structure Analyzer API",
    description="Parses a local repository into a dependency graph (nodes + edges).",
    version="0.1.0",
)

# The React dev server (Vite/CRA) runs on a different port than this API,
# so the browser will block requests without CORS being explicitly opened up.
# Tightened to localhost dev ports only — adjust if you deploy this somewhere.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",   # CRA default
        "http://localhost:5173",   # Vite default
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Response models (these double as auto-generated OpenAPI schema + docs)
# ---------------------------------------------------------------------------

class FileNodeResponse(BaseModel):
    id: str
    path: str
    name: str
    extension: str
    loc: int
    language: str
    parse_error: str | None = None


class DependencyEdgeResponse(BaseModel):
    source: str
    target: str
    import_name: str
    resolved: bool


class RepoGraphResponse(BaseModel):
    root: str
    nodes: list[FileNodeResponse]
    edges: list[DependencyEdgeResponse]
    summary: dict


class SummaryRequest(BaseModel):
    repo_root: str
    file_path: str  # relative path, as returned in a node's "path" field


class SummaryResponse(BaseModel):
    summary: str
    cached: bool


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _graph_to_response(graph: RepoGraph) -> RepoGraphResponse:
    data = graph.to_dict()
    resolved_count = sum(1 for e in data["edges"] if e["resolved"])
    data["summary"] = {
        "file_count": len(data["nodes"]),
        "edge_count": len(data["edges"]),
        "resolved_edge_count": resolved_count,
        "external_edge_count": len(data["edges"]) - resolved_count,
        "total_loc": sum(n["loc"] for n in data["nodes"]),
    }
    return RepoGraphResponse(**data)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", tags=["meta"])
def root() -> dict:
    """Simple health check / landing route."""
    return {
        "service": "repo-structure-analyzer",
        "status": "ok",
        "try": "/graph?path=/absolute/path/to/a/repo",
        "docs": "/docs",
    }


@app.get("/graph", response_model=RepoGraphResponse, tags=["graph"])
def get_graph(
    path: str = Query(
        ...,
        description="Absolute or relative filesystem path to the repository to analyze.",
        examples=["/home/user/projects/my-repo"],
    )
) -> RepoGraphResponse:
    """
    Walks the given local directory, parses dependencies, and returns the
    resulting graph as JSON: { root, nodes, edges, summary }.
    """
    repo_path = Path(path).expanduser()

    if not repo_path.exists():
        raise HTTPException(status_code=404, detail=f"Path does not exist: {repo_path}")
    if not repo_path.is_dir():
        raise HTTPException(status_code=400, detail=f"Path is not a directory: {repo_path}")

    try:
        graph = build_repo_graph(repo_path)
    except Exception as exc:  # noqa: BLE001 - surface any parsing failure as a clean 500 instead of a stack trace
        raise HTTPException(status_code=500, detail=f"Failed to analyze repo: {exc}") from exc

    return _graph_to_response(graph)


@app.post("/summarize", response_model=SummaryResponse, tags=["summarize"])
def summarize(req: SummaryRequest) -> SummaryResponse:
    """
    Returns a 3-sentence, plain-English explanation of the given file's
    purpose. Results are cached on disk by file *content* hash, so this
    endpoint only calls the LLM the first time it sees a given version of
    a file — repeat clicks, or re-opening the same repo later, are free.

    `file_path` should be a path relative to `repo_root`, matching the
    node "path" field returned by GET /graph.
    """
    repo_root = Path(req.repo_root).expanduser()
    absolute_path = (repo_root / req.file_path).resolve()

    # Guard against path traversal: the resolved file must stay inside
    # the repo root the caller claims to be summarizing.
    try:
        absolute_path.relative_to(repo_root.resolve())
    except ValueError:
        raise HTTPException(status_code=400, detail="file_path escapes repo_root")

    if not absolute_path.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {absolute_path}")

    try:
        result = summarize_file(absolute_path)
    except SummarizerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return SummaryResponse(**result)
