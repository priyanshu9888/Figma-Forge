"""
FigmaForge - Project Builder
Assembles generated code files into a complete project folder structure.
"""

from __future__ import annotations
import json
import shutil
from pathlib import Path
from typing import Optional

from version_manager import PINNED_VERSIONS, TAILWIND_PINNED


class ProjectBuilder:
    """
    Builds a complete project directory from generated component files.

    Steps:
        1. Copy base template (if exists)
        2. Write generated component files
        3. Write package.json / pubspec.yaml
        4. Write README.md
        5. Write .env.example
        6. Write config files (tsconfig, tailwind, etc.)
    """

    TEMPLATES_DIR = Path(__file__).parent.parent / "templates"

    def __init__(
        self,
        framework: str,
        version: str,
        styling: Optional[str] = "tailwind",
        tailwind_version: Optional[str] = "3",
        package_manager: Optional[str] = "npm",
    ):
        self.framework = framework
        self.version = version
        self.styling = styling
        self.tailwind_version = tailwind_version
        self.package_manager = package_manager

    def build(self, output_dir: Path, files: dict[str, str], tree=None):
        """Write all generated files to output_dir."""
        output_dir.mkdir(parents=True, exist_ok=True)

        # Copy base template if present
        template_path = self.TEMPLATES_DIR / self.framework / self.version
        if template_path.exists():
            shutil.copytree(str(template_path), str(output_dir), dirs_exist_ok=True)

        # Write all generated code files
        for rel_path, content in files.items():
            file_path = output_dir / rel_path
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content, encoding="utf-8")

        # Write package manifest
        if self.framework in ("react", "nextjs", "vue"):
            pkg = self._build_package_json(tree)
            (output_dir / "package.json").write_text(
                json.dumps(pkg, indent=2), encoding="utf-8"
            )
        elif self.framework == "flutter":
            # pubspec.yaml already written by generator; ensure it exists
            pass
        elif self.framework == "swiftui":
            self._write_xcode_project_stub(output_dir, tree)

        # README
        (output_dir / "README.md").write_text(
            self._generate_readme(tree), encoding="utf-8"
        )

        # .env.example
        (output_dir / ".env.example").write_text(
            self._generate_env_example(), encoding="utf-8"
        )

        # .gitignore
        (output_dir / ".gitignore").write_text(
            self._generate_gitignore(), encoding="utf-8"
        )

    # ─── Package JSON ──────────────────────────────────────────────────────────

    def _build_package_json(self, tree) -> dict:
        name = "figmaforge-app"
        if tree:
            import re
            name = re.sub(r"[^a-z0-9\-]", "-", tree.file_name.lower()).strip("-") or "figmaforge-app"

        deps = {}
        dev_deps = {}

        fw_pins = PINNED_VERSIONS.get(self.framework, {}).get(self.version, {})
        deps.update(fw_pins)

        if self.framework == "nextjs":
            deps["next"] = fw_pins.get("next", f"^{self.version}.0.0")
            deps["react"] = fw_pins.get("react", "^18.2.0")
            deps["react-dom"] = fw_pins.get("react-dom", "^18.2.0")
        elif self.framework == "react":
            deps["react"] = fw_pins.get("react", "^18.2.0")
            deps["react-dom"] = fw_pins.get("react-dom", "^18.2.0")
        elif self.framework == "vue":
            deps["vue"] = fw_pins.get("vue", "^3.4.0")

        if self.styling == "tailwind":
            tw = TAILWIND_PINNED.get(self.tailwind_version, {})
            dev_deps["tailwindcss"] = tw.get("tailwindcss", f"^{self.tailwind_version}.0.0")
            dev_deps["postcss"] = tw.get("postcss", "^8.4.0")
            dev_deps["autoprefixer"] = tw.get("autoprefixer", "^10.4.0")

        scripts = self._get_scripts()

        return {
            "name": name,
            "version": "0.1.0",
            "private": True,
            "scripts": scripts,
            "dependencies": deps,
            "devDependencies": dev_deps,
        }

    def _get_scripts(self) -> dict:
        if self.framework == "nextjs":
            return {
                "dev": "next dev",
                "build": "next build",
                "start": "next start",
                "lint": "next lint",
            }
        elif self.framework == "react":
            return {
                "dev": "vite",
                "build": "vite build",
                "preview": "vite preview",
                "lint": "eslint src --ext .js,.jsx",
            }
        elif self.framework == "vue":
            return {
                "dev": "vite",
                "build": "vite build",
                "preview": "vite preview",
            }
        return {}

    # ─── README ───────────────────────────────────────────────────────────────

    def _generate_readme(self, tree) -> str:
        file_name = tree.file_name if tree else "FigmaForge App"
        pm = self.package_manager
        run_cmd = {
            "react": f"{pm} run dev",
            "nextjs": f"{pm} run dev",
            "vue": f"{pm} run dev",
            "flutter": "flutter run",
            "swiftui": "open FigmaForgeApp.xcodeproj",
        }.get(self.framework, f"{pm} run dev")

        install_cmd = {
            "npm": "npm install",
            "yarn": "yarn",
            "pnpm": "pnpm install",
            "bun": "bun install",
        }.get(pm, "npm install")

        return f"""\
# {file_name}

> Auto-generated by **FigmaForge** — Figma to production-ready code converter.

## Stack

- **Framework**: {self.framework.capitalize()} {self.version}
- **Styling**: {self.styling or "None"}{f" v{self.tailwind_version}" if self.styling == "tailwind" else ""}
- **Package manager**: {pm}

## Getting Started

```bash
# Install dependencies
{install_cmd}

# Start development server
{run_cmd}
```

## Project Structure

```
src/
├── components/   # Auto-generated Figma components
├── app/          # Next.js App Router pages
└── tokens.js     # Design tokens (colors, typography)
```

## Customization

Components are generated in `src/components/`. Each file corresponds to a
Figma top-level frame. You can edit them freely — FigmaForge will not
overwrite files unless you regenerate the project.

## Regenerating

```bash
figmaforge generate \\
  --figma <your-figma-url> \\
  --framework {self.framework} \\
  --version {self.version} \\
  --pm {pm}
```

---

*Generated with ❤️ by [FigmaForge](https://github.com/figmaforge)*
"""

    def _generate_env_example(self) -> str:
        return """\
# FigmaForge environment variables

# Your Figma personal access token
# Get it at: https://www.figma.com/settings (Personal Access Tokens)
FIGMA_TOKEN=your_figma_token_here

# (Optional) OpenAI API key for AI code optimization
OPENAI_API_KEY=your_openai_key_here
"""

    def _generate_gitignore(self) -> str:
        lines = [
            "# Dependencies",
            "node_modules/",
            ".pnpm-store/",
            "",
            "# Build output",
            ".next/",
            "dist/",
            "build/",
            "out/",
            "",
            "# Environment",
            ".env",
            ".env.local",
            ".env.production",
            "",
            "# IDE",
            ".vscode/",
            ".idea/",
            "",
            "# OS",
            ".DS_Store",
            "Thumbs.db",
            "",
            "# Flutter",
            ".dart_tool/",
            "*.g.dart",
        ]
        return "\n".join(lines)

    def _write_xcode_project_stub(self, output_dir: Path, tree):
        """Write a minimal Swift Package.swift for SwiftUI projects."""
        name = "FigmaForgeApp"
        (output_dir / "Package.swift").write_text(
            f"""\
// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "{name}",
    platforms: [
        .iOS(.v{self._swiftui_min_ios()}),
        .macOS(.v{self._swiftui_min_macos()}),
    ],
    targets: [
        .executableTarget(name: "{name}", path: "Sources"),
    ]
)
""",
            encoding="utf-8",
        )

    def _swiftui_min_ios(self) -> str:
        return {"4": "16", "5": "17", "6": "18"}.get(self.version, "16")

    def _swiftui_min_macos(self) -> str:
        return {"4": "13", "5": "14", "6": "15"}.get(self.version, "13")
