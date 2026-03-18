"""
FigmaForge - FastAPI Backend
Production-ready Figma to code converter
"""

import os
import uuid
import shutil
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from figma_client import FigmaClient
from parser import DesignParser
from version_manager import VersionCompatibilityEngine
from project_builder import ProjectBuilder
from generators.react_generator import ReactGenerator
from generators.nextjs_generator import NextjsGenerator
from generators.vue_generator import VueGenerator
from generators.flutter_generator import FlutterGenerator
from generators.swiftui_generator import SwiftUIGenerator

app = FastAPI(
    title="FigmaForge API",
    description="Convert Figma designs into production-ready code for multiple frameworks",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECTS_DIR = Path("projects")
PROJECTS_DIR.mkdir(exist_ok=True)

GENERATORS = {
    "react": ReactGenerator,
    "nextjs": NextjsGenerator,
    "vue": VueGenerator,
    "flutter": FlutterGenerator,
    "swiftui": SwiftUIGenerator,
}


# ─── Request / Response Models ────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    figma_url: str
    framework: str  # react | nextjs | vue | flutter | swiftui
    version: str
    styling: Optional[str] = "tailwind"
    tailwind_version: Optional[str] = "3"
    package_manager: Optional[str] = "npm"
    figma_token: Optional[str] = None  # override env var
    ai_optimize: Optional[bool] = False

class ParseFigmaRequest(BaseModel):
    figma_url: str
    figma_token: Optional[str] = None

class GenerateResponse(BaseModel):
    status: str
    project_id: str
    download_url: str
    warnings: list[str] = []
    framework_info: dict = {}


# ─── Helpers ──────────────────────────────────────────────────────────────────

def extract_file_key(figma_url: str) -> str:
    """Extract Figma file key from URL or return as-is if already a key."""
    import re
    patterns = [
        r"figma\.com/file/([a-zA-Z0-9]+)",
        r"figma\.com/design/([a-zA-Z0-9]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, figma_url)
        if match:
            return match.group(1)
    # Assume it's already a file key
    return figma_url


def cleanup_project(project_path: Path):
    """Remove project folder after download (called in background)."""
    import time
    time.sleep(300)  # Keep for 5 minutes
    if project_path.exists():
        shutil.rmtree(project_path, ignore_errors=True)


# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {
        "name": "FigmaForge API",
        "version": "1.0.0",
        "docs": "/docs",
        "supported_frameworks": list(GENERATORS.keys()),
    }


@app.post("/parse-figma")
def parse_figma(req: ParseFigmaRequest):
    """Parse a Figma file and return the normalized component tree."""
    token = req.figma_token or os.getenv("FIGMA_TOKEN")
    if not token:
        raise HTTPException(status_code=400, detail="FIGMA_TOKEN is required")

    file_key = extract_file_key(req.figma_url)
    client = FigmaClient(token)

    raw = client.get_file(file_key)
    parser = DesignParser()
    tree = parser.parse(raw)

    return {"status": "success", "file_key": file_key, "component_tree": tree}


@app.post("/generate", response_model=GenerateResponse)
def generate(req: GenerateRequest, background_tasks: BackgroundTasks):
    """Generate a full project from a Figma URL."""
    # Validate framework
    if req.framework not in GENERATORS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported framework '{req.framework}'. Choose from: {list(GENERATORS.keys())}",
        )

    # Token
    token = req.figma_token or os.getenv("FIGMA_TOKEN")
    if not token:
        raise HTTPException(status_code=400, detail="FIGMA_TOKEN is required")

    # Version compatibility check
    vc_engine = VersionCompatibilityEngine()
    compat = vc_engine.check(
        framework=req.framework,
        version=req.version,
        styling=req.styling,
        tailwind_version=req.tailwind_version,
    )

    # Fetch and parse Figma design
    file_key = extract_file_key(req.figma_url)
    client = FigmaClient(token)
    raw = client.get_file(file_key)
    parser = DesignParser()
    tree = parser.parse(raw)

    # Generate code
    GeneratorClass = GENERATORS[req.framework]
    generator = GeneratorClass(
        version=req.version,
        styling=req.styling,
        tailwind_version=req.tailwind_version,
    )
    components = generator.generate(tree)

    # Build project
    project_id = str(uuid.uuid4())[:8]
    project_path = PROJECTS_DIR / project_id
    builder = ProjectBuilder(
        framework=req.framework,
        version=req.version,
        styling=req.styling,
        tailwind_version=req.tailwind_version,
        package_manager=req.package_manager,
    )
    builder.build(project_path, components, tree)

    # Zip it
    zip_path = PROJECTS_DIR / f"{project_id}.zip"
    shutil.make_archive(str(PROJECTS_DIR / project_id), "zip", str(project_path))

    # Schedule cleanup
    background_tasks.add_task(cleanup_project, project_path)

    return GenerateResponse(
        status="success",
        project_id=project_id,
        download_url=f"/download/{project_id}",
        warnings=compat.get("warnings", []),
        framework_info=compat.get("resolved", {}),
    )


@app.get("/download/{project_id}")
def download(project_id: str):
    """Download a generated project zip."""
    zip_path = PROJECTS_DIR / f"{project_id}.zip"
    if not zip_path.exists():
        raise HTTPException(status_code=404, detail="Project not found or expired")
    return FileResponse(
        path=str(zip_path),
        media_type="application/zip",
        filename=f"figmaforge-{project_id}.zip",
    )


@app.get("/compatibility")
def compatibility(
    framework: str,
    version: str,
    styling: Optional[str] = "tailwind",
    tailwind_version: Optional[str] = "3",
):
    """Check version compatibility for a given configuration."""
    engine = VersionCompatibilityEngine()
    result = engine.check(framework, version, styling, tailwind_version)
    return result


@app.get("/versions/{framework}")
def framework_versions(framework: str):
    """Return supported versions for a framework."""
    engine = VersionCompatibilityEngine()
    return engine.supported_versions(framework)
