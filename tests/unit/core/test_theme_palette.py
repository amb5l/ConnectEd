import pytest

from pathlib import Path

from PyQt6.QtGui import QColor

from ConnectEd.core.settings import loadFactorySettings
from ConnectEd.core.themes   import BUILTIN_THEMES, loadBase, loadTheme, \
                                    mergeTheme, resolvePresets


def _writeTheme(path : Path, text : str) -> None:
    path.write_text(text, encoding="utf-8")


_MINIMAL_PALETTE = """
palette:
  black   : '#000000'
  mid_grey : '#808080'
"""

_MINIMAL_PRESETS = """
  Background           : black
  Origin               : '#FFFFFF'
  Sheet                : '#FFFFFF'
  Border               : mid_grey
  Grid                 : '#404040'
  FreeNodeUnconnected  : '#FFFF00'
  FreeNodeConnected    : '#FFFF00'
  FreeNodeJunction     : '#FF0000'
  FreeNodeNoConnect    : '#FF0000'
  FixedNodeUnconnected : '#FFFF00'
  FixedNodeConnected   : '#FFFF00'
  FixedNodeJunction    : '#FF0000'
  FixedNodeNoConnect   : '#FF0000'
  SegmentUnresolved    : '#004000'
  SegmentScalar        : '#004000'
  SegmentVector        : '#004000'
  SegmentPreview1      : '#C000C0'
  SegmentPreview2      : '#800080'
  TapUnresolved        : '#404000'
  TapScalar            : '#004000'
  TapVector            : '#004000'
  NetLabel             : '#004040'
  PortPinWire          : '#808080'
  PortPinBus           : '#808080'
  PortArrowLine        : '#808080'
  PortArrowFill        : '#808000'
  PortName             : '#808000'
  PortComment          : '#808000'
  GateLine             : '#808080'
  GateFill             : '#404040'
  GatePinWire          : '#808080'
  GatePinBus           : '#808080'
  GatePinArrowLine     : '#808000'
  GatePinArrowFill     : '#808000'
  BlockLine            : '#808080'
  BlockFill            : '#404040'
  BlockReference       : '#008080'
  BlockName            : '#008080'
  BlockPinWire         : '#808080'
  BlockPinBus          : '#808080'
  BlockPinArrowLine    : '#808000'
  BlockPinArrowFill    : '#808000'
  BlockPinName         : '#808000'
  BlockPinComment      : '#808000'
  SymbolBodyLine       : '#808080'
  SymbolBodyFill       : '#404040'
  SymbolPinWire        : '#808080'
  SymbolPinBus         : '#808080'
  SymbolPinArrowLine   : '#808000'
  SymbolPinArrowFill   : '#808000'
  SymbolPinName        : '#808000'
  SymbolPinComment     : '#808000'
  Label                : '#800000'
  Line                 : '#C0C0C0'
  RectangleLine        : '#C0C0C0'
  RectangleFill        : '#C0C0C0'
  EllipseLine          : '#C0C0C0'
  EllipseFill          : '#C0C0C0'
  PolyVtx              : '#C0C0C0'
  PolylineLine         : '#C0C0C0'
  PolylineFill         : '#C0C0C0'
  Text                 : '#C0C0C0'
  SelectedLine         : '#FF00FF'
  SelectedFill         : '#FF00FF'
  SelectedText         : '#FF00FF'
  Grip                 : '#FF00FF'
  Rubber               : '#FFFF00'
  PropertyDeleted      : '#400000'
  PropertyChanged      : '#404000'
  PropertyAdded        : '#004000'
"""


def test_builtin_dark_theme_loads_with_palette() -> None:
    from ConnectEd.core.settings import _resourcePath

    tid, theme = loadTheme(_resourcePath("themes/dark.yaml"), "dark")
    assert tid == "dark"
    assert theme["background"] == QColor("#000000")


def test_builtin_light_mono_theme_loads_with_palette() -> None:
    from ConnectEd.core.settings import _resourcePath

    tid, theme = loadTheme(_resourcePath("themes/light_mono.yaml"), "light_mono")
    assert tid == "light_mono"
    assert theme["background"] == QColor("#000000")


def test_factory_settings_loads_both_paletted_themes() -> None:
    settings = loadFactorySettings()
    assert settings["themes"]["dark"]["background"] == QColor("#000000")
    assert settings["themes"]["light_mono"]["sheet"] == QColor("#A0A0A0")


def test_resolve_presets_palette_and_preset_refs() -> None:
    palette = {"black": "#000000", "accent": "#FF00FF"}
    presets = {
        "Background"  : "black",
        "SelectedLine": "accent",
        "Grip"        : "@SelectedLine",
    }
    resolved = resolvePresets(presets, palette, "test")
    assert resolved["Background"] == "#000000"
    assert resolved["Grip"] == "#FF00FF"


def test_load_theme_without_palette_still_works(tmp_path : Path) -> None:
    yaml_text = f"""meta:
  id           : test_plain
  display_name : Test
presets:
{_MINIMAL_PRESETS.replace("Background           : black", "Background           : '#000000'").replace("Border               : mid_grey", "Border               : '#808080'")}
background : '@Background'
"""
    path = tmp_path / "test_plain.yaml"
    _writeTheme(path, yaml_text)
    tid, theme = loadTheme(path)
    assert theme["background"] == QColor("#000000")


def test_unresolved_preset_reference_raises(tmp_path : Path) -> None:
    yaml_text = f"""meta:
  id           : test_cycle
  display_name : Test
{_MINIMAL_PALETTE}
presets:
{_MINIMAL_PRESETS.replace("PortPinBus           : '#808080'", "PortPinBus           : '@GateLine'").replace("GateLine             : '#808080'", "GateLine             : '@PortPinBus'")}
background : '@Background'
"""
    path = tmp_path / "test_cycle.yaml"
    _writeTheme(path, yaml_text)
    with pytest.raises(ValueError, match="unresolved preset references"):
        loadTheme(path)


def test_themes_repeat_nothing_from_the_base() -> None:
    """A setting is in base.yaml, and in a theme only if it differs there."""
    from ConnectEd.core.settings import _loadYaml, _resourcePath

    def repeated(theme : dict, base : dict, path : str = "") -> list[str]:
        found : list[str] = []
        for key, value in theme.items():
            if isinstance(value, dict):
                found += repeated(value, base[key], f"{path}/{key}")
            elif value == base[key]:
                found.append(f"{path}/{key}")
        return found

    for theme_id in BUILTIN_THEMES:
        doc = _loadYaml(_resourcePath(f"themes/{theme_id}.yaml"))
        for block in ("meta", "palette", "presets"):
            doc.pop(block)
        assert repeated(doc, loadBase()) == []


def test_theme_overrides_the_base() -> None:
    base   = {"a": {"x": 1, "y": 2}, "b": 3}
    merged = mergeTheme(base, {"a": {"y": 5}}, "test")
    assert merged == {"a": {"x": 1, "y": 5}, "b": 3}
    assert base   == {"a": {"x": 1, "y": 2}, "b": 3}


@pytest.mark.parametrize(("overrides", "message"), [
    ({"a": {"z": 1}}, "'a/z' is not in base.yaml"),
    ({"a": 1},        "'a' must be a mapping"),
    ({"b": {"x": 1}}, "'b' must be a value"),
])
def test_bad_override_raises(overrides : dict, message : str) -> None:
    with pytest.raises(ValueError, match=message):
        mergeTheme({"a": {"x": 1}, "b": 3}, overrides, "test")


def test_light_mono_draws_in_black() -> None:
    """Not in the yellow of its origin marker."""
    items = loadFactorySettings()["themes"]["light_mono"]["items"]
    black = QColor("#000000")
    assert items["Port"]["pin"]["wire"]["line"]["color"] == black
    assert items["Block"]["line"]["color"] == black
    for name in ("PortName", "BlockName", "BlockPinName", "Label", "Text"):
        assert items[name]["text"]["color"] == black
