# Dark Themes

Four dark color themes for [Helix](https://helix-editor.com/), [VS Code](https://code.visualstudio.com/), and [WezTerm](https://wezterm.org/), each with three background temperature variants (cool / balanced / warm). Every accent passes WCAG AA 4.5:1 contrast on both `bg` and `surface0`, and hue pairs maintain minimum 25 degree separation. All 412 automated checks pass.

## Themes

### Glyph

Neutral precision — the reference dark theme. True achromatic text with a subtle cool tint, perfectly balanced backgrounds.

| Glyph Steel (cool) | Glyph (balanced) | Glyph Sand (warm) |
|---|---|---|
| ![Glyph Steel](previews/glyph-cool.svg) | ![Glyph](previews/glyph.svg) | ![Glyph Sand](previews/glyph-warm.svg) |

### Brume

Cool atmosphere — morning mist clarity. Steel-blue text, ocean-tinted backgrounds.

| Brume Deep (cool) | Brume (balanced) | Brume Haze (warm) |
|---|---|---|
| ![Brume Deep](previews/brume-cool.svg) | ![Brume](previews/brume.svg) | ![Brume Haze](previews/brume-warm.svg) |

### Lull

Warm comfort for extended night sessions. Cream text, amber-shifted backgrounds, minimal blue light.

| Lull Frost (cool) | Lull (balanced) | Lull Ember (warm) |
|---|---|---|
| ![Lull Frost](previews/lull-cool.svg) | ![Lull](previews/lull.svg) | ![Lull Ember](previews/lull-warm.svg) |

### Grove

Forest floor warmth — olive undertone, quiet intensity. Warm-cream text on olive-green backgrounds, earthy accents.

| Grove Stone (cool) | Grove (balanced) | Grove Loam (warm) |
|---|---|---|
| ![Grove Stone](previews/grove-cool.svg) | ![Grove](previews/grove.svg) | ![Grove Loam](previews/grove-warm.svg) |

## Design Principles

**Semantic color mapping** — consistent across all four families:

| Role | Color | Scope |
|---|---|---|
| Yellow | Types, constructors | `type`, `constructor`, `namespace` |
| Green | Strings | `string` |
| Blue | Functions | `function` |
| Teal | Methods, special strings | `function.method`, `string.special` |
| Indigo | Keywords | `keyword` |
| Purple | Constants, macros | `constant`, `function.macro` |
| Red | Errors, tags, regex | `error`, `tag`, `string.regexp` |
| Orange | Warnings, attributes | `warning`, `special`, `attribute` |
| Member | Struct fields | `variable.other.member` |

**Accessibility guarantees:**

- All accents meet WCAG AA (4.5:1) on both editor background and popup surfaces
- Minimum 25 degree hue separation between all accent pairs
- Color vision deficiency tested — teal/green have distinct luminance ratios
- Blue light analysis documented per theme (see `report.txt`)

## Install

### VS Code

Open the `vscode/` directory as an extension:

```sh
# Development / preview
code --extensionDevelopmentPath=./vscode

# Or symlink into your extensions directory
ln -s "$(pwd)/vscode" ~/.vscode/extensions/helix-dark-themes
```

Then open the command palette and select **Preferences: Color Theme**.

Available themes: `Brume`, `Brume Deep`, `Brume Haze`, `Glyph`, `Glyph Steel`, `Glyph Sand`, `Grove`, `Grove Stone`, `Grove Loam`, `Lull`, `Lull Frost`, `Lull Ember`

### Helix

Copy theme files to the Helix runtime themes directory:

```sh
# Copy all 12 themes
cp helix/*.toml ~/.config/helix/themes/

# Or pick specific ones
cp helix/grove.toml ~/.config/helix/themes/
```

Set in `~/.config/helix/config.toml`:

```toml
theme = "grove"
```

Available theme names: `brume`, `brume-cool`, `brume-warm`, `glyph`, `glyph-cool`, `glyph-warm`, `grove`, `grove-cool`, `grove-warm`, `lull`, `lull-cool`, `lull-warm`

### WezTerm

Copy color scheme files to the WezTerm colors directory:

```sh
# Copy all 12 schemes
cp wezterm/*.toml ~/.config/wezterm/colors/

# Or pick specific ones
cp wezterm/grove.toml ~/.config/wezterm/colors/
```

Set in your WezTerm config:

```lua
config.color_scheme = "Grove"
```

Available scheme names match the Helix theme names (title-cased in WezTerm): `Brume`, `Brume Deep`, `Brume Haze`, `Glyph`, `Glyph Steel`, `Glyph Sand`, `Grove`, `Grove Stone`, `Grove Loam`, `Lull`, `Lull Frost`, `Lull Ember`

## Project Structure

```
palettes/               JSON palette definitions (source of truth)
  brume.json
  glyph.json
  grove.json
  lull.json
generate.py             Generates all output from palettes
helix/                  Helix editor themes (.toml)
wezterm/                WezTerm color schemes (.toml)
vscode/                 VS Code extension
  package.json            Extension manifest
  themes/                 Color themes (.json)
previews/               SVG preview images
report.txt              Contrast & accessibility validation report
```

## Regenerate

All themes are generated from JSON palette definitions in `palettes/`:

```sh
python3 generate.py
```

This produces Helix themes, WezTerm color schemes, VS Code color themes (with extension manifest), SVG previews, and a validation report. No dependencies beyond Python 3.

## Which one?

- **Night owl?** Start with **Lull** — warm cream text, lowest blue light
- **All-day coder?** Start with **Glyph** — neutral reference, zero color bias
- **Bright environment?** Start with **Brume** — cool contrast cuts through ambient light
- **Forest vibes?** Start with **Grove** — olive warmth, earthy and restful

Within each family, pick the background variant that matches your preference:
- **Cool** — slightly blue-shifted, higher perceived contrast
- **Balanced** — the default, goldilocks zone
- **Warm** — slightly amber-shifted, gentler on the eyes

## Validation

```
412 passed, 0 failed
```

Full report in `report.txt`.
