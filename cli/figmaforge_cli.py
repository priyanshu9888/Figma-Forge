#!/usr/bin/env python3
"""
FigmaForge CLI
==============

Usage:
    figmaforge generate --figma <url> --framework nextjs --version 14 --tailwind 3 --pm pnpm
    figmaforge parse --figma <url>
    figmaforge versions --framework nextjs
    figmaforge check --framework nextjs --version 14 --tailwind 3
"""

import os
import sys
import json
import shutil
import zipfile
import tempfile
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.syntax import Syntax
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import print as rprint

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from figma_client import FigmaClient, FigmaAPIError
from parser import DesignParser
from version_manager import VersionCompatibilityEngine
from project_builder import ProjectBuilder
from generators.react_generator import ReactGenerator
from generators.nextjs_generator import NextjsGenerator
from generators.vue_generator import VueGenerator
from generators.flutter_generator import FlutterGenerator
from generators.swiftui_generator import SwiftUIGenerator

app = typer.Typer(
    name="figmaforge",
    help="🎨 FigmaForge — Convert Figma designs into production-ready code",
    add_completion=True,
)
console = Console()

GENERATORS = {
    "react": ReactGenerator,
    "nextjs": NextjsGenerator,
    "vue": VueGenerator,
    "flutter": FlutterGenerator,
    "swiftui": SwiftUIGenerator,
}

SUPPORTED_FRAMEWORKS = list(GENERATORS.keys())


def _banner():
    console.print(
        Panel.fit(
            "[bold cyan]🎨 FigmaForge[/bold cyan]  [dim]v1.0.0[/dim]\n"
            "[dim]Figma → Production-ready code[/dim]",
            border_style="cyan",
        )
    )


def _get_token(token: Optional[str]) -> str:
    t = token or os.getenv("FIGMA_TOKEN")
    if not t:
        console.print("[red]✗[/red] FIGMA_TOKEN is required.\n"
                      "  Set it via: [cyan]export FIGMA_TOKEN=your_token[/cyan]\n"
                      "  Or pass:    [cyan]--token your_token[/cyan]")
        raise typer.Exit(code=1)
    return t


def _extract_file_key(figma_url: str) -> str:
    import re
    for pattern in [r"figma\.com/file/([a-zA-Z0-9]+)", r"figma\.com/design/([a-zA-Z0-9]+)"]:
        m = re.search(pattern, figma_url)
        if m:
            return m.group(1)
    return figma_url


# ─── Commands ─────────────────────────────────────────────────────────────────

@app.command()
def generate(
    figma: str = typer.Option(..., "--figma", "-f", help="Figma file URL or file key"),
    framework: str = typer.Option(..., "--framework", "-fw",
                                  help=f"Target framework: {', '.join(SUPPORTED_FRAMEWORKS)}"),
    version: str = typer.Option(..., "--version", "-v", help="Framework version (e.g. 14, 18, 3)"),
    styling: str = typer.Option("tailwind", "--styling", "-s", help="Styling system: tailwind | css-modules | none"),
    tailwind: str = typer.Option("3", "--tailwind", "-tw", help="Tailwind CSS version (2, 3, 4)"),
    package_manager: str = typer.Option("npm", "--pm", help="Package manager: npm | yarn | pnpm | bun"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output directory (default: ./figmaforge-output)"),
    token: Optional[str] = typer.Option(None, "--token", "-t", help="Figma personal access token"),
    zip: bool = typer.Option(False, "--zip", "-z", help="Zip the output folder"),
    ai: bool = typer.Option(False, "--ai", help="Enable AI code optimization (requires OPENAI_API_KEY)"),
):
    """
    Generate production-ready code from a Figma design.

    \b
    Examples:
      figmaforge generate --figma https://figma.com/file/abc123 --framework nextjs --version 14 --tailwind 3 --pm pnpm
      figmaforge generate --figma abc123 --framework react --version 18 --pm yarn --zip
      figmaforge generate --figma abc123 --framework flutter --version 3
    """
    _banner()

    # Validate framework
    if framework not in GENERATORS:
        console.print(f"[red]✗ Unknown framework:[/red] [bold]{framework}[/bold]")
        console.print(f"  Supported: {', '.join(SUPPORTED_FRAMEWORKS)}")
        raise typer.Exit(code=1)

    figma_token = _get_token(token)
    file_key = _extract_file_key(figma)
    output_dir = Path(output) if output else Path.cwd() / "figmaforge-output"

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:

        # Step 1: Fetch from Figma
        task = progress.add_task("Fetching design from Figma API...", total=None)
        try:
            client = FigmaClient(figma_token)
            raw = client.get_file(file_key)
        except FigmaAPIError as e:
            progress.stop()
            console.print(f"[red]✗ Figma API error:[/red] {e}")
            raise typer.Exit(code=1)
        progress.update(task, description="[green]✓[/green] Figma design fetched")

        # Step 2: Parse design
        progress.update(task, description="Parsing design tree...")
        parser = DesignParser()
        tree = parser.parse(raw)
        progress.update(task, description=f"[green]✓[/green] Parsed {len(tree.pages)} page(s)")

        # Step 3: Version compatibility check
        progress.update(task, description="Checking version compatibility...")
        vc = VersionCompatibilityEngine()
        compat = vc.check(framework=framework, version=version, styling=styling, tailwind_version=tailwind)

        if compat["errors"]:
            progress.stop()
            for err in compat["errors"]:
                console.print(f"[red]✗ Compatibility error:[/red] {err}")
            raise typer.Exit(code=1)

        resolved_tailwind = compat.get("resolved_tailwind_version", tailwind)

        # Step 4: Generate code
        progress.update(task, description=f"Generating {framework} code...")
        GeneratorClass = GENERATORS[framework]
        generator = GeneratorClass(version=version, styling=styling, tailwind_version=resolved_tailwind)
        files = generator.generate(tree)
        progress.update(task, description=f"[green]✓[/green] Generated {len(files)} file(s)")

        # Step 5: AI optimization (optional)
        if ai:
            progress.update(task, description="Running AI code optimizer...")
            files = _ai_optimize(files)
            progress.update(task, description="[green]✓[/green] AI optimization complete")

        # Step 6: Build project
        progress.update(task, description="Assembling project files...")
        builder = ProjectBuilder(
            framework=framework,
            version=version,
            styling=styling,
            tailwind_version=resolved_tailwind,
            package_manager=package_manager,
        )
        builder.build(output_dir, files, tree)
        progress.update(task, description="[green]✓[/green] Project assembled")

        # Step 7: Zip (optional)
        zip_path = None
        if zip:
            progress.update(task, description="Zipping project...")
            zip_path = Path(str(output_dir) + ".zip")
            shutil.make_archive(str(output_dir), "zip", str(output_dir))
            progress.update(task, description=f"[green]✓[/green] Zipped to {zip_path.name}")

    # ─── Summary ──────────────────────────────────────────────────────────────
    console.print()
    console.print(Panel.fit(
        f"[bold green]✓ Project generated successfully![/bold green]\n\n"
        f"[dim]Framework:[/dim]  [bold]{framework} {version}[/bold]\n"
        f"[dim]Styling:[/dim]    [bold]{styling}{f' v{resolved_tailwind}' if styling == 'tailwind' else ''}[/bold]\n"
        f"[dim]Files:[/dim]      [bold]{len(files)}[/bold]\n"
        f"[dim]Output:[/dim]     [cyan]{output_dir}[/cyan]"
        + (f"\n[dim]Zip:[/dim]        [cyan]{zip_path}[/cyan]" if zip_path else ""),
        border_style="green",
        title="FigmaForge",
    ))

    # Warnings
    if compat["warnings"]:
        console.print()
        for w in compat["warnings"]:
            console.print(f"[yellow]⚠[/yellow]  {w}")

    # Run instructions
    console.print()
    console.print("[bold]Next steps:[/bold]")
    if framework in ("react", "nextjs", "vue"):
        install_cmd = {"npm": "npm install", "yarn": "yarn", "pnpm": "pnpm install", "bun": "bun install"}.get(package_manager, "npm install")
        dev_cmd = {"npm": "npm run dev", "yarn": "yarn dev", "pnpm": "pnpm dev", "bun": "bun dev"}.get(package_manager, "npm run dev")
        console.print(f"  [cyan]cd {output_dir}[/cyan]")
        console.print(f"  [cyan]{install_cmd}[/cyan]")
        console.print(f"  [cyan]{dev_cmd}[/cyan]")
    elif framework == "flutter":
        console.print(f"  [cyan]cd {output_dir}[/cyan]")
        console.print("  [cyan]flutter pub get[/cyan]")
        console.print("  [cyan]flutter run[/cyan]")
    elif framework == "swiftui":
        console.print(f"  [cyan]cd {output_dir}[/cyan]")
        console.print("  [cyan]swift run[/cyan]")


@app.command()
def parse(
    figma: str = typer.Argument(..., help="Figma file URL or file key"),
    token: Optional[str] = typer.Option(None, "--token", "-t"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Save tree to JSON file"),
):
    """Parse a Figma file and display the component tree."""
    _banner()
    figma_token = _get_token(token)
    file_key = _extract_file_key(figma)

    with console.status("Fetching and parsing Figma design..."):
        try:
            client = FigmaClient(figma_token)
            raw = client.get_file(file_key)
            parser = DesignParser()
            tree = parser.parse(raw)
        except FigmaAPIError as e:
            console.print(f"[red]✗ {e}[/red]")
            raise typer.Exit(code=1)

    console.print(f"\n[bold]File:[/bold] {tree.file_name}")
    console.print(f"[bold]Pages:[/bold] {len(tree.pages)}")

    for page in tree.pages:
        console.print(f"\n[cyan]📄 {page.name}[/cyan]")
        _print_tree(page, indent=2)

    if output:
        Path(output).write_text(json.dumps(tree.to_dict(), indent=2))
        console.print(f"\n[green]✓[/green] Tree saved to [cyan]{output}[/cyan]")


@app.command()
def versions(
    framework: str = typer.Argument(..., help="Framework name"),
):
    """Show supported versions and pinned dependencies for a framework."""
    _banner()
    engine = VersionCompatibilityEngine()
    info = engine.supported_versions(framework)

    if "error" in info:
        console.print(f"[red]✗[/red] {info['error']}")
        raise typer.Exit(code=1)

    table = Table(title=f"{framework.capitalize()} Supported Versions", border_style="cyan")
    table.add_column("Version", style="bold cyan")
    table.add_column("Key Dependencies")

    for v in info.get("versions", []):
        deps = info.get("pinned_deps", {}).get(v, {})
        dep_str = "  ".join(f"{k}: {val}" for k, val in deps.items())
        table.add_row(v, dep_str or "—")

    console.print(table)
    console.print(f"\n[dim]Styling options: {', '.join(info.get('styling_options', []))}[/dim]")


@app.command()
def check(
    framework: str = typer.Option(..., "--framework", "-fw"),
    version: str = typer.Option(..., "--version", "-v"),
    styling: str = typer.Option("tailwind", "--styling"),
    tailwind_version: str = typer.Option("3", "--tailwind"),
):
    """Check version compatibility for a framework configuration."""
    _banner()
    engine = VersionCompatibilityEngine()
    result = engine.check(framework, version, styling, tailwind_version)

    status = "[green]✓ Compatible[/green]" if result["compatible"] else "[red]✗ Incompatible[/red]"
    console.print(f"\n{status}: {framework} {version} + {styling} v{tailwind_version}\n")

    if result["warnings"]:
        console.print("[yellow]Warnings:[/yellow]")
        for w in result["warnings"]:
            console.print(f"  ⚠ {w}")

    if result["errors"]:
        console.print("[red]Errors:[/red]")
        for e in result["errors"]:
            console.print(f"  ✗ {e}")

    if result["resolved"]:
        console.print("\n[bold]Resolved dependencies:[/bold]")
        for k, v in result["resolved"].items():
            console.print(f"  {k}: [cyan]{v}[/cyan]")

    if result["auto_corrected"]:
        console.print(f"\n[yellow]⚠ Auto-corrected Tailwind version: {result.get('resolved_tailwind_version')}[/yellow]")


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _print_tree(node, indent: int = 0):
    """Print a component tree node with indentation."""
    icon_map = {
        "page": "📄", "container": "📦", "button": "🔘", "label": "🔤",
        "image": "🖼️", "input": "📝", "navbar": "🧭", "footer": "📌",
        "card": "🃏", "icon": "✦", "divider": "—", "component": "🧩",
    }
    icon = icon_map.get(node.node_type, "◆")
    pad = " " * indent
    size = f"[dim]{node.width:.0f}×{node.height:.0f}[/dim]" if node.width or node.height else ""
    text = f'[dim]"{node.text[:20]}"[/dim]' if node.text else ""
    console.print(f"{pad}{icon} [bold]{node.name}[/bold] [dim]({node.node_type})[/dim] {size} {text}")
    for child in node.children[:10]:  # Limit deep trees in CLI output
        _print_tree(child, indent + 2)
    if len(node.children) > 10:
        console.print(f"{pad}  [dim]... and {len(node.children) - 10} more[/dim]")


def _ai_optimize(files: dict) -> dict:
    """Optional AI-powered code optimization using OpenAI."""
    try:
        import openai
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            console.print("[yellow]⚠ OPENAI_API_KEY not set, skipping AI optimization[/yellow]")
            return files

        client = openai.OpenAI(api_key=api_key)
        optimized = {}
        for path, code in files.items():
            if not path.endswith((".jsx", ".tsx", ".vue", ".dart", ".swift")):
                optimized[path] = code
                continue
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content":
                        "You are an expert frontend developer. Improve the following auto-generated "
                        "component code: make it more semantic, accessible, add proper ARIA attributes, "
                        "improve Tailwind classes for responsiveness. Return only the improved code, "
                        "no explanation."},
                    {"role": "user", "content": code},
                ],
                max_tokens=2000,
            )
            optimized[path] = response.choices[0].message.content
        return optimized
    except ImportError:
        console.print("[yellow]⚠ openai package not installed, skipping AI optimization[/yellow]")
        return files


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app()
