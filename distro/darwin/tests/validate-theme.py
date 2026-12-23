#!/usr/bin/env python3
"""Validate CitronOS's bootstrap theme against PureDarwin's published theme contract."""

from __future__ import annotations

import math
import plistlib
import sys
from pathlib import Path
from typing import Any

THEME_FILE = Path(__file__).resolve().parents[1] / "theme" / "Default.theme" / "Info.plist"

ROOT_KEYS = {
    "metrics", "colors", "fonts",
    "systemMenuBarBackground", "dockBackground", "effects",
}

METRIC_KEYS = {
    "windowTitleBarHeight", "windowCornerRadius",
    "sheetCornerRadius", "sheetCentred", "windowControlDiameter",
    "windowControlSpacing", "windowControlInset", "windowControlInsetUnified",
    "windowControlInsetCompact", "windowUnifiedTitleX", "windowCompactTitleX",
    "windowTitleFontSize", "windowOpacity", "inactiveWindowAlpha", "windowBlur",
    "toolbarExpandedHeight", "toolbarExpandedLabelHeight",
    "toolbarPreferenceHeight", "separatorWidth", "pushButtonCornerRadius",
    "defaultButtonPulsePeriod", "controlScale", "fontScale", "menuRowHeight",
    "progressBarHeight", "colorWellInset", "legacyScrollers", "scrollerWidth",
    "filePanelWidth", "filePanelHeight", "filePanelCompactWidth",
    "filePanelSidebarWidth", "filePanelSidebarRowHeight",
    "filePanelToolbarHeight", "filePanelBottomBarHeight",
    "filePanelColumnWidth", "filePanelColumnRowHeight", "filePanelListRowHeight",
}

COLOR_KEYS = {
    "titleBar", "titleText", "titleTextInactive", "separator", "sheetBorder",
    "accent", "accentInactive", "sidebarBackground", "boxTitle",
    "datePickerSelection", "desktopLabel", "toolTipBackground", "toolTipText",
    "windowBackgroundColor", "controlBackgroundColor", "textBackgroundColor",
    "textColor", "labelColor", "secondaryLabelColor", "controlTextColor",
    "selectedTextBackgroundColor", "separatorColor", "gridColor", "linkColor",
    "systemBlueColor",
}

FONT_KEYS = {"system", "systemBold", "menu", "boxTitle"}
TOP_LEVEL_PARTS = {"systemMenuBarBackground", "dockBackground"}
PART_FIELDS = {"type", "color", "border", "radius"}
EFFECT_PARTS = {
    "systemMenuBarItemSelected", "menuBarPanel", "menuBarPanelSelection",
    "dockIndicator", "dockLabel", "finderToolbar", "sidebarSelection",
    "tableSelection", "pushButton", "pushButton.pressed", "pushButton.default",
    "pushButton.default.pulse",
}
EFFECT_FIELDS = {
    "fill", "gradient", "radius", "border", "shadow", "innerShadow", "glow",
    "opacity", "blend", "insets", "glyph", "transition", "textShadow",
    "height", "padding", "fontSize",
}
BLEND_MODES = {
    "multiply", "screen", "overlay", "darken", "lighten", "plusLighter",
    "softLight", "hardLight",
}
TRANSITION_CURVES = {"linear", "easeIn", "easeOut", "easeInOut"}


def fail(message: str) -> None:
    raise SystemExit(f"theme contract error: {message}")


def only_known_keys(value: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        fail(f"undocumented {label} key(s): {', '.join(unknown)}")


def finite_number(value: Any, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        fail(f"{label} must be numeric")
    if not math.isfinite(float(value)):
        fail(f"{label} must be finite")


def color_value(value: Any, label: str) -> None:
    if isinstance(value, dict):
        only_known_keys(value, {"light", "dark"}, label)
        if not value:
            fail(f"{label} appearance dictionary is empty")
        for appearance, item in value.items():
            color_value(item, f"{label}.{appearance}")
        return
    if not isinstance(value, str):
        fail(f"{label} must be a color string or light/dark dictionary")
    if value.startswith("@"):
        if value != "@accent":
            fail(f"{label} uses an unknown theme color reference: {value}")
        return
    try:
        channels = [float(part) for part in value.split()]
    except ValueError:
        fail(f"{label} is not a space-separated color: {value!r}")
    if len(channels) not in (3, 4) or any(
        not math.isfinite(channel) or channel < 0 or channel > 1
        for channel in channels
    ):
        fail(f"{label} must contain 3 or 4 channels from 0 to 1")


def validate_part(name: str, part: Any) -> None:
    if not isinstance(part, dict):
        fail(f"{name} must be a dictionary")
    only_known_keys(part, PART_FIELDS, name)
    if part.get("type") not in {"fill", "gradient", "image", "style"}:
        fail(f"{name}.type is not a documented part type")
    if "color" in part:
        color_value(part["color"], f"{name}.color")
    if "border" in part:
        color_value(part["border"], f"{name}.border")
    if "radius" in part:
        finite_number(part["radius"], f"{name}.radius")


def validate_shadow(name: str, shadow: Any) -> None:
    if not isinstance(shadow, dict):
        fail(f"{name} must be a dictionary")
    only_known_keys(shadow, {"color", "blur", "offset"}, name)
    if "color" in shadow:
        color_value(shadow["color"], f"{name}.color")
    if "blur" in shadow:
        finite_number(shadow["blur"], f"{name}.blur")
        if shadow["blur"] < 0:
            fail(f"{name}.blur must not be negative")
    if "offset" in shadow:
        offset = shadow["offset"]
        if not isinstance(offset, list) or len(offset) != 2:
            fail(f"{name}.offset must contain two numbers")
        for index, item in enumerate(offset):
            finite_number(item, f"{name}.offset[{index}]")


def validate_gradient(name: str, gradient: Any) -> None:
    if not isinstance(gradient, dict):
        fail(f"{name} must be a dictionary")
    only_known_keys(gradient, {"colors", "locations", "angle"}, name)
    colors = gradient.get("colors")
    if not isinstance(colors, list) or not 2 <= len(colors) <= 16:
        fail(f"{name}.colors must contain 2 to 16 colors")
    for index, item in enumerate(colors):
        color_value(item, f"{name}.colors[{index}]")
    if "locations" in gradient:
        locations = gradient["locations"]
        if not isinstance(locations, list) or len(locations) != len(colors):
            fail(f"{name}.locations must match the number of colors")
        previous = -1.0
        for index, item in enumerate(locations):
            finite_number(item, f"{name}.locations[{index}]")
            if not 0 <= item <= 1 or item < previous:
                fail(f"{name}.locations must be ordered values from 0 to 1")
            previous = float(item)
    if "angle" in gradient:
        finite_number(gradient["angle"], f"{name}.angle")


def validate_effect(name: str, effect: Any) -> None:
    if not isinstance(effect, dict):
        fail(f"effects.{name} must be a dictionary")
    only_known_keys(effect, EFFECT_FIELDS, f"effects.{name}")
    if "fill" in effect:
        color_value(effect["fill"], f"effects.{name}.fill")
    if "gradient" in effect:
        validate_gradient(f"effects.{name}.gradient", effect["gradient"])
    if "radius" in effect:
        finite_number(effect["radius"], f"effects.{name}.radius")
    if "opacity" in effect:
        finite_number(effect["opacity"], f"effects.{name}.opacity")
        if not 0 <= effect["opacity"] <= 1:
            fail(f"effects.{name}.opacity must be from 0 to 1")
    if "border" in effect:
        border = effect["border"]
        if not isinstance(border, dict):
            fail(f"effects.{name}.border must be a dictionary")
        only_known_keys(border, {"color", "width"}, f"effects.{name}.border")
        if "color" in border:
            color_value(border["color"], f"effects.{name}.border.color")
        if "width" in border:
            finite_number(border["width"], f"effects.{name}.border.width")
    for shadow_key in ("shadow", "innerShadow", "textShadow"):
        if shadow_key in effect:
            validate_shadow(f"effects.{name}.{shadow_key}", effect[shadow_key])
    if "glow" in effect:
        glow = effect["glow"]
        if not isinstance(glow, dict):
            fail(f"effects.{name}.glow must be a dictionary")
        only_known_keys(glow, {"color", "blur"}, f"effects.{name}.glow")
        if "color" in glow:
            color_value(glow["color"], f"effects.{name}.glow.color")
        if "blur" in glow:
            finite_number(glow["blur"], f"effects.{name}.glow.blur")
            if glow["blur"] < 0:
                fail(f"effects.{name}.glow.blur must not be negative")
    if "insets" in effect:
        insets = effect["insets"]
        if not isinstance(insets, list) or len(insets) != 4:
            fail(f"effects.{name}.insets must contain four numbers")
        for index, item in enumerate(insets):
            finite_number(item, f"effects.{name}.insets[{index}]")
    if "glyph" in effect:
        glyph = effect["glyph"]
        if not isinstance(glyph, dict):
            fail(f"effects.{name}.glyph must be a dictionary")
        only_known_keys(glyph, {"name", "color", "width", "scale"}, f"effects.{name}.glyph")
        glyph_names = {"check", "dash", "minimize", "dot", "circle", "chevronUp",
                       "chevronDown", "chevronLeft", "chevronRight", "arrowsUpDown",
                       "close", "zoom", "question"}
        if "name" in glyph and glyph["name"] not in glyph_names:
            fail(f"effects.{name}.glyph.name is not documented")
        if "color" in glyph:
            color_value(glyph["color"], f"effects.{name}.glyph.color")
        for numeric_key in ("width", "scale"):
            if numeric_key in glyph:
                finite_number(glyph[numeric_key], f"effects.{name}.glyph.{numeric_key}")
    for numeric_key in ("height", "padding", "fontSize"):
        if numeric_key in effect:
            finite_number(effect[numeric_key], f"effects.{name}.{numeric_key}")
            if effect[numeric_key] < 0:
                fail(f"effects.{name}.{numeric_key} must not be negative")
    if "transition" in effect:
        transition = effect["transition"]
        if not isinstance(transition, dict):
            fail(f"effects.{name}.transition must be a dictionary")
        only_known_keys(transition, {"duration", "curve"}, f"effects.{name}.transition")
        if "duration" in transition:
            finite_number(transition["duration"], f"effects.{name}.transition.duration")
        if transition.get("curve") not in TRANSITION_CURVES:
            fail(f"effects.{name}.transition.curve is not documented")
    if "blend" in effect and effect["blend"] not in BLEND_MODES:
        fail(f"effects.{name}.blend is not a documented blend mode")


def main() -> None:
    try:
        with THEME_FILE.open("rb") as stream:
            theme = plistlib.load(stream)
    except (OSError, plistlib.InvalidFileException) as error:
        fail(f"cannot parse {THEME_FILE}: {error}")

    if not isinstance(theme, dict):
        fail("root plist value must be a dictionary")
    only_known_keys(theme, ROOT_KEYS, "root")
    for required in ("metrics", "colors", "fonts", "effects"):
        if required not in theme:
            fail(f"required dictionary {required!r} is missing")

    metrics = theme["metrics"]
    if not isinstance(metrics, dict):
        fail("metrics must be a dictionary")
    only_known_keys(metrics, METRIC_KEYS, "metrics")
    for key, value in metrics.items():
        finite_number(value, f"metrics.{key}")

    colors = theme["colors"]
    if not isinstance(colors, dict):
        fail("colors must be a dictionary")
    only_known_keys(colors, COLOR_KEYS, "colors")
    for key, value in colors.items():
        color_value(value, f"colors.{key}")

    fonts = theme["fonts"]
    if not isinstance(fonts, dict):
        fail("fonts must be a dictionary")
    only_known_keys(fonts, FONT_KEYS, "fonts")
    for key, value in fonts.items():
        if not isinstance(value, str) or not value.strip():
            fail(f"fonts.{key} must be a non-empty PostScript font name")

    for part_name in TOP_LEVEL_PARTS:
        if part_name in theme:
            validate_part(part_name, theme[part_name])

    effects = theme["effects"]
    if not isinstance(effects, dict):
        fail("effects must be a dictionary")
    only_known_keys(effects, EFFECT_PARTS, "effects")
    for name, effect in effects.items():
        validate_effect(name, effect)

    print(f"OK: {THEME_FILE.relative_to(Path.cwd()) if THEME_FILE.is_relative_to(Path.cwd()) else THEME_FILE}")


if __name__ == "__main__":
    main()
