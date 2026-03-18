"""
FigmaForge - Test Suite
Run: pytest tests/ -v
"""

import sys
import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from parser import DesignParser, DesignNode, ComponentTree, Color, Spacing
from version_manager import VersionCompatibilityEngine
from generators.react_generator import ReactGenerator
from generators.nextjs_generator import NextjsGenerator
from generators.vue_generator import VueGenerator
from generators.flutter_generator import FlutterGenerator
from generators.swiftui_generator import SwiftUIGenerator


# ─── Fixtures ─────────────────────────────────────────────────────────────────

MOCK_FIGMA_FILE = {
    "name": "Test Design",
    "key": "abc123",
    "document": {
        "id": "0:0",
        "name": "Document",
        "type": "DOCUMENT",
        "children": [
            {
                "id": "1:0",
                "name": "Page 1",
                "type": "CANVAS",
                "children": [
                    {
                        "id": "2:0",
                        "name": "Navbar",
                        "type": "FRAME",
                        "absoluteBoundingBox": {"x": 0, "y": 0, "width": 1440, "height": 80},
                        "layoutMode": "HORIZONTAL",
                        "paddingTop": 16, "paddingRight": 24, "paddingBottom": 16, "paddingLeft": 24,
                        "itemSpacing": 16,
                        "fills": [{"type": "SOLID", "visible": True, "color": {"r": 0.1, "g": 0.1, "b": 0.1, "a": 1}}],
                        "strokes": [],
                        "effects": [],
                        "children": [
                            {
                                "id": "2:1",
                                "name": "Logo",
                                "type": "TEXT",
                                "absoluteBoundingBox": {"x": 24, "y": 24, "width": 120, "height": 32},
                                "characters": "FigmaForge",
                                "style": {"fontFamily": "Inter", "fontSize": 24, "fontWeight": 700},
                                "fills": [{"type": "SOLID", "visible": True, "color": {"r": 1, "g": 1, "b": 1, "a": 1}}],
                                "effects": [],
                                "children": [],
                            },
                            {
                                "id": "2:2",
                                "name": "Login Button",
                                "type": "RECTANGLE",
                                "absoluteBoundingBox": {"x": 1300, "y": 20, "width": 116, "height": 40},
                                "cornerRadius": 8,
                                "fills": [{"type": "SOLID", "visible": True, "color": {"r": 0.24, "g": 0.52, "b": 1, "a": 1}}],
                                "effects": [{"type": "DROP_SHADOW", "visible": True}],
                                "children": [],
                            },
                        ],
                    },
                    {
                        "id": "3:0",
                        "name": "Hero Card",
                        "type": "FRAME",
                        "absoluteBoundingBox": {"x": 0, "y": 80, "width": 1440, "height": 600},
                        "layoutMode": "VERTICAL",
                        "paddingTop": 80, "paddingRight": 120, "paddingBottom": 80, "paddingLeft": 120,
                        "itemSpacing": 24,
                        "cornerRadius": 0,
                        "fills": [{"type": "SOLID", "visible": True, "color": {"r": 0.97, "g": 0.97, "b": 0.97, "a": 1}}],
                        "effects": [],
                        "children": [
                            {
                                "id": "3:1",
                                "name": "Headline",
                                "type": "TEXT",
                                "characters": "Build faster with FigmaForge",
                                "style": {"fontFamily": "Inter", "fontSize": 48, "fontWeight": 700},
                                "fills": [{"type": "SOLID", "visible": True, "color": {"r": 0.08, "g": 0.08, "b": 0.08, "a": 1}}],
                                "effects": [],
                                "children": [],
                            }
                        ],
                    },
                ],
            }
        ],
    },
    "components": {},
    "styles": {},
}


def make_tree() -> ComponentTree:
    parser = DesignParser()
    return parser.parse(MOCK_FIGMA_FILE)


# ─── Parser Tests ─────────────────────────────────────────────────────────────

class TestDesignParser:

    def test_parses_file_name(self):
        tree = make_tree()
        assert tree.file_name == "Test Design"

    def test_parses_pages(self):
        tree = make_tree()
        assert len(tree.pages) == 1
        assert tree.pages[0].name == "Page 1"

    def test_parses_frame_as_container(self):
        tree = make_tree()
        navbar = tree.pages[0].children[0]
        assert navbar.name == "Navbar"
        assert navbar.node_type == "navbar"  # name-heuristic
        assert navbar.layout_direction == "HORIZONTAL"

    def test_parses_text_node(self):
        tree = make_tree()
        logo = tree.pages[0].children[0].children[0]
        assert logo.node_type == "label"
        assert logo.text == "FigmaForge"
        assert logo.font_size == 24
        assert logo.font_weight == 700

    def test_parses_colors(self):
        tree = make_tree()
        navbar = tree.pages[0].children[0]
        assert navbar.background_color is not None
        assert isinstance(navbar.background_color, Color)

    def test_shadow_detected(self):
        tree = make_tree()
        button = tree.pages[0].children[0].children[1]
        assert button.has_shadow is True

    def test_border_radius(self):
        tree = make_tree()
        button = tree.pages[0].children[0].children[1]
        assert button.border_radius == 8

    def test_padding_parsed(self):
        tree = make_tree()
        navbar = tree.pages[0].children[0]
        assert navbar.padding.top == 16
        assert navbar.padding.left == 24

    def test_color_to_hex(self):
        c = Color(r=0.24, g=0.52, b=1.0)
        assert c.to_hex().startswith("#")
        assert len(c.to_hex()) == 7

    def test_tree_serializable(self):
        tree = make_tree()
        d = tree.to_dict()
        assert isinstance(d, dict)
        assert "pages" in d


# ─── Version Manager Tests ────────────────────────────────────────────────────

class TestVersionCompatibilityEngine:

    def setup_method(self):
        self.engine = VersionCompatibilityEngine()

    def test_nextjs_14_react_18_tailwind_3_compatible(self):
        result = self.engine.check("nextjs", "14", "tailwind", "3")
        assert result["compatible"] is True
        assert result["errors"] == []

    def test_unknown_framework_error(self):
        result = self.engine.check("angular", "15", "tailwind", "3")
        assert result["compatible"] is False
        assert any("Unknown" in e for e in result["errors"])

    def test_unsupported_version_error(self):
        result = self.engine.check("nextjs", "99")
        assert result["compatible"] is False

    def test_vue2_deprecated_warning(self):
        result = self.engine.check("vue", "2", "tailwind", "3")
        assert any("EOL" in w or "outdated" in w.lower() for w in result["warnings"])

    def test_flutter_outdated_warning(self):
        result = self.engine.check("flutter", "2")
        assert any("outdated" in w.lower() or "recommended" in w.lower() for w in result["warnings"])

    def test_resolved_deps_populated(self):
        result = self.engine.check("nextjs", "14", "tailwind", "3")
        assert "next" in result["resolved"]
        assert "tailwindcss" in result["resolved"]

    def test_supported_versions(self):
        info = self.engine.supported_versions("nextjs")
        assert "14" in info["versions"]
        assert "tailwind" in info["styling_options"]

    def test_unknown_framework_versions(self):
        info = self.engine.supported_versions("django")
        assert "error" in info


# ─── React Generator Tests ────────────────────────────────────────────────────

class TestReactGenerator:

    def setup_method(self):
        self.gen = ReactGenerator(version="18", styling="tailwind")
        self.tree = make_tree()

    def test_generates_files(self):
        files = self.gen.generate(self.tree)
        assert len(files) > 0

    def test_component_files_created(self):
        files = self.gen.generate(self.tree)
        jsx_files = [f for f in files if f.endswith(".jsx")]
        assert len(jsx_files) > 0

    def test_index_barrel_export(self):
        files = self.gen.generate(self.tree)
        assert "src/components/index.js" in files

    def test_component_has_export_default(self):
        files = self.gen.generate(self.tree)
        jsx_files = {k: v for k, v in files.items() if k.endswith(".jsx")}
        for path, code in jsx_files.items():
            assert "export default function" in code

    def test_react_import_present(self):
        files = self.gen.generate(self.tree)
        jsx_files = {k: v for k, v in files.items() if k.endswith(".jsx")}
        for path, code in jsx_files.items():
            assert "import React" in code

    def test_tailwind_classes_generated(self):
        node = DesignNode(
            id="test",
            name="TestBtn",
            node_type="button",
            layout_direction="HORIZONTAL",
            padding=Spacing(top=12, right=16, bottom=12, left=16),
            background_color=Color(r=0.24, g=0.52, b=1.0),
            border_radius=8,
        )
        classes = self.gen._tailwind_classes(node)
        class_str = " ".join(classes)
        assert "flex" in class_str
        assert "rounded" in class_str
        assert "bg-[" in class_str

    def test_to_component_name(self):
        assert self.gen._to_component_name("Login Button") == "LoginButton"
        assert self.gen._to_component_name("nav bar") == "NavBar"
        assert self.gen._to_component_name("hero_card") == "HeroCard"
        assert self.gen._to_component_name("") == "Component"


# ─── Next.js Generator Tests ──────────────────────────────────────────────────

class TestNextjsGenerator:

    def setup_method(self):
        self.gen = NextjsGenerator(version="14", styling="tailwind")
        self.tree = make_tree()

    def test_generates_app_layout(self):
        files = self.gen.generate(self.tree)
        assert "src/app/layout.jsx" in files

    def test_generates_home_page(self):
        files = self.gen.generate(self.tree)
        assert "src/app/page.jsx" in files

    def test_generates_next_config(self):
        files = self.gen.generate(self.tree)
        assert "next.config.js" in files

    def test_generates_tailwind_config(self):
        files = self.gen.generate(self.tree)
        assert "tailwind.config.js" in files

    def test_generates_global_css(self):
        files = self.gen.generate(self.tree)
        assert "src/app/globals.css" in files
        css = files["src/app/globals.css"]
        assert "@tailwind base" in css

    def test_pages_router_for_v12(self):
        gen12 = NextjsGenerator(version="12", styling="tailwind")
        files = gen12.generate(self.tree)
        assert "src/pages/index.jsx" in files
        assert "src/pages/_app.jsx" in files

    def test_use_client_for_interactive(self):
        """Interactive nodes should get 'use client' directive."""
        from parser import DesignNode
        btn_node = DesignNode(id="b1", name="BtnX", node_type="button", figma_type="RECTANGLE")
        code = self.gen._generate_component(btn_node, "BtnX")
        assert '"use client"' in code


# ─── Vue Generator Tests ──────────────────────────────────────────────────────

class TestVueGenerator:

    def setup_method(self):
        self.gen = VueGenerator(version="3")
        self.tree = make_tree()

    def test_generates_vue_files(self):
        files = self.gen.generate(self.tree)
        vue_files = [f for f in files if f.endswith(".vue")]
        assert len(vue_files) > 0

    def test_app_vue_generated(self):
        files = self.gen.generate(self.tree)
        assert "src/App.vue" in files

    def test_main_js_generated(self):
        files = self.gen.generate(self.tree)
        assert "src/main.js" in files
        assert "createApp" in files["src/main.js"]

    def test_vite_config_generated(self):
        files = self.gen.generate(self.tree)
        assert "vite.config.js" in files


# ─── Flutter Generator Tests ──────────────────────────────────────────────────

class TestFlutterGenerator:

    def setup_method(self):
        self.gen = FlutterGenerator(version="3")
        self.tree = make_tree()

    def test_generates_dart_files(self):
        files = self.gen.generate(self.tree)
        dart_files = [f for f in files if f.endswith(".dart")]
        assert len(dart_files) > 0

    def test_main_dart_generated(self):
        files = self.gen.generate(self.tree)
        assert "lib/main.dart" in files
        assert "void main()" in files["lib/main.dart"]

    def test_pubspec_generated(self):
        files = self.gen.generate(self.tree)
        assert "pubspec.yaml" in files

    def test_widget_class_name(self):
        assert self.gen._to_class_name("Hero Card") == "HeroCard"
        assert self.gen._to_class_name("nav_bar") == "NavBar"


# ─── SwiftUI Generator Tests ──────────────────────────────────────────────────

class TestSwiftUIGenerator:

    def setup_method(self):
        self.gen = SwiftUIGenerator(version="5")
        self.tree = make_tree()

    def test_generates_swift_files(self):
        files = self.gen.generate(self.tree)
        swift_files = [f for f in files if f.endswith(".swift")]
        assert len(swift_files) > 0

    def test_content_view_generated(self):
        files = self.gen.generate(self.tree)
        assert "Sources/ContentView.swift" in files

    def test_app_entry_generated(self):
        files = self.gen.generate(self.tree)
        assert "Sources/FigmaForgeApp.swift" in files
        assert "@main" in files["Sources/FigmaForgeApp.swift"]

    def test_type_name_conversion(self):
        assert self.gen._to_type_name("Login Form") == "LoginForm"
        assert self.gen._to_type_name("nav_bar") == "NavBar"


# ─── Project Builder Tests ────────────────────────────────────────────────────

class TestProjectBuilder:

    def test_builds_project_directory(self, tmp_path):
        from project_builder import ProjectBuilder
        builder = ProjectBuilder("nextjs", "14", "tailwind", "3", "pnpm")
        tree = make_tree()
        gen = NextjsGenerator(version="14")
        files = gen.generate(tree)
        builder.build(tmp_path, files, tree)

        assert (tmp_path / "package.json").exists()
        assert (tmp_path / "README.md").exists()
        assert (tmp_path / ".gitignore").exists()

    def test_package_json_has_correct_deps(self, tmp_path):
        from project_builder import ProjectBuilder
        builder = ProjectBuilder("nextjs", "14", "tailwind", "3", "pnpm")
        tree = make_tree()
        pkg = builder._build_package_json(tree)

        assert "next" in pkg["dependencies"]
        assert "react" in pkg["dependencies"]
        assert "tailwindcss" in pkg["devDependencies"]

    def test_readme_mentions_framework(self, tmp_path):
        from project_builder import ProjectBuilder
        builder = ProjectBuilder("vue", "3", "tailwind", "3", "yarn")
        readme = builder._generate_readme(None)
        assert "vue" in readme.lower()
        assert "yarn" in readme
