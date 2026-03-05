#!/usr/bin/env python3
"""
Generate editor themes from palette JSON files.

Reads palettes/*.json, produces:
  - helix/<name>-<variant>.toml          (12 Helix theme files)
  - wezterm/<name>-<variant>.toml        (12 WezTerm color schemes)
  - vscode/themes/<name>-<variant>.json  (12 VS Code color themes)
  - vscode/package.json                  (VS Code extension manifest)
  - previews/<name>-<variant>.svg        (12 SVG preview images)
  - report.txt                           (contrast & accessibility report)
"""

import os, json, math, colorsys, sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ═══════════════════════════════════════════════════════════════════════════════
#  COLOR SCIENCE UTILITIES
# ═══════════════════════════════════════════════════════════════════════════════

def hex_to_rgb(h):
    """#rrggbb → (r, g, b) floats 0-1"""
    h = h.lstrip('#')
    return tuple(int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4))

def rgb_to_hex(r, g, b):
    """(r, g, b) floats 0-1 → #rrggbb, clamped"""
    def c(v): return max(0, min(255, int(v * 255 + 0.5)))
    return f"#{c(r):02x}{c(g):02x}{c(b):02x}"

def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def luminance(hex_color):
    """WCAG relative luminance"""
    r, g, b = hex_to_rgb(hex_color)
    return 0.2126 * srgb_to_linear(r) + 0.7152 * srgb_to_linear(g) + 0.0722 * srgb_to_linear(b)

def contrast(fg_hex, bg_hex):
    """WCAG contrast ratio between two colors"""
    lf, lb = luminance(fg_hex), luminance(bg_hex)
    lighter, darker = max(lf, lb), min(lf, lb)
    return (lighter + 0.05) / (darker + 0.05)

def hsl_hue(hex_color):
    """HSL hue in degrees (0-360)"""
    r, g, b = hex_to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360

def hsl_lightness(hex_color):
    """HSL lightness 0-100"""
    r, g, b = hex_to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return l * 100

def hue_distance(h1, h2):
    """Minimum angular distance between two hues"""
    d = abs(h1 - h2) % 360
    return min(d, 360 - d)

def perceptual_distance(hex1, hex2):
    """Simple perceptual distance (Euclidean in linear RGB, weighted)"""
    r1, g1, b1 = [srgb_to_linear(c) for c in hex_to_rgb(hex1)]
    r2, g2, b2 = [srgb_to_linear(c) for c in hex_to_rgb(hex2)]
    return math.sqrt(0.3*(r1-r2)**2 + 0.59*(g1-g2)**2 + 0.11*(b1-b2)**2)

def blue_ratio(hex_color):
    """Blue channel as fraction of total RGB"""
    r, g, b = hex_to_rgb(hex_color)
    total = r + g + b
    return b / total if total > 0 else 0.333

def brighten(hex_color, amount=0.12):
    """Brighten a hex color by increasing HSL lightness"""
    r, g, b = hex_to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = min(1.0, l + amount)
    r2, g2, b2 = colorsys.hls_to_rgb(h, l, s)
    return rgb_to_hex(r2, g2, b2)


# ═══════════════════════════════════════════════════════════════════════════════
#  PALETTE LOADING
# ═══════════════════════════════════════════════════════════════════════════════

def load_palettes():
    """Load all palette JSON files from palettes/ directory"""
    palette_dir = os.path.join(SCRIPT_DIR, "palettes")
    palettes = []
    for fname in sorted(os.listdir(palette_dir)):
        if fname.endswith(".json"):
            with open(os.path.join(palette_dir, fname)) as f:
                palettes.append(json.load(f))
    return palettes


# ═══════════════════════════════════════════════════════════════════════════════
#  VALIDATION
# ═══════════════════════════════════════════════════════════════════════════════

def validate_palette(palette):
    """Validate a palette against all constraints. Returns (passes, failures)."""
    passes = []
    failures = []
    text = palette["text"]
    accents = palette["accents"]
    name = palette["name"]

    for vname, variant in palette["variants"].items():
        bg = variant["bg"]
        tag = f"{name}/{vname}"

        # Text contrast checks
        for key, min_ratio in [("text", 7.0), ("fg", 7.0), ("subtle", 5.0),
                                ("subtle_bright", 5.0), ("operator", 5.0),
                                ("muted", 4.5), ("muted_bright", 5.0)]:
            if key not in text:
                continue
            r = contrast(text[key], bg)
            entry = f"{tag}: {key} ({text[key]}) on bg ({bg}) = {r:.2f}:1 (need {min_ratio}:1)"
            if r >= min_ratio:
                passes.append(f"PASS {entry}")
            else:
                failures.append(f"FAIL {entry}")

        # Accent contrast checks — on bg AND surface0 (popups, statusline)
        surface0 = variant["surface0"]
        for bg_label, bg_color in [("bg", bg), ("surface0", surface0)]:
            for key, color in accents.items():
                r = contrast(color, bg_color)
                entry = f"{tag}: accent.{key} ({color}) on {bg_label} ({bg_color}) = {r:.2f}:1 (need 4.5:1)"
                if r >= 4.5:
                    passes.append(f"PASS {entry}")
                else:
                    failures.append(f"FAIL {entry}")

    # Hue separation (skip member which is desaturated)
    accent_keys = [k for k in accents if k != "member"]
    hues = {k: hsl_hue(accents[k]) for k in accent_keys}
    for i, k1 in enumerate(accent_keys):
        for k2 in accent_keys[i+1:]:
            d = hue_distance(hues[k1], hues[k2])
            entry = f"{name}: hue({k1}={hues[k1]:.0f}°, {k2}={hues[k2]:.0f}°) = {d:.0f}° (need ≥25°)"
            if d >= 25:
                passes.append(f"PASS {entry}")
            else:
                failures.append(f"FAIL {entry}")

    return passes, failures


# ═══════════════════════════════════════════════════════════════════════════════
#  HELIX THEME GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

def helix_theme(palette, variant_key):
    """Generate a Helix .toml theme from palette + variant."""
    t = palette["text"]
    a = palette["accents"]
    v = palette["variants"][variant_key]
    label = v["label"]
    desc = v.get("desc", "")

    return f'''\
# {label} — {desc}
# Part of the {palette["label"]} theme family
# {palette["tagline"]}

# ─── Rainbow brackets ────────────────────────────────────────────────────────
rainbow = ["yellow", "orange", "teal", "blue", "purple", "green"]

# ═══════════════════════════════════════════════════════════════════════════════
#  SYNTAX HIGHLIGHTING
# ═══════════════════════════════════════════════════════════════════════════════

# ─── Types ────────────────────────────────────────────────────────────────────
"type"                          = {{ fg = "yellow", modifiers = ["bold"] }}
"type.builtin"                  = {{ fg = "yellow" }}
"type.parameter"                = {{ fg = "purple", modifiers = ["italic"] }}
"type.enum"                     = {{ fg = "yellow" }}
"type.enum.variant"             = {{ fg = "purple" }}

# ─── Constructor ──────────────────────────────────────────────────────────────
"constructor"                   = {{ fg = "yellow", modifiers = ["bold"] }}

# ─── Constants ────────────────────────────────────────────────────────────────
"constant"                      = {{ fg = "purple" }}
"constant.builtin"              = {{ fg = "purple", modifiers = ["bold"] }}
"constant.builtin.boolean"      = {{ fg = "purple", modifiers = ["bold"] }}
"constant.character"            = {{ fg = "purple" }}
"constant.character.escape"     = {{ fg = "orange" }}
"constant.numeric"              = {{ fg = "purple" }}
"constant.numeric.integer"      = {{ fg = "purple" }}
"constant.numeric.float"        = {{ fg = "purple" }}

# ─── Strings ──────────────────────────────────────────────────────────────────
"string"                        = {{ fg = "green" }}
"string.regexp"                 = {{ fg = "red" }}
"string.special"                = {{ fg = "teal" }}
"string.special.path"           = {{ fg = "teal" }}
"string.special.url"            = {{ fg = "teal", underline = {{ style = "line" }} }}
"string.special.symbol"         = {{ fg = "teal" }}

# ─── Comments ─────────────────────────────────────────────────────────────────
"comment"                       = {{ fg = "muted", modifiers = ["italic"] }}
"comment.line"                  = {{ fg = "muted", modifiers = ["italic"] }}
"comment.line.documentation"    = {{ fg = "muted_bright", modifiers = ["italic"] }}
"comment.block"                 = {{ fg = "muted", modifiers = ["italic"] }}
"comment.block.documentation"   = {{ fg = "muted_bright", modifiers = ["italic"] }}
"comment.unused"                = {{ fg = "muted_dim", modifiers = ["italic"] }}

# ─── Variables ────────────────────────────────────────────────────────────────
"variable"                      = "text"
"variable.builtin"              = {{ fg = "red", modifiers = ["italic"] }}
"variable.parameter"            = {{ fg = "text", modifiers = ["italic"] }}
"variable.other.member"         = {{ fg = "member" }}
"variable.other.member.private" = {{ fg = "member", modifiers = ["italic"] }}

# ─── Labels ───────────────────────────────────────────────────────────────────
"label"                         = {{ fg = "teal" }}

# ─── Punctuation ──────────────────────────────────────────────────────────────
"punctuation"                   = "subtle"
"punctuation.delimiter"         = "subtle"
"punctuation.bracket"           = "subtle"
"punctuation.special"           = {{ fg = "red" }}

# ─── Keywords ─────────────────────────────────────────────────────────────────
"keyword"                       = {{ fg = "indigo" }}
"keyword.control"               = {{ fg = "indigo" }}
"keyword.control.conditional"   = {{ fg = "indigo", modifiers = ["italic"] }}
"keyword.control.repeat"        = {{ fg = "indigo", modifiers = ["italic"] }}
"keyword.control.import"        = {{ fg = "indigo", modifiers = ["italic"] }}
"keyword.control.return"        = {{ fg = "indigo", modifiers = ["bold"] }}
"keyword.control.exception"     = {{ fg = "indigo", modifiers = ["bold"] }}
"keyword.operator"              = {{ fg = "indigo" }}
"keyword.directive"             = {{ fg = "purple" }}
"keyword.function"              = {{ fg = "indigo" }}
"keyword.storage"               = {{ fg = "indigo" }}
"keyword.storage.type"          = {{ fg = "indigo" }}
"keyword.storage.modifier"      = {{ fg = "indigo", modifiers = ["italic"] }}

# ─── Operators ────────────────────────────────────────────────────────────────
"operator"                      = {{ fg = "operator" }}

# ─── Functions ────────────────────────────────────────────────────────────────
"function"                      = {{ fg = "blue" }}
"function.builtin"              = {{ fg = "blue", modifiers = ["italic"] }}
"function.method"               = {{ fg = "teal" }}
"function.method.private"       = {{ fg = "teal", modifiers = ["italic"] }}
"function.macro"                = {{ fg = "purple", modifiers = ["bold"] }}
"function.special"              = {{ fg = "red" }}

# ─── Tags (HTML/XML) ─────────────────────────────────────────────────────────
"tag"                           = {{ fg = "red" }}
"tag.builtin"                   = {{ fg = "red", modifiers = ["bold"] }}

# ─── Namespace ────────────────────────────────────────────────────────────────
"namespace"                     = {{ fg = "yellow", modifiers = ["italic"] }}

# ─── Special ──────────────────────────────────────────────────────────────────
"special"                       = {{ fg = "orange" }}
"attribute"                     = {{ fg = "orange" }}

# ─── Markup ───────────────────────────────────────────────────────────────────
"markup.heading"                = {{ fg = "yellow", modifiers = ["bold"] }}
"markup.heading.marker"         = {{ fg = "muted" }}
"markup.heading.1"              = {{ fg = "yellow", modifiers = ["bold"] }}
"markup.heading.2"              = {{ fg = "blue", modifiers = ["bold"] }}
"markup.heading.3"              = {{ fg = "indigo", modifiers = ["bold"] }}
"markup.heading.4"              = {{ fg = "teal", modifiers = ["bold"] }}
"markup.heading.5"              = {{ fg = "purple", modifiers = ["bold"] }}
"markup.heading.6"              = {{ fg = "red" }}
"markup.list.unnumbered"        = {{ fg = "teal" }}
"markup.list.numbered"          = {{ fg = "teal" }}
"markup.list.checked"           = {{ fg = "green" }}
"markup.list.unchecked"         = {{ fg = "muted" }}
"markup.bold"                   = {{ fg = "text", modifiers = ["bold"] }}
"markup.italic"                 = {{ fg = "text", modifiers = ["italic"] }}
"markup.strikethrough"          = {{ fg = "muted", modifiers = ["crossed_out"] }}
"markup.link"                   = {{ fg = "teal" }}
"markup.link.url"               = {{ fg = "teal", underline = {{ style = "line" }} }}
"markup.link.label"             = {{ fg = "member" }}
"markup.link.text"              = {{ fg = "blue" }}
"markup.quote"                  = {{ fg = "muted_bright", modifiers = ["italic"] }}
"markup.raw"                    = {{ fg = "purple" }}
"markup.raw.inline"             = {{ fg = "purple" }}
"markup.raw.block"              = {{ fg = "purple" }}

# ─── Markup (Interface) ──────────────────────────────────────────────────────
"markup.normal.completion"      = {{ fg = "text" }}
"markup.normal.hover"           = {{ fg = "text" }}
"markup.heading.completion"     = {{ fg = "yellow", modifiers = ["bold"] }}
"markup.heading.hover"          = {{ fg = "yellow", modifiers = ["bold"] }}
"markup.raw.inline.completion"  = {{ fg = "purple" }}
"markup.raw.inline.hover"       = {{ fg = "purple" }}

# ─── Diff ─────────────────────────────────────────────────────────────────────
"diff.plus"                     = {{ fg = "green" }}
"diff.plus.gutter"              = {{ fg = "green" }}
"diff.minus"                    = {{ fg = "red" }}
"diff.minus.gutter"             = {{ fg = "red" }}
"diff.delta"                    = {{ fg = "orange" }}
"diff.delta.moved"              = {{ fg = "indigo" }}
"diff.delta.conflict"           = {{ fg = "red" }}
"diff.delta.gutter"             = {{ fg = "orange" }}


# ═══════════════════════════════════════════════════════════════════════════════
#  EDITOR / UI
# ═══════════════════════════════════════════════════════════════════════════════

"ui.background"                 = {{ fg = "fg", bg = "bg" }}
"ui.background.separator"       = {{ fg = "surface1" }}
"ui.text"                       = {{ fg = "fg" }}
"ui.text.focus"                 = {{ fg = "text", bg = "menu_sel" }}
"ui.text.inactive"              = {{ fg = "muted" }}
"ui.text.info"                  = {{ fg = "blue" }}
"ui.text.directory"             = {{ fg = "teal", modifiers = ["bold"] }}

"ui.cursor"                     = {{ fg = "bg", bg = "fg" }}
"ui.cursor.normal"              = {{ fg = "bg", bg = "yellow" }}
"ui.cursor.insert"              = {{ fg = "bg", bg = "orange" }}
"ui.cursor.select"              = {{ fg = "bg", bg = "indigo" }}
"ui.cursor.match"               = {{ fg = "text", bg = "match_bg", modifiers = ["bold"] }}
"ui.cursor.primary"             = {{ fg = "bg", bg = "fg" }}
"ui.cursor.primary.normal"      = {{ fg = "bg", bg = "yellow" }}
"ui.cursor.primary.insert"      = {{ fg = "bg", bg = "orange" }}
"ui.cursor.primary.select"      = {{ fg = "bg", bg = "indigo" }}

"ui.gutter"                     = {{ bg = "bg" }}
"ui.gutter.selected"            = {{ bg = "cursorline" }}
"ui.linenr"                     = {{ fg = "linenr" }}
"ui.linenr.selected"            = {{ fg = "orange", modifiers = ["bold"] }}

"ui.statusline"                 = {{ fg = "text", bg = "surface0" }}
"ui.statusline.inactive"        = {{ fg = "muted", bg = "mantle" }}
"ui.statusline.normal"          = {{ fg = "bg_dark", bg = "yellow", modifiers = ["bold"] }}
"ui.statusline.insert"          = {{ fg = "bg_dark", bg = "orange", modifiers = ["bold"] }}
"ui.statusline.select"          = {{ fg = "bg_dark", bg = "indigo", modifiers = ["bold"] }}
"ui.statusline.separator"       = {{ fg = "surface1" }}

"ui.bufferline"                 = {{ fg = "muted", bg = "mantle" }}
"ui.bufferline.active"          = {{ fg = "text", bg = "surface0", modifiers = ["bold"] }}
"ui.bufferline.background"      = {{ bg = "mantle" }}

"ui.popup"                      = {{ fg = "text", bg = "surface0" }}
"ui.popup.info"                 = {{ fg = "text", bg = "surface0" }}
"ui.menu"                       = {{ fg = "text", bg = "surface0" }}
"ui.menu.selected"              = {{ fg = "text", bg = "menu_sel" }}
"ui.menu.scroll"                = {{ fg = "orange", bg = "surface1" }}
"ui.help"                       = {{ fg = "text", bg = "surface0" }}

"ui.picker.header"              = {{ fg = "muted", bg = "surface0" }}
"ui.picker.header.column"       = {{ fg = "muted" }}
"ui.picker.header.column.active" = {{ fg = "orange", modifiers = ["bold"] }}

"ui.window"                     = {{ fg = "surface2" }}

"ui.virtual.ruler"              = {{ bg = "surface0" }}
"ui.virtual.whitespace"         = {{ fg = "surface1" }}
"ui.virtual.indent-guide"       = {{ fg = "surface1" }}
"ui.virtual.inlay-hint"         = {{ fg = "muted_dim", modifiers = ["italic"] }}
"ui.virtual.inlay-hint.parameter" = {{ fg = "muted_dim", modifiers = ["italic"] }}
"ui.virtual.inlay-hint.type"    = {{ fg = "muted_dim", modifiers = ["italic"] }}
"ui.virtual.wrap"               = {{ fg = "surface1" }}
"ui.virtual.jump-label"         = {{ fg = "bg_dark", bg = "orange", modifiers = ["bold"] }}

"ui.selection"                  = {{ bg = "selection" }}
"ui.selection.primary"          = {{ bg = "selection_bright" }}
"ui.highlight"                  = {{ bg = "highlight", modifiers = ["bold"] }}
"ui.highlight.frameline"        = {{ bg = "surface2" }}

"ui.cursorline.primary"         = {{ bg = "cursorline" }}
"ui.cursorline.secondary"       = {{ bg = "cursorline_dim" }}
"ui.cursorcolumn.primary"       = {{ bg = "cursorline" }}
"ui.cursorcolumn.secondary"     = {{ bg = "cursorline_dim" }}

"ui.debug.breakpoint"           = {{ fg = "red" }}
"ui.debug.active"               = {{ fg = "orange" }}

"warning"                       = {{ fg = "orange" }}
"error"                         = {{ fg = "red" }}
"info"                          = {{ fg = "blue" }}
"hint"                          = {{ fg = "teal" }}
"diagnostic"                    = {{ underline = {{ color = "orange", style = "curl" }} }}
"diagnostic.hint"               = {{ underline = {{ color = "teal", style = "curl" }} }}
"diagnostic.info"               = {{ underline = {{ color = "blue", style = "curl" }} }}
"diagnostic.warning"            = {{ underline = {{ color = "orange", style = "curl" }} }}
"diagnostic.error"              = {{ underline = {{ color = "red", style = "curl" }} }}
"diagnostic.unnecessary"        = {{ fg = "muted_dim", modifiers = ["dim"] }}
"diagnostic.deprecated"         = {{ fg = "muted", modifiers = ["crossed_out"] }}

"tabstop"                       = {{ bg = "surface1" }}


# ═══════════════════════════════════════════════════════════════════════════════
#  PALETTE
# ═══════════════════════════════════════════════════════════════════════════════
[palette]

# ── Base surfaces ─────────────────────────────────────────────────────────────
bg_dark          = "{v['bg_dark']}"
mantle           = "{v['mantle']}"
bg               = "{v['bg']}"
surface0         = "{v['surface0']}"
surface1         = "{v['surface1']}"
surface2         = "{v['surface2']}"

cursorline       = "{v['cursorline']}"
cursorline_dim   = "{v['cursorline_dim']}"

selection        = "{v['selection']}"
selection_bright = "{v['selection_bright']}"
match_bg         = "{v['match_bg']}"
highlight        = "{v['highlight']}"
menu_sel         = "{v['menu_sel']}"

# ── Text tones ────────────────────────────────────────────────────────────────
fg               = "{t['fg']}"
text             = "{t['text']}"
subtle           = "{t['subtle']}"
subtle_bright    = "{t['subtle_bright']}"
operator         = "{t['operator']}"
muted            = "{t['muted']}"
muted_bright     = "{t['muted_bright']}"
muted_dim        = "{t['muted_dim']}"
linenr           = "{v['linenr']}"

# ── Accents ───────────────────────────────────────────────────────────────────
red              = "{a['red']}"
orange           = "{a['orange']}"
yellow           = "{a['yellow']}"
green            = "{a['green']}"
teal             = "{a['teal']}"
blue             = "{a['blue']}"
indigo           = "{a['indigo']}"
purple           = "{a['purple']}"
member           = "{a['member']}"
'''


# ═══════════════════════════════════════════════════════════════════════════════
#  WEZTERM COLOR SCHEME GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

def wezterm_theme(palette, variant_key):
    """Generate a WezTerm color scheme TOML from palette + variant."""
    t = palette["text"]
    a = palette["accents"]
    v = palette["variants"][variant_key]
    label = v["label"]
    desc = v.get("desc", "")

    return f'''\
# {label} — {desc}
# WezTerm color scheme — part of the {palette["label"]} theme family
#
# Install: copy to ~/.config/wezterm/colors/{label.replace(" ", "-")}.toml
# Use:     config.color_scheme = '{label}'

[colors]
foreground    = "{t['fg']}"
background    = "{v['bg']}"

cursor_bg     = "{a['orange']}"
cursor_fg     = "{v['bg']}"
cursor_border = "{a['orange']}"

selection_fg  = "{t['text']}"
selection_bg  = "{v['selection_bright']}"

scrollbar_thumb = "{v['surface1']}"
split         = "{v['surface2']}"

compose_cursor = "{a['orange']}"

ansi = [
  "{v['surface0']}",  # black
  "{a['red']}",      # red
  "{a['green']}",      # green
  "{a['yellow']}",      # yellow
  "{a['blue']}",     # blue
  "{a['purple']}",     # magenta
  "{a['teal']}",      # cyan
  "{t['fg']}",        # white
]

brights = [
  "{v['surface2']}",  # bright black
  "{a['orange']}",     # bright red
  "{brighten(a['green'])}",          # bright green
  "{brighten(a['yellow'])}",     # bright yellow
  "{a['indigo']}",       # bright blue
  "{brighten(a['purple'])}",  # bright magenta
  "{brighten(a['teal'])}",          # bright cyan
  "{t['text']}",      # bright white
]

[colors.tab_bar]
background = "{v['bg_dark']}"

[colors.tab_bar.active_tab]
bg_color = "{v['surface0']}"
fg_color = "{t['text']}"
intensity = "Bold"

[colors.tab_bar.inactive_tab]
bg_color = "{v['mantle']}"
fg_color = "{t['muted']}"

[colors.tab_bar.inactive_tab_hover]
bg_color = "{v['surface0']}"
fg_color = "{t['fg']}"
italic = true

[colors.tab_bar.new_tab]
bg_color = "{v['mantle']}"
fg_color = "{t['muted']}"

[colors.tab_bar.new_tab_hover]
bg_color = "{v['surface0']}"
fg_color = "{a['orange']}"

[metadata]
name = "{label}"
author = "Alex"
origin_url = ""
'''


# ═══════════════════════════════════════════════════════════════════════════════
#  VS CODE COLOR THEME GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

def vscode_theme(palette, variant_key):
    """Generate a VS Code color theme JSON from palette + variant."""
    t = palette["text"]
    a = palette["accents"]
    v = palette["variants"][variant_key]
    label = v["label"]
    desc = v.get("desc", "")

    theme = {
        "$schema": "vscode://schemas/color-theme",
        "name": label,
        "type": "dark",
        "semanticHighlighting": True,

        # ─── Workbench / UI colors ───────────────────────────────────────
        "colors": {
            # Editor core
            "editor.background":                       v["bg"],
            "editor.foreground":                       t["fg"],
            "editor.lineHighlightBackground":          v["cursorline"],
            "editor.selectionBackground":              v["selection_bright"],
            "editor.inactiveSelectionBackground":      v["selection"],
            "editor.findMatchBackground":              v["match_bg"],
            "editor.findMatchHighlightBackground":     v["highlight"],
            "editor.wordHighlightBackground":          v["highlight"],
            "editor.wordHighlightStrongBackground":    v["highlight"],
            "editorCursor.foreground":                 a["orange"],
            "editorLineNumber.foreground":             v["linenr"],
            "editorLineNumber.activeForeground":       a["orange"],
            "editorIndentGuide.background":            v["surface1"],
            "editorIndentGuide.activeBackground":      v["surface2"],
            "editorRuler.foreground":                  v["surface1"],
            "editorWhitespace.foreground":             v["surface1"],
            "editorBracketMatch.background":           v["match_bg"],
            "editorBracketMatch.border":               a["yellow"],

            # Editor widgets (find bar, suggest, hover)
            "editorWidget.background":                 v["surface0"],
            "editorWidget.border":                     v["surface2"],
            "editorSuggestWidget.background":          v["surface0"],
            "editorSuggestWidget.border":              v["surface2"],
            "editorSuggestWidget.selectedBackground":  v["menu_sel"],
            "editorSuggestWidget.highlightForeground": a["orange"],
            "editorHoverWidget.background":            v["surface0"],
            "editorHoverWidget.border":                v["surface2"],

            # Gutter (diff decorations)
            "editorGutter.addedBackground":            a["green"],
            "editorGutter.modifiedBackground":         a["orange"],
            "editorGutter.deletedBackground":          a["red"],

            # Diagnostics
            "editorError.foreground":                  a["red"],
            "editorWarning.foreground":                a["orange"],
            "editorInfo.foreground":                   a["blue"],
            "editorHint.foreground":                   a["teal"],

            # Inlay hints
            "editorInlayHint.foreground":              t["muted_dim"],
            "editorInlayHint.background":              v["bg"] + "00",

            # Overview ruler (scrollbar decorations)
            "editorOverviewRuler.errorForeground":     a["red"],
            "editorOverviewRuler.warningForeground":   a["orange"],
            "editorOverviewRuler.infoForeground":      a["blue"],

            # Sidebar
            "sideBar.background":                      v["mantle"],
            "sideBar.foreground":                      t["text"],
            "sideBar.border":                          v["surface0"],
            "sideBarTitle.foreground":                 t["text"],
            "sideBarSectionHeader.background":         v["surface0"],
            "sideBarSectionHeader.foreground":         t["text"],

            # Activity bar (leftmost icon strip)
            "activityBar.background":                  v["bg_dark"],
            "activityBar.foreground":                  t["text"],
            "activityBar.inactiveForeground":          t["muted"],
            "activityBar.border":                      v["surface0"],
            "activityBarBadge.background":             a["orange"],
            "activityBarBadge.foreground":             v["bg_dark"],

            # Status bar
            "statusBar.background":                    v["surface0"],
            "statusBar.foreground":                    t["text"],
            "statusBar.border":                        v["surface0"],
            "statusBar.debuggingBackground":           a["orange"],
            "statusBar.debuggingForeground":           v["bg_dark"],
            "statusBar.noFolderBackground":            v["surface0"],

            # Title bar
            "titleBar.activeBackground":               v["bg_dark"],
            "titleBar.activeForeground":               t["text"],
            "titleBar.inactiveBackground":             v["bg_dark"],
            "titleBar.inactiveForeground":             t["muted"],
            "titleBar.border":                         v["surface0"],

            # Tabs
            "tab.activeBackground":                    v["bg"],
            "tab.activeForeground":                    t["text"],
            "tab.inactiveBackground":                  v["mantle"],
            "tab.inactiveForeground":                  t["muted"],
            "tab.border":                              v["surface0"],
            "tab.activeBorder":                        v["bg"],
            "tab.activeBorderTop":                     a["orange"],
            "editorGroupHeader.tabsBackground":        v["mantle"],

            # Panel (terminal, output)
            "panel.background":                        v["mantle"],
            "panel.border":                            v["surface0"],
            "panelTitle.activeForeground":             t["text"],
            "panelTitle.activeBorder":                 a["orange"],
            "panelTitle.inactiveForeground":           t["muted"],

            # Lists (sidebar explorer, command palette results)
            "list.activeSelectionBackground":          v["menu_sel"],
            "list.activeSelectionForeground":          t["text"],
            "list.hoverBackground":                    v["cursorline"],
            "list.hoverForeground":                    t["text"],
            "list.inactiveSelectionBackground":        v["surface0"],
            "list.highlightForeground":                a["orange"],
            "list.focusBackground":                    v["menu_sel"],

            # Input controls
            "input.background":                        v["surface0"],
            "input.foreground":                        t["text"],
            "input.border":                            v["surface1"],
            "input.placeholderForeground":             t["muted"],
            "inputOption.activeBorder":                a["orange"],
            "dropdown.background":                     v["surface0"],
            "dropdown.border":                         v["surface1"],
            "dropdown.foreground":                     t["text"],

            # Buttons
            "button.background":                       a["indigo"],
            "button.foreground":                       v["bg_dark"],
            "button.hoverBackground":                  brighten(a["indigo"], 0.08),

            # Scrollbar
            "scrollbar.shadow":                        v["bg_dark"],
            "scrollbarSlider.background":              v["surface1"] + "80",
            "scrollbarSlider.hoverBackground":         v["surface2"] + "aa",
            "scrollbarSlider.activeBackground":        v["surface2"],

            # Minimap
            "minimap.selectionHighlight":              v["selection_bright"],
            "minimap.findMatchHighlight":              v["match_bg"],

            # Peek view
            "peekView.border":                         a["blue"],
            "peekViewEditor.background":               v["mantle"],
            "peekViewResult.background":               v["surface0"],
            "peekViewTitle.background":                v["surface0"],
            "peekViewTitleLabel.foreground":            t["text"],
            "peekViewTitleDescription.foreground":      t["muted"],

            # Git decorations
            "gitDecoration.addedResourceForeground":       a["green"],
            "gitDecoration.modifiedResourceForeground":    a["orange"],
            "gitDecoration.deletedResourceForeground":     a["red"],
            "gitDecoration.untrackedResourceForeground":   a["teal"],
            "gitDecoration.conflictingResourceForeground": a["red"],
            "gitDecoration.ignoredResourceForeground":     t["muted_dim"],

            # Breadcrumbs
            "breadcrumb.foreground":                   t["muted"],
            "breadcrumb.focusForeground":              t["text"],
            "breadcrumb.activeSelectionForeground":    t["text"],
            "breadcrumbPicker.background":             v["surface0"],

            # Terminal
            "terminal.background":                     v["bg"],
            "terminal.foreground":                     t["fg"],
            "terminal.ansiBlack":                      v["surface0"],
            "terminal.ansiRed":                        a["red"],
            "terminal.ansiGreen":                      a["green"],
            "terminal.ansiYellow":                     a["yellow"],
            "terminal.ansiBlue":                       a["blue"],
            "terminal.ansiMagenta":                    a["purple"],
            "terminal.ansiCyan":                       a["teal"],
            "terminal.ansiWhite":                      t["fg"],
            "terminal.ansiBrightBlack":                v["surface2"],
            "terminal.ansiBrightRed":                  a["orange"],
            "terminal.ansiBrightGreen":                brighten(a["green"]),
            "terminal.ansiBrightYellow":               brighten(a["yellow"]),
            "terminal.ansiBrightBlue":                 a["indigo"],
            "terminal.ansiBrightMagenta":              brighten(a["purple"]),
            "terminal.ansiBrightCyan":                 brighten(a["teal"]),
            "terminal.ansiBrightWhite":                t["text"],
            "terminalCursor.foreground":               a["orange"],

            # Bracket pair colorization
            "editorBracketHighlight.foreground1":       a["yellow"],
            "editorBracketHighlight.foreground2":       a["orange"],
            "editorBracketHighlight.foreground3":       a["teal"],
            "editorBracketHighlight.foreground4":       a["blue"],
            "editorBracketHighlight.foreground5":       a["purple"],
            "editorBracketHighlight.foreground6":       a["green"],

            # Focus border & widget shadow
            "focusBorder":                             a["indigo"] + "80",
            "widget.shadow":                           v["bg_dark"] + "80",

            # Notifications
            "notificationCenter.border":               v["surface2"],
            "notifications.background":                v["surface0"],
            "notifications.foreground":                t["text"],
        },

        # ─── Syntax highlighting (TextMate scopes) ──────────────────────
        "tokenColors": [
            # Comments
            {
                "scope": ["comment", "punctuation.definition.comment"],
                "settings": {"foreground": t["muted"], "fontStyle": "italic"}
            },
            {
                "scope": ["comment.line.documentation", "comment.block.documentation"],
                "settings": {"foreground": t["muted_bright"], "fontStyle": "italic"}
            },

            # Strings
            {
                "scope": ["string", "string.quoted"],
                "settings": {"foreground": a["green"]}
            },
            {
                "scope": ["string.regexp"],
                "settings": {"foreground": a["red"]}
            },
            {
                "scope": ["string.other.link", "markup.underline.link"],
                "settings": {"foreground": a["teal"], "fontStyle": "underline"}
            },

            # Constants
            {
                "scope": ["constant", "constant.language", "constant.numeric",
                           "constant.character", "support.constant"],
                "settings": {"foreground": a["purple"]}
            },
            {
                "scope": ["constant.language.boolean"],
                "settings": {"foreground": a["purple"], "fontStyle": "bold"}
            },
            {
                "scope": ["constant.character.escape"],
                "settings": {"foreground": a["orange"]}
            },

            # Keywords
            {
                "scope": ["keyword", "keyword.control", "keyword.operator.expression",
                           "keyword.operator.new", "keyword.operator.delete",
                           "keyword.operator.sizeof",
                           "storage", "storage.type"],
                "settings": {"foreground": a["indigo"]}
            },
            {
                "scope": ["keyword.control.conditional", "keyword.control.loop",
                           "keyword.control.import", "keyword.control.from",
                           "keyword.control.export", "storage.modifier"],
                "settings": {"foreground": a["indigo"], "fontStyle": "italic"}
            },
            {
                "scope": ["keyword.control.return", "keyword.control.flow.return",
                           "keyword.control.exception", "keyword.control.trycatch"],
                "settings": {"foreground": a["indigo"], "fontStyle": "bold"}
            },

            # Operators
            {
                "scope": ["keyword.operator", "keyword.operator.assignment",
                           "keyword.operator.arithmetic", "keyword.operator.logical",
                           "keyword.operator.comparison"],
                "settings": {"foreground": t["operator"]}
            },

            # Functions
            {
                "scope": ["entity.name.function", "support.function",
                           "meta.function-call entity.name.function"],
                "settings": {"foreground": a["blue"]}
            },
            {
                "scope": ["support.function.builtin"],
                "settings": {"foreground": a["blue"], "fontStyle": "italic"}
            },
            {
                "scope": ["entity.name.function.member",
                           "support.function.method"],
                "settings": {"foreground": a["teal"]}
            },
            {
                "scope": ["entity.name.function.macro", "support.function.macro"],
                "settings": {"foreground": a["purple"], "fontStyle": "bold"}
            },
            {
                "scope": ["entity.name.function.decorator", "meta.decorator",
                           "punctuation.decorator"],
                "settings": {"foreground": a["orange"]}
            },

            # Types
            {
                "scope": ["entity.name.type", "entity.name.class",
                           "support.type", "support.class"],
                "settings": {"foreground": a["yellow"], "fontStyle": "bold"}
            },
            {
                "scope": ["entity.name.type.primitive", "support.type.primitive",
                           "storage.type.primitive", "storage.type.built-in",
                           "support.type.builtin"],
                "settings": {"foreground": a["yellow"]}
            },
            {
                "scope": ["entity.name.type.parameter", "meta.type.parameters"],
                "settings": {"foreground": a["purple"], "fontStyle": "italic"}
            },
            {
                "scope": ["entity.name.type.enum"],
                "settings": {"foreground": a["yellow"]}
            },
            {
                "scope": ["constant.other.enum", "variable.other.enummember"],
                "settings": {"foreground": a["purple"]}
            },

            # Constructors
            {
                "scope": ["entity.name.function.constructor",
                           "support.function.constructor"],
                "settings": {"foreground": a["yellow"], "fontStyle": "bold"}
            },

            # Namespace / module
            {
                "scope": ["entity.name.namespace", "entity.name.module",
                           "entity.name.package", "support.other.namespace"],
                "settings": {"foreground": a["yellow"], "fontStyle": "italic"}
            },

            # Variables
            {
                "scope": ["variable", "variable.other.readwrite"],
                "settings": {"foreground": t["fg"]}
            },
            {
                "scope": ["variable.language", "variable.language.this",
                           "variable.language.self"],
                "settings": {"foreground": a["red"], "fontStyle": "italic"}
            },
            {
                "scope": ["variable.parameter", "variable.parameter.function"],
                "settings": {"foreground": t["text"], "fontStyle": "italic"}
            },
            {
                "scope": ["variable.other.property", "variable.other.object.property",
                           "variable.other.member", "support.variable.property"],
                "settings": {"foreground": a["member"]}
            },

            # Tags (HTML/XML)
            {
                "scope": ["entity.name.tag"],
                "settings": {"foreground": a["red"]}
            },
            {
                "scope": ["entity.name.tag.html", "entity.name.tag.xml"],
                "settings": {"foreground": a["red"], "fontStyle": "bold"}
            },

            # Attributes
            {
                "scope": ["entity.other.attribute-name"],
                "settings": {"foreground": a["orange"]}
            },

            # Punctuation
            {
                "scope": ["punctuation", "punctuation.definition",
                           "punctuation.separator", "punctuation.terminator",
                           "meta.brace"],
                "settings": {"foreground": t["subtle"]}
            },
            {
                "scope": ["punctuation.definition.string"],
                "settings": {"foreground": a["green"]}
            },

            # Labels
            {
                "scope": ["entity.name.label"],
                "settings": {"foreground": a["teal"]}
            },

            # Directives / preprocessor
            {
                "scope": ["keyword.control.directive", "keyword.preprocessor",
                           "meta.preprocessor"],
                "settings": {"foreground": a["purple"]}
            },

            # Markup (Markdown)
            {
                "scope": ["markup.heading", "entity.name.section"],
                "settings": {"foreground": a["yellow"], "fontStyle": "bold"}
            },
            {
                "scope": ["markup.bold"],
                "settings": {"foreground": t["text"], "fontStyle": "bold"}
            },
            {
                "scope": ["markup.italic"],
                "settings": {"foreground": t["text"], "fontStyle": "italic"}
            },
            {
                "scope": ["markup.strikethrough"],
                "settings": {"foreground": t["muted"], "fontStyle": "strikethrough"}
            },
            {
                "scope": ["markup.inline.raw", "markup.fenced_code"],
                "settings": {"foreground": a["purple"]}
            },
            {
                "scope": ["markup.list"],
                "settings": {"foreground": a["teal"]}
            },
            {
                "scope": ["markup.quote"],
                "settings": {"foreground": t["muted_bright"], "fontStyle": "italic"}
            },
            {
                "scope": ["markup.inserted"],
                "settings": {"foreground": a["green"]}
            },
            {
                "scope": ["markup.deleted"],
                "settings": {"foreground": a["red"]}
            },
            {
                "scope": ["markup.changed"],
                "settings": {"foreground": a["orange"]}
            },

            # JSON keys
            {
                "scope": ["support.type.property-name.json"],
                "settings": {"foreground": a["blue"]}
            },

            # CSS
            {
                "scope": ["support.type.property-name.css"],
                "settings": {"foreground": a["blue"]}
            },
            {
                "scope": ["entity.other.attribute-name.class.css",
                           "entity.other.attribute-name.id.css"],
                "settings": {"foreground": a["yellow"]}
            },

            # TOML/YAML keys
            {
                "scope": ["keyword.key.toml", "entity.name.tag.yaml"],
                "settings": {"foreground": a["blue"]}
            },
        ],

        # ─── Semantic token colors ──────────────────────────────────────
        "semanticTokenColors": {
            "type":                a["yellow"],
            "type.declaration":    a["yellow"],
            "class":               a["yellow"],
            "class.declaration":   a["yellow"],
            "struct":              a["yellow"],
            "enum":                a["yellow"],
            "enumMember":          a["purple"],
            "interface":           a["yellow"],
            "typeParameter":       a["purple"],
            "namespace":           a["yellow"],
            "function":            a["blue"],
            "function.declaration": a["blue"],
            "method":              a["teal"],
            "method.declaration":  a["teal"],
            "macro":               a["purple"],
            "variable":            t["fg"],
            "variable.readonly":   t["fg"],
            "parameter":           t["text"],
            "property":            a["member"],
            "property.readonly":   a["member"],
            "keyword":             a["indigo"],
            "comment":             t["muted"],
            "string":              a["green"],
            "number":              a["purple"],
            "operator":            t["operator"],
            "decorator":           a["orange"],
            "builtinType":         a["yellow"],
            "selfKeyword":         a["red"],
        },
    }

    return json.dumps(theme, indent=2) + "\n"


def vscode_package_json(palettes):
    """Generate a VS Code extension package.json listing all themes."""
    themes = []
    for palette in palettes:
        name = palette["name"]
        for vkey in palette["variants"]:
            v = palette["variants"][vkey]
            if vkey == "balanced":
                fname = name
            else:
                fname = f"{name}-{vkey}"
            themes.append({
                "label": v["label"],
                "uiTheme": "vs-dark",
                "path": f"./themes/{fname}.json"
            })

    pkg = {
        "name": "helix-dark-themes",
        "displayName": "Glyph / Brume / Lull / Grove Dark Themes",
        "description": "Four dark theme families with cool, balanced, and warm "
                       "variants. WCAG AA contrast, semantic consistency.",
        "version": "0.0.1",
        "publisher": "alex",
        "engines": {"vscode": "^1.60.0"},
        "categories": ["Themes"],
        "contributes": {"themes": themes}
    }
    return json.dumps(pkg, indent=2) + "\n"


# ═══════════════════════════════════════════════════════════════════════════════
#  SVG PREVIEW GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

def preview_svg(palette, variant_key):
    """Generate an SVG preview of a Helix editor window with Go syntax."""
    t = palette["text"]
    a = palette["accents"]
    v = palette["variants"][variant_key]

    # Merge into single lookup
    p = {**v, **t, **a}

    LINE_H = 20
    TITLE_H = 36
    STATUS_H = 28
    PAD = 10
    FONT = "'SFMono-Regular',Consolas,'Liberation Mono',Menlo,Courier,monospace"
    FS = 13

    clip_id = f'{palette["name"]}{variant_key}'.replace("-", "")

    # Token format: (text, palette_key) or (text, palette_key, flags)
    # flags: "b"=bold, "i"=italic
    L = [
        [("package", "indigo"), (" main", "text")],
        [],
        [("import", "indigo", "i"), (' "fmt"', "green")],
        [],
        [("// Server handles HTTP requests", "muted", "i")],
        [("type", "indigo"), (" Server", "yellow", "b"), (" struct", "indigo"), (" {", "subtle")],
        [("    Port", "member"), (" int", "yellow")],
        [("    Host", "member"), (" string", "yellow")],
        [("}", "subtle")],
        [],
        [("func", "indigo"), (" New", "blue"), ("(", "subtle"),
         ("port", "text", "i"), (" int", "yellow"), (")", "subtle"),
         (" *", "operator"), ("Server", "yellow", "b"), (" {", "subtle")],
        [("    return", "indigo", "b"), (" &", "operator"),
         ("Server", "yellow", "b"), ("{", "subtle"), ("Port", "member"),
         (":", "subtle"), (" port", "text"), ("}", "subtle")],
        [("}", "subtle")],
        [],
        [("func", "indigo"), (" (", "subtle"), ("s", "text", "i"),
         (" *", "operator"), ("Server", "yellow", "b"), (")", "subtle"),
         (" Start", "teal"), ("()", "subtle"),
         (" error", "yellow"), (" {", "subtle")],
        [("    if", "indigo", "i"), (" s", "text"), (".", "subtle"),
         ("Port", "member"), (" <", "operator"), (" 1", "purple"),
         (" {", "subtle")],
        [("        return", "indigo", "b"), (" fmt", "yellow", "i"),
         (".", "subtle"), ("Errorf", "teal"), ("(", "subtle"),
         ('"invalid port"', "green"), (")", "subtle")],
        [("    }", "subtle")],
        [("    s", "text"), (".", "subtle"), ("Host", "member"),
         (" =", "operator"), (' "localhost"', "green")],
        [("    fmt", "yellow", "i"), (".", "subtle"),
         ("Println", "teal"), ("(", "subtle"),
         ('"ready on"', "green"), (",", "subtle"), (" s", "text"),
         (".", "subtle"), ("Port", "member"), (")", "subtle")],
        [("    return", "indigo", "b"), (" nil", "purple", "b")],
        [("}", "subtle")],
    ]

    n = len(L)
    h = TITLE_H + PAD + n * LINE_H + PAD + STATUS_H
    w = 620
    cursor = 15

    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    o = []
    ap = o.append
    ap(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"'
       f' width="{w}" height="{h}">')
    ap(f'<defs><clipPath id="{clip_id}">'
       f'<rect width="{w}" height="{h}" rx="8"/></clipPath></defs>')
    ap(f'<g clip-path="url(#{clip_id})">')
    ap(f'<rect width="{w}" height="{h}" fill="{p["bg"]}"/>')

    # Title bar
    ap(f'<rect width="{w}" height="{TITLE_H}" fill="{p["bg_dark"]}"/>')
    for cx, color in [(18, "red"), (34, "orange"), (50, "green")]:
        ap(f'<circle cx="{cx}" cy="18" r="5.5" fill="{p[color]}" opacity="0.7"/>')
    label = v["label"].lower()
    ap(f'<text x="{w//2}" y="22" font-family="{FONT}" font-size="11"'
       f' fill="{p["muted"]}" text-anchor="middle">'
       f'main.go — {label}</text>')

    # Cursorline
    cy = TITLE_H + PAD + (cursor - 1) * LINE_H
    ap(f'<rect y="{cy}" width="{w}" height="{LINE_H}"'
       f' fill="{p["cursorline"]}"/>')

    # Code lines
    for i, toks in enumerate(L):
        ln = i + 1
        y = TITLE_H + PAD + i * LINE_H + 14
        lc = p["orange"] if ln == cursor else p["linenr"]
        lb = ' font-weight="bold"' if ln == cursor else ''
        ap(f'<text x="40" y="{y}" font-family="{FONT}" font-size="{FS}"'
           f' fill="{lc}" text-anchor="end"{lb}>{ln}</text>')
        if not toks:
            continue
        spans = []
        for tok in toks:
            txt, k = tok[0], tok[1]
            fl = tok[2] if len(tok) > 2 else ""
            at = f'fill="{p[k]}"'
            if "b" in fl:
                at += ' font-weight="bold"'
            if "i" in fl:
                at += ' font-style="italic"'
            spans.append(f'<tspan {at}>{esc(txt)}</tspan>')
        ap(f'<text x="52" y="{y}" font-family="{FONT}"'
           f' font-size="{FS}">{"".join(spans)}</text>')

    # Status bar
    sy = TITLE_H + PAD + n * LINE_H + PAD
    ap(f'<rect y="{sy}" width="{w}" height="{STATUS_H}"'
       f' fill="{p["surface0"]}"/>')
    ap(f'<rect y="{sy}" width="52" height="{STATUS_H}"'
       f' fill="{p["yellow"]}"/>')
    ap(f'<text x="26" y="{sy+18}" font-family="{FONT}" font-size="{FS}"'
       f' font-weight="bold" fill="{p["bg_dark"]}"'
       f' text-anchor="middle">NOR</text>')
    ap(f'<text x="62" y="{sy+18}" font-family="{FONT}" font-size="{FS}"'
       f' fill="{p["text"]}">main.go</text>')
    ap(f'<text x="{w-14}" y="{sy+18}" font-family="{FONT}"'
       f' font-size="{FS}" fill="{p["muted"]}"'
       f' text-anchor="end">15:1</text>')

    # Border
    ap(f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}"'
       f' fill="none" stroke="{p["surface2"]}" stroke-width="1" rx="8"/>')
    ap('</g>')
    ap('</svg>')
    return '\n'.join(o)


# ═══════════════════════════════════════════════════════════════════════════════
#  REPORT GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

def generate_report(palettes):
    """Generate a full validation and analysis report."""
    lines = ["=" * 72, "  THEME VALIDATION REPORT", "=" * 72, ""]
    total_pass = 0
    total_fail = 0

    for palette in palettes:
        name = palette["label"]
        lines.append(f"\n{'─' * 72}")
        lines.append(f"  {name}: {palette['tagline']}")
        lines.append(f"{'─' * 72}\n")

        passes, failures = validate_palette(palette)
        total_pass += len(passes)
        total_fail += len(failures)

        if failures:
            lines.append(f"  ✗ {len(failures)} FAILURES:")
            for f in failures:
                lines.append(f"    {f}")
            lines.append("")

        lines.append(f"  ✓ {len(passes)} checks passed")
        if not failures:
            lines.append(f"  ★ ALL CHECKS PASSED")

        # Accent hue summary
        lines.append(f"\n  Accent hue distribution:")
        accents = palette["accents"]
        for key in ["red", "orange", "yellow", "green", "teal",
                     "blue", "indigo", "purple", "member"]:
            h = hsl_hue(accents[key])
            l = hsl_lightness(accents[key])
            cr = contrast(accents[key], palette["variants"]["balanced"]["bg"])
            br = blue_ratio(accents[key])
            lines.append(f"    {key:8s} {accents[key]}  H={h:5.1f}°  L={l:4.1f}  "
                          f"CR={cr:4.1f}:1  blue={br:.3f}")

        # Blue light analysis
        lines.append(f"\n  Blue light analysis:")
        for key in ["fg", "text", "muted"]:
            br = blue_ratio(palette["text"][key])
            label = "WARM" if br < 0.33 else "NEUTRAL" if br < 0.34 else "COOL"
            lines.append(f"    {key:13s} {palette['text'][key]}  blue={br:.3f}  [{label}]")

        for vk, vv in palette["variants"].items():
            br = blue_ratio(vv["bg"])
            label = "WARM" if br < 0.33 else "NEUTRAL" if br < 0.34 else "COOL"
            lines.append(f"    bg({vk:8s}) {vv['bg']}  blue={br:.3f}  [{label}]")

    lines.append(f"\n{'=' * 72}")
    lines.append(f"  TOTALS: {total_pass} passed, {total_fail} failed")
    lines.append(f"{'=' * 72}\n")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    palettes = load_palettes()

    if not palettes:
        print("No palette files found in palettes/. Nothing to generate.")
        sys.exit(1)

    helix_dir = os.path.join(SCRIPT_DIR, "helix")
    preview_dir = os.path.join(SCRIPT_DIR, "previews")
    wezterm_dir = os.path.join(SCRIPT_DIR, "wezterm")
    vscode_dir = os.path.join(SCRIPT_DIR, "vscode")
    vscode_themes_dir = os.path.join(vscode_dir, "themes")
    os.makedirs(helix_dir, exist_ok=True)
    os.makedirs(preview_dir, exist_ok=True)
    os.makedirs(wezterm_dir, exist_ok=True)
    os.makedirs(vscode_themes_dir, exist_ok=True)

    for palette in palettes:
        name = palette["name"]
        for vkey in palette["variants"]:
            # File naming: balanced uses just the name, others get suffix
            if vkey == "balanced":
                fname = name
            else:
                fname = f"{name}-{vkey}"

            # Helix theme
            toml_path = os.path.join(helix_dir, f"{fname}.toml")
            with open(toml_path, "w") as f:
                f.write(helix_theme(palette, vkey))

            # SVG preview
            svg_path = os.path.join(preview_dir, f"{fname}.svg")
            with open(svg_path, "w") as f:
                f.write(preview_svg(palette, vkey))

            # WezTerm color scheme
            wez_path = os.path.join(wezterm_dir, f"{fname}.toml")
            with open(wez_path, "w") as f:
                f.write(wezterm_theme(palette, vkey))

            # VS Code color theme
            vsc_path = os.path.join(vscode_themes_dir, f"{fname}.json")
            with open(vsc_path, "w") as f:
                f.write(vscode_theme(palette, vkey))

            print(f"  ✓ {palette['variants'][vkey]['label']}: helix + preview + wezterm + vscode")

    # Validation report
    report = generate_report(palettes)
    report_path = os.path.join(SCRIPT_DIR, "report.txt")
    with open(report_path, "w") as f:
        f.write(report)
    print(f"\n  ✓ report.txt")

    # VS Code extension manifest
    pkg_path = os.path.join(vscode_dir, "package.json")
    with open(pkg_path, "w") as f:
        f.write(vscode_package_json(palettes))
    print(f"  ✓ vscode/package.json")

    # Print report summary
    for palette in palettes:
        _, failures = validate_palette(palette)
        status = "★ ALL PASS" if not failures else f"✗ {len(failures)} FAILURES"
        print(f"  {palette['label']}: {status}")

    print(f"\nAll files generated in {SCRIPT_DIR}/")
