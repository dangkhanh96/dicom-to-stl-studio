#!/usr/bin/env python3
"""
Builds a 100% offline, zero-CDN standalone static/index.html from the source HTML
by compiling every Tailwind utility class used in HTML & JS into an embedded <style>.
Verifies 100% utility coverage and zero external script/link URLs.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PREFLIGHT_AND_THEME = """    :root {
      --background: #0b0f17;
      --card: #131a26;
      --content: #0f1520;
      --border: #253045;
      --foreground: #e5edf8;
      --muted-foreground: #8fa1ba;
      --primary: #38bdf8;
      --primary-foreground: #06131f;
      --secondary: #1e293b;
      --secondary-foreground: #e2e8f0;
      --success: #22c55e;
      --warning: #f59e0b;
      --error: #f43f5e;
    }
    *, ::before, ::after {
      box-sizing: border-box;
      border-width: 0;
      border-style: solid;
      border-color: var(--border);
    }
    html {
      line-height: 1.5;
      -webkit-text-size-adjust: 100%;
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    }
    body {
      margin: 0;
      line-height: inherit;
    }
    h1, h2, h3, h4, p, ul, ol, figure, blockquote {
      margin: 0;
    }
    h1, h2, h3, h4 {
      font-size: inherit;
      font-weight: inherit;
    }
    button, input, optgroup, select, textarea {
      font-family: inherit;
      font-feature-settings: inherit;
      font-variation-settings: inherit;
      font-size: 100%;
      font-weight: inherit;
      line-height: inherit;
      letter-spacing: inherit;
      color: inherit;
      margin: 0;
      padding: 0;
    }
    button, select {
      text-transform: none;
    }
    button, [type="button"], [type="reset"], [type="submit"] {
      -webkit-appearance: button;
      background-color: transparent;
      background-image: none;
    }
    button:not(:disabled), [role="button"]:not(:disabled) {
      cursor: pointer;
    }
    svg, img, video, canvas {
      display: block;
      vertical-align: middle;
    }
    code, pre {
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
    }
    [hidden] {
      display: none !important;
    }
"""

CUSTOM_NON_UTILITY = {
    "axis-btn",
    "drop-active",
    "group",
    "layer-btn",
    "mode-btn",
    "side-btn",
    "skull-only",
    "spine-hu-btn",
    "spine-only",
    "tabular-nums",
    "tool-btn",
    "tool2d-btn",
    "wl-btn",
}

SPACING = {
    "0": "0px",
    "0.5": "0.125rem",
    "1": "0.25rem",
    "1.5": "0.375rem",
    "2": "0.5rem",
    "2.5": "0.625rem",
    "3": "0.75rem",
    "3.5": "0.875rem",
    "4": "1rem",
    "5": "1.25rem",
    "6": "1.5rem",
    "8": "2rem",
    "10": "2.5rem",
    "11": "2.75rem",
    "12": "3rem",
    "14": "3.5rem",
    "16": "4rem",
    "20": "5rem",
    "48": "12rem",
}

MAX_W = {
    "xl": "36rem",
    "3xl": "48rem",
    "7xl": "80rem",
    "full": "100%",
}

TEXT_SIZES = {
    "xs": ("0.75rem", "1rem"),
    "sm": ("0.875rem", "1.25rem"),
    "base": ("1rem", "1.5rem"),
    "lg": ("1.125rem", "1.75rem"),
    "xl": ("1.25rem", "1.75rem"),
    "2xl": ("1.5rem", "2rem"),
}

ROUNDED = {
    "rounded": "0.25rem",
    "rounded-sm": "0.125rem",
    "rounded-md": "0.375rem",
    "rounded-lg": "0.5rem",
    "rounded-xl": "0.75rem",
    "rounded-2xl": "1rem",
    "rounded-full": "9999px",
}

STATIC_RULES = {
    "hidden": "display: none !important;",
    "block": "display: block;",
    "inline-block": "display: inline-block;",
    "flex": "display: flex;",
    "inline-flex": "display: inline-flex;",
    "grid": "display: grid;",
    "relative": "position: relative;",
    "absolute": "position: absolute;",
    "inset-0": "inset: 0px;",
    "flex-col": "flex-direction: column;",
    "flex-wrap": "flex-wrap: wrap;",
    "items-center": "align-items: center;",
    "items-start": "align-items: flex-start;",
    "justify-between": "justify-content: space-between;",
    "justify-center": "justify-content: center;",
    "shrink-0": "flex-shrink: 0;",
    "min-w-0": "min-width: 0px;",
    "mx-auto": "margin-left: auto; margin-right: auto;",
    "w-full": "width: 100%;",
    "h-full": "height: 100%;",
    "max-h-full": "max-height: 100%;",
    "aspect-square": "aspect-ratio: 1 / 1;",
    "overflow-hidden": "overflow: hidden;",
    "overflow-y-auto": "overflow-y: auto;",
    "truncate": "overflow: hidden; text-overflow: ellipsis; white-space: nowrap;",
    "text-left": "text-align: left;",
    "text-center": "text-align: center;",
    "text-right": "text-align: right;",
    "uppercase": "text-transform: uppercase;",
    "font-medium": "font-weight: 500;",
    "font-semibold": "font-weight: 600;",
    "font-bold": "font-weight: 700;",
    "font-mono": 'font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;',
    "antialiased": "-webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale;",
    "leading-tight": "line-height: 1.25;",
    "leading-relaxed": "line-height: 1.625;",
    "tracking-tight": "letter-spacing: -0.025em;",
    "tracking-wider": "letter-spacing: 0.05em;",
    "text-white": "color: #ffffff;",
    "bg-black": "background-color: #000000;",
    "bg-black/70": "background-color: rgba(0, 0, 0, 0.7);",
    "bg-black/75": "background-color: rgba(0, 0, 0, 0.75);",
    "border": "border-width: 1px;",
    "border-t": "border-top-width: 1px;",
    "border-b": "border-bottom-width: 1px;",
    "border-t-2": "border-top-width: 2px;",
    "border-dashed": "border-style: dashed;",
    "cursor-pointer": "cursor: pointer;",
    "cursor-grab": "cursor: grab;",
    "cursor-grabbing": "cursor: grabbing;",
    "cursor-not-allowed": "cursor: not-allowed;",
    "select-none": "user-select: none;",
    "pointer-events-none": "pointer-events: none;",
    "transition-all": "transition-property: all; transition-timing-function: cubic-bezier(0.4, 0, 0.2, 1); transition-duration: 150ms;",
    "transition-colors": "transition-property: color, background-color, border-color, text-decoration-color, fill, stroke; transition-timing-function: cubic-bezier(0.4, 0, 0.2, 1); transition-duration: 150ms;",
    "transition-opacity": "transition-property: opacity; transition-timing-function: cubic-bezier(0.4, 0, 0.2, 1); transition-duration: 150ms;",
    "opacity-35": "opacity: 0.35;",
    "opacity-40": "opacity: 0.4;",
    "opacity-90": "opacity: 0.9;",
}

BREAKPOINTS = {
    "sm": "640px",
    "md": "768px",
    "lg": "1024px",
}


def css_escape(cls: str) -> str:
    out = []
    for ch in cls:
        if ch.isalnum() or ch in "-_":
            out.append(ch)
        else:
            out.append("\\" + ch)
    return "".join(out)


def compile_base_utility(util: str) -> tuple[str, str] | None:
    """Return (decl, extra_child_selector_suffix) or None if unknown."""
    if util in STATIC_RULES:
        return (STATIC_RULES[util], "")
    if util in ROUNDED:
        return (f"border-radius: {ROUNDED[util]};", "")

    # Arbitrary color / font-size / accent
    m = re.fullmatch(r"bg-\[(.+)\]", util)
    if m:
        return (f"background-color: {m.group(1)};", "")
    m = re.fullmatch(r"text-\[(var\(.+\))\]", util)
    if m:
        return (f"color: {m.group(1)};", "")
    m = re.fullmatch(r"text-\[(\d+(?:\.\d+)?px)\]", util)
    if m:
        return (f"font-size: {m.group(1)}; line-height: 1.35;", "")
    m = re.fullmatch(r"border-\[(.+)\]", util)
    if m:
        return (f"border-color: {m.group(1)};", "")
    m = re.fullmatch(r"accent-\[(.+)\]", util)
    if m:
        return (f"accent-color: {m.group(1)};", "")

    # Text sizes
    m = re.fullmatch(r"text-(xs|sm|base|lg|xl|2xl)", util)
    if m:
        fs, lh = TEXT_SIZES[m.group(1)]
        return (f"font-size: {fs}; line-height: {lh};", "")

    # Grid columns / spans
    m = re.fullmatch(r"grid-cols-(\d+)", util)
    if m:
        return (f"grid-template-columns: repeat({m.group(1)}, minmax(0, 1fr));", "")
    m = re.fullmatch(r"col-span-(\d+)", util)
    if m:
        return (f"grid-column: span {m.group(1)} / span {m.group(1)};", "")

    # Space-y
    m = re.fullmatch(r"space-y-([0-9.]+)", util)
    if m and m.group(1) in SPACING:
        val = SPACING[m.group(1)]
        return (f"margin-top: {val};", " > :not([hidden]) ~ :not([hidden])")

    # Spacing utilities: p, px, py, pt, pb, pl, pr, m, mt, gap, gap-x, gap-y, w, h, max-h, top, bottom, left, right
    m = re.fullmatch(r"(p|px|py|pt|pb|pl|pr|m|mt|gap|gap-x|gap-y|w|h|max-h|top|bottom|left|right)-([0-9.]+)", util)
    if m and m.group(2) in SPACING:
        prop, val = m.group(1), SPACING[m.group(2)]
        mapping = {
            "p": f"padding: {val};",
            "px": f"padding-left: {val}; padding-right: {val};",
            "py": f"padding-top: {val}; padding-bottom: {val};",
            "pt": f"padding-top: {val};",
            "pb": f"padding-bottom: {val};",
            "pl": f"padding-left: {val};",
            "pr": f"padding-right: {val};",
            "m": f"margin: {val};",
            "mt": f"margin-top: {val};",
            "gap": f"gap: {val};",
            "gap-x": f"column-gap: {val};",
            "gap-y": f"row-gap: {val};",
            "w": f"width: {val};",
            "h": f"height: {val};",
            "max-h": f"max-height: {val};",
            "top": f"top: {val};",
            "bottom": f"bottom: {val};",
            "left": f"left: {val};",
            "right": f"right: {val};",
        }
        return (mapping[prop], "")

    m = re.fullmatch(r"max-w-(xl|3xl|7xl|full)", util)
    if m:
        return (f"max-width: {MAX_W[m.group(1)]};", "")

    return None


def extract_all_classes(html: str) -> set[str]:
    classes: set[str] = set()
    for m in re.finditer(r'class="([^"]+)"', html):
        for tok in m.group(1).split():
            classes.add(tok)
    for m in re.finditer(r"(?:className\s*=\s*['\"`])([^'\"`]+)['\"`]", html):
        for tok in m.group(1).split():
            if "${" not in tok:
                classes.add(tok)
    for m in re.finditer(r"classList\.(?:add|remove|toggle)\(\s*['\"]([^'\"]+)['\"]", html):
        classes.add(m.group(1))
    return classes


def cascade_priority(cls: str) -> tuple[int, str]:
    util = cls.split(":")[-1]
    if util == "hidden":
        return (90, cls)
    if re.fullmatch(r"(p|m|gap)-[0-9.]+", util) or util == "border":
        return (10, cls)
    if re.fullmatch(r"(px|py|mx|my|gap-x|gap-y)-.+", util) or util in ("border-t", "border-b", "border-t-2"):
        return (20, cls)
    if re.fullmatch(r"(pt|pb|pl|pr|mt|mb|ml|mr)-.+", util):
        return (30, cls)
    return (50, cls)


def build_offline_css(classes: set[str]) -> str:
    base_rules: list[str] = []
    state_rules: list[str] = []
    media_rules: dict[str, list[str]] = {bp: [] for bp in BREAKPOINTS}
    uncovered: list[str] = []

    for cls in sorted(classes, key=cascade_priority):
        if cls in CUSTOM_NON_UTILITY:
            continue

        parts = cls.split(":")
        util = parts[-1]
        variants = parts[:-1]

        compiled = compile_base_utility(util)
        if compiled is None:
            uncovered.append(cls)
            continue
        decl, child_suffix = compiled

        bp = None
        pseudo = ""
        prefix = ""
        ok = True
        for v in variants:
            if v in BREAKPOINTS:
                bp = v
            elif v == "hover":
                pseudo += ":hover"
            elif v == "disabled":
                pseudo += ":disabled"
            elif v == "active":
                pseudo += ":active"
            elif v == "group-hover":
                prefix = ".group:hover "
            else:
                ok = False
        if not ok:
            uncovered.append(cls)
            continue

        sel = f"{prefix}.{css_escape(cls)}{pseudo}{child_suffix}"
        rule = f"    {sel} {{ {decl} }}"

        if bp:
            media_rules[bp].append("  " + rule)
        elif pseudo or prefix:
            state_rules.append(rule)
        else:
            base_rules.append(rule)

    if uncovered:
        raise RuntimeError(f"Uncovered Tailwind classes: {', '.join(uncovered)}")

    sections = [PREFLIGHT_AND_THEME.rstrip()]
    sections.append("    /* Compiled Offline Utility Classes (100% zero-CDN coverage) */")
    sections.extend(base_rules)
    sections.extend(state_rules)
    for bp, min_w in BREAKPOINTS.items():
        if media_rules[bp]:
            sections.append(f"    @media (min-width: {min_w}) {{")
            sections.extend(media_rules[bp])
            sections.append("    }")
    return "\n".join(sections) + "\n"


def build(src_path: Path, dst_path: Path) -> None:
    html = src_path.read_text(encoding="utf-8")
    classes = extract_all_classes(html)
    offline_css = build_offline_css(classes)

    cdn_tag = '  <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>\n'
    if cdn_tag not in html:
        raise RuntimeError("Expected Tailwind CDN script tag not found in source HTML")
    html = html.replace(cdn_tag, "", 1)

    style_marker = "  <style>\n"
    if style_marker not in html:
        raise RuntimeError("Expected <style> block not found in source HTML")
    html = html.replace(style_marker, f"  <style>\n{offline_css}", 1)

    # Verify zero external http/https script or link tags remain
    if re.search(r'<(?:script|link)\b[^>]+https?://', html, re.IGNORECASE):
        raise RuntimeError("External network URL still present in offline build!")

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text(html, encoding="utf-8")
    print(f"Built 100% offline {dst_path} ({len(html):,} bytes, {len(classes)} classes verified, 0 CDN deps)")


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/123cf7a0-d484-4a0a-b3e1-796c3f7e04d1/dicom_to_stl_studio.html")
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/home/antigravity/dicom-to-stl/static/index.html")
    build(src, dst)
