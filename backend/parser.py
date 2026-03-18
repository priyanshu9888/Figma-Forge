"""
FigmaForge - Design Parser
Converts raw Figma API JSON into a normalized component tree.

Figma Node Types → FigmaForge Types:
  FRAME       → Page / Container
  GROUP       → Container
  TEXT        → Label
  RECTANGLE   → Button / Card
  INSTANCE    → Component
  VECTOR      → Icon
  COMPONENT   → ComponentDef
  ELLIPSE     → Shape
  LINE        → Divider
  IMAGE       → Image
"""

from __future__ import annotations
from typing import Any, Optional
from dataclasses import dataclass, field, asdict


# ─── Normalized Models ────────────────────────────────────────────────────────

@dataclass
class Color:
    r: float = 0
    g: float = 0
    b: float = 0
    a: float = 1

    def to_hex(self) -> str:
        r = int(self.r * 255)
        g = int(self.g * 255)
        b = int(self.b * 255)
        return f"#{r:02x}{g:02x}{b:02x}"

    def to_rgba(self) -> str:
        return f"rgba({int(self.r*255)},{int(self.g*255)},{int(self.b*255)},{self.a:.2f})"


@dataclass
class Spacing:
    top: float = 0
    right: float = 0
    bottom: float = 0
    left: float = 0


@dataclass
class DesignNode:
    id: str = ""
    name: str = ""
    node_type: str = ""        # page | container | label | button | card | image | icon | divider | shape | component
    figma_type: str = ""       # original Figma type (FRAME, TEXT, etc.)

    # Layout
    x: float = 0
    y: float = 0
    width: float = 0
    height: float = 0
    padding: Optional[Spacing] = None
    gap: float = 0
    layout_direction: str = "NONE"   # HORIZONTAL | VERTICAL | NONE
    layout_align: str = "MIN"

    # Appearance
    background_color: Optional[Color] = None
    text_color: Optional[Color] = None
    border_color: Optional[Color] = None
    border_width: float = 0
    border_radius: float = 0
    opacity: float = 1.0
    visible: bool = True

    # Typography
    text: str = ""
    font_family: str = ""
    font_size: float = 14
    font_weight: int = 400
    text_align: str = "LEFT"
    line_height: Optional[float] = None
    letter_spacing: float = 0

    # Image
    image_url: str = ""

    # Children
    children: list["DesignNode"] = field(default_factory=list)

    # Effects
    has_shadow: bool = False
    has_blur: bool = False

    # Meta
    is_component: bool = False
    component_id: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        def _serialize(obj):
            if isinstance(obj, (DesignNode, Color, Spacing)):
                return asdict(obj)
            return obj
        d = asdict(self)
        return d


@dataclass
class ComponentTree:
    file_name: str = ""
    file_key: str = ""
    pages: list[DesignNode] = field(default_factory=list)
    colors: dict = field(default_factory=dict)   # design tokens
    typography: dict = field(default_factory=dict)
    components: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "file_name": self.file_name,
            "file_key": self.file_key,
            "pages": [p.to_dict() for p in self.pages],
            "design_tokens": {
                "colors": self.colors,
                "typography": self.typography,
            },
            "components": {k: v.to_dict() for k, v in self.components.items()},
        }


# ─── Parser ───────────────────────────────────────────────────────────────────

class DesignParser:
    """
    Parses a raw Figma API response into a normalized ComponentTree.
    """

    # Mapping from Figma node types to FigmaForge semantic types
    TYPE_MAP = {
        "DOCUMENT": "document",
        "CANVAS": "page",
        "FRAME": "container",
        "GROUP": "container",
        "COMPONENT": "component",
        "COMPONENT_SET": "component",
        "INSTANCE": "component",
        "TEXT": "label",
        "RECTANGLE": "shape",
        "ELLIPSE": "shape",
        "POLYGON": "shape",
        "STAR": "shape",
        "VECTOR": "icon",
        "LINE": "divider",
        "IMAGE": "image",
        "BOOLEAN_OPERATION": "shape",
        "SLICE": "image",
    }

    def parse(self, figma_data: dict) -> ComponentTree:
        """Entry point: parse the full Figma API response."""
        doc = figma_data.get("document", {})
        tree = ComponentTree(
            file_name=figma_data.get("name", "Untitled"),
            file_key=figma_data.get("key", ""),
        )

        # Extract design tokens
        tree.colors = self._extract_colors(figma_data)
        tree.typography = self._extract_typography(figma_data)

        # Parse pages (CANVAS nodes)
        for canvas in doc.get("children", []):
            page_node = self._parse_node(canvas)
            tree.pages.append(page_node)

        # Collect reusable component definitions
        components = figma_data.get("components", {})
        for comp_id, comp_meta in components.items():
            node = DesignNode(
                id=comp_id,
                name=comp_meta.get("name", ""),
                node_type="component",
                is_component=True,
                component_id=comp_id,
            )
            tree.components[comp_id] = node

        return tree

    def _parse_node(self, node: dict, depth: int = 0) -> DesignNode:
        """Recursively parse a Figma node."""
        figma_type = node.get("type", "FRAME")
        node_type = self._infer_semantic_type(node)

        dn = DesignNode(
            id=node.get("id", ""),
            name=node.get("name", ""),
            figma_type=figma_type,
            node_type=node_type,
            visible=node.get("visible", True),
            opacity=node.get("opacity", 1.0),
        )

        # Bounding box
        bb = node.get("absoluteBoundingBox") or node.get("size") or {}
        dn.x = bb.get("x", 0)
        dn.y = bb.get("y", 0)
        dn.width = bb.get("width", 0)
        dn.height = bb.get("height", 0)

        # Layout / auto-layout
        layout_mode = node.get("layoutMode", "NONE")
        dn.layout_direction = layout_mode
        dn.gap = node.get("itemSpacing", 0)

        padding = Spacing(
            top=node.get("paddingTop", 0),
            right=node.get("paddingRight", 0),
            bottom=node.get("paddingBottom", 0),
            left=node.get("paddingLeft", 0),
        )
        dn.padding = padding

        # Corner radius
        dn.border_radius = node.get("cornerRadius", 0)

        # Background / fill color
        fills = node.get("fills", [])
        bg_color = self._extract_primary_fill_color(fills)
        dn.background_color = bg_color

        # Stroke / border
        strokes = node.get("strokes", [])
        stroke_color = self._extract_primary_fill_color(strokes)
        dn.border_color = stroke_color
        stroke_weights = node.get("strokeWeight", 0)
        dn.border_width = stroke_weights

        # Typography (TEXT nodes)
        if figma_type == "TEXT":
            style = node.get("style", {})
            dn.text = node.get("characters", "")
            dn.font_family = style.get("fontFamily", "")
            dn.font_size = style.get("fontSize", 14)
            dn.font_weight = style.get("fontWeight", 400)
            dn.text_align = style.get("textAlignHorizontal", "LEFT")
            raw_lh = style.get("lineHeightPx")
            dn.line_height = raw_lh
            dn.letter_spacing = style.get("letterSpacing", 0)
            # Text color from fills
            dn.text_color = bg_color
            dn.background_color = None

        # Effects
        effects = node.get("effects", [])
        dn.has_shadow = any(e.get("type") == "DROP_SHADOW" and e.get("visible", True) for e in effects)
        dn.has_blur = any(e.get("type") in ("LAYER_BLUR", "BACKGROUND_BLUR") and e.get("visible", True) for e in effects)

        # Component instance
        if figma_type == "INSTANCE":
            dn.is_component = True
            dn.component_id = node.get("componentId", "")

        # Image fills
        image_fill = next((f for f in fills if f.get("type") == "IMAGE"), None)
        if image_fill:
            dn.node_type = "image"
            dn.image_url = image_fill.get("imageRef", "")

        # Tag smart semantic hints
        dn.tags = self._auto_tag(node, dn)

        # Recurse children
        for child in node.get("children", []):
            child_node = self._parse_node(child, depth + 1)
            dn.children.append(child_node)

        return dn

    def _infer_semantic_type(self, node: dict) -> str:
        """Infer a semantic UI type from Figma node properties."""
        figma_type = node.get("type", "")
        name = node.get("name", "").lower()

        base = self.TYPE_MAP.get(figma_type, "container")

        # Name-based heuristics
        if any(k in name for k in ["button", "btn", "cta"]):
            return "button"
        if any(k in name for k in ["card", "tile", "panel"]):
            return "card"
        if any(k in name for k in ["navbar", "nav", "header"]):
            return "navbar"
        if any(k in name for k in ["footer"]):
            return "footer"
        if any(k in name for k in ["input", "field", "textbox"]):
            return "input"
        if any(k in name for k in ["icon", "ico"]):
            return "icon"
        if any(k in name for k in ["image", "img", "photo", "thumbnail"]):
            return "image"
        if any(k in name for k in ["modal", "dialog", "popup"]):
            return "modal"
        if any(k in name for k in ["sidebar"]):
            return "sidebar"
        if figma_type == "CANVAS":
            return "page"

        return base

    def _extract_primary_fill_color(self, fills: list) -> Optional[Color]:
        """Extract the first visible solid fill color."""
        for fill in fills:
            if fill.get("type") == "SOLID" and fill.get("visible", True):
                c = fill.get("color", {})
                return Color(
                    r=c.get("r", 0),
                    g=c.get("g", 0),
                    b=c.get("b", 0),
                    a=fill.get("opacity", c.get("a", 1)),
                )
        return None

    def _extract_colors(self, figma_data: dict) -> dict:
        """Extract global color styles as design tokens."""
        styles = figma_data.get("styles", {})
        color_tokens = {}
        for style_id, style_meta in styles.items():
            if style_meta.get("styleType") == "FILL":
                color_tokens[style_meta.get("name", style_id)] = style_id
        return color_tokens

    def _extract_typography(self, figma_data: dict) -> dict:
        """Extract global text styles as design tokens."""
        styles = figma_data.get("styles", {})
        type_tokens = {}
        for style_id, style_meta in styles.items():
            if style_meta.get("styleType") == "TEXT":
                type_tokens[style_meta.get("name", style_id)] = style_id
        return type_tokens

    def _auto_tag(self, node: dict, dn: DesignNode) -> list[str]:
        """Generate descriptive tags for a node."""
        tags = []
        if dn.has_shadow:
            tags.append("shadow")
        if dn.border_radius > 0:
            tags.append("rounded")
        if dn.layout_direction == "HORIZONTAL":
            tags.append("flex-row")
        elif dn.layout_direction == "VERTICAL":
            tags.append("flex-col")
        if dn.border_width > 0:
            tags.append("bordered")
        if node.get("clipsContent"):
            tags.append("overflow-hidden")
        return tags
