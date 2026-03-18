"""
FigmaForge - Version Compatibility Engine
Detects incompatible framework/styling combinations and suggests corrections.
"""

from __future__ import annotations
from typing import Optional


# ─── Compatibility Matrix ──────────────────────────────────────────────────────

# Each entry: { "requires": {...}, "incompatible_with": [...], "notes": "..." }
COMPATIBILITY_MATRIX = {
    "react": {
        "supported_versions": ["17", "18", "19"],
        "styling": {
            "tailwind": ["2", "3", "4"],
            "styled-components": ["5", "6"],
            "css-modules": ["*"],
            "emotion": ["10", "11"],
        },
        "rules": [
            {"if_version": "19", "then_styling_tailwind_min": "3"},
            {"if_version": "17", "then_styling_tailwind_max": "3"},
        ],
    },
    "nextjs": {
        "supported_versions": ["12", "13", "14", "15"],
        "react_requires": {
            "12": "17",
            "13": "18",
            "14": "18",
            "15": "18",
        },
        "styling": {
            "tailwind": ["2", "3", "4"],
            "css-modules": ["*"],
            "styled-components": ["5", "6"],
        },
        "rules": [
            {"if_version": "15", "then_tailwind_min": "3"},
            {"if_version": "12", "then_tailwind_max": "3"},
            {"if_version": "13", "warn": "App Router is opt-in in Next.js 13; Pages Router is default."},
            {"if_version": "14", "note": "App Router is stable. Server Components are default."},
        ],
    },
    "vue": {
        "supported_versions": ["2", "3"],
        "styling": {
            "tailwind": ["2", "3", "4"],
            "scss": ["*"],
            "css-modules": ["*"],
        },
        "rules": [
            {"if_version": "2", "warn": "Vue 2 reached EOL December 2023. Consider upgrading to Vue 3."},
        ],
    },
    "flutter": {
        "supported_versions": ["2", "3"],
        "styling": {
            "none": ["*"],
        },
        "rules": [
            {"if_version": "2", "warn": "Flutter 2 is outdated. Flutter 3 is recommended."},
        ],
    },
    "swiftui": {
        "supported_versions": ["4", "5", "6"],
        "styling": {
            "none": ["*"],
        },
        "rules": [],
    },
}

# Tailwind CSS PostCSS requirements
TAILWIND_POSTCSS_REQUIRES = {
    "4": ">=8.0.0",
    "3": ">=7.0.0",
    "2": ">=7.0.0",
}

# Known pinned dependency versions
PINNED_VERSIONS = {
    "nextjs": {
        "12": {"next": "12.3.4", "react": "17.0.2", "react-dom": "17.0.2"},
        "13": {"next": "13.5.6", "react": "18.2.0", "react-dom": "18.2.0"},
        "14": {"next": "14.2.3", "react": "18.2.0", "react-dom": "18.2.0"},
        "15": {"next": "15.0.3", "react": "18.3.1", "react-dom": "18.3.1"},
    },
    "react": {
        "17": {"react": "17.0.2", "react-dom": "17.0.2"},
        "18": {"react": "18.2.0", "react-dom": "18.2.0"},
        "19": {"react": "19.0.0", "react-dom": "19.0.0"},
    },
    "vue": {
        "2": {"vue": "2.7.16"},
        "3": {"vue": "3.4.21"},
    },
    "flutter": {
        "2": {"flutter_sdk": ">=2.17.0 <3.0.0"},
        "3": {"flutter_sdk": ">=3.0.0"},
    },
    "swiftui": {
        "4": {"min_ios": "16.0", "min_macos": "13.0"},
        "5": {"min_ios": "17.0", "min_macos": "14.0"},
        "6": {"min_ios": "18.0", "min_macos": "15.0"},
    },
}

TAILWIND_PINNED = {
    "2": {"tailwindcss": "2.2.19", "postcss": "7.0.39", "autoprefixer": "9.8.8"},
    "3": {"tailwindcss": "3.4.1", "postcss": "8.4.35", "autoprefixer": "10.4.17"},
    "4": {"tailwindcss": "4.0.0", "postcss": "8.4.41", "autoprefixer": "10.4.19"},
}


# ─── Engine ───────────────────────────────────────────────────────────────────

class VersionCompatibilityEngine:
    """
    Checks and resolves version compatibility for framework + styling combinations.

    Returns a result dict with:
        - "compatible": bool
        - "warnings": list[str]
        - "errors": list[str]
        - "resolved": dict  (pinned dependency versions)
        - "auto_corrected": bool
    """

    def check(
        self,
        framework: str,
        version: str,
        styling: Optional[str] = "tailwind",
        tailwind_version: Optional[str] = "3",
    ) -> dict:
        warnings = []
        errors = []
        auto_corrected = False
        resolved_tailwind_version = tailwind_version

        matrix = COMPATIBILITY_MATRIX.get(framework)
        if not matrix:
            return {
                "compatible": False,
                "errors": [f"Unknown framework: {framework}"],
                "warnings": [],
                "resolved": {},
                "auto_corrected": False,
            }

        # Check supported versions
        supported = matrix.get("supported_versions", [])
        if version not in supported:
            errors.append(
                f"{framework} version '{version}' is not supported. "
                f"Supported: {', '.join(supported)}"
            )

        # Check styling support
        if styling and styling != "none":
            supported_styling = matrix.get("styling", {})
            if styling not in supported_styling:
                warnings.append(
                    f"Styling '{styling}' is not officially supported for {framework}. "
                    f"Supported: {', '.join(supported_styling.keys())}"
                )
            elif styling == "tailwind":
                supported_tw_versions = supported_styling.get("tailwind", [])
                if tailwind_version not in supported_tw_versions and "*" not in supported_tw_versions:
                    # Auto-correct to highest compatible
                    fallback = supported_tw_versions[-1] if supported_tw_versions else "3"
                    warnings.append(
                        f"Tailwind v{tailwind_version} is not supported with {framework} {version}. "
                        f"Auto-correcting to Tailwind v{fallback}."
                    )
                    resolved_tailwind_version = fallback
                    auto_corrected = True

        # Apply framework-specific rules
        for rule in matrix.get("rules", []):
            if rule.get("if_version") == version:
                if "warn" in rule:
                    warnings.append(rule["warn"])
                if "note" in rule:
                    warnings.append(f"Note: {rule['note']}")
                if "then_tailwind_min" in rule and styling == "tailwind":
                    min_tw = rule["then_tailwind_min"]
                    if int(resolved_tailwind_version) < int(min_tw):
                        warnings.append(
                            f"{framework} {version} requires Tailwind >= v{min_tw}. "
                            f"Auto-correcting from v{resolved_tailwind_version} to v{min_tw}."
                        )
                        resolved_tailwind_version = min_tw
                        auto_corrected = True

        # Build resolved dependency map
        resolved = {}
        fw_pins = PINNED_VERSIONS.get(framework, {}).get(version, {})
        resolved.update(fw_pins)

        if styling == "tailwind":
            tw_pins = TAILWIND_PINNED.get(resolved_tailwind_version, {})
            resolved.update(tw_pins)

        return {
            "compatible": len(errors) == 0,
            "warnings": warnings,
            "errors": errors,
            "resolved": resolved,
            "auto_corrected": auto_corrected,
            "resolved_tailwind_version": resolved_tailwind_version,
        }

    def supported_versions(self, framework: str) -> dict:
        """Return all supported versions and options for a framework."""
        matrix = COMPATIBILITY_MATRIX.get(framework, {})
        if not matrix:
            return {"error": f"Unknown framework: {framework}"}
        return {
            "framework": framework,
            "versions": matrix.get("supported_versions", []),
            "styling_options": list(matrix.get("styling", {}).keys()),
            "pinned_deps": PINNED_VERSIONS.get(framework, {}),
        }

    def suggest_compatible(self, framework: str, styling: str = "tailwind") -> dict:
        """Suggest the latest stable compatible version combination."""
        matrix = COMPATIBILITY_MATRIX.get(framework, {})
        if not matrix:
            return {}
        versions = matrix.get("supported_versions", [])
        latest = versions[-1] if versions else "latest"
        styling_versions = matrix.get("styling", {}).get(styling, ["3"])
        latest_styling = styling_versions[-1] if styling_versions and styling_versions[0] != "*" else "3"
        return {
            "framework": framework,
            "version": latest,
            "styling": styling,
            f"{styling}_version": latest_styling,
        }
