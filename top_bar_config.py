"""Validated, opt-in top bar preferences. Importing performs no native operations."""

import copy
import math
import re
import unicodedata

from external_sensor import EXTERNAL_SLOTS, validate_bindings
from metrics import METRICS
from top_bar_layout import DISPLAY_STYLES
from top_bar_profiles import ICON_EFFECTS, paired_channels, validate_group_metrics

BAR_DESIGNS = ("classic", "capsule", "instrument")
MIN_ITEM_WIDTH = 40
MAX_ITEM_WIDTH = 1024


def valid_width(width):
    # Zero explicitly restores automatic sizing, even in a per-display override.
    return type(width) is int and (width == 0 or MIN_ITEM_WIDTH <= width <= MAX_ITEM_WIDTH)


APPEARANCE_DEFAULTS = dict(
    follow_global=True, skin="glass", glass_transparency=50.0, design="classic"
)


def top_bar_style(config):
    """Resolve bar-only coatings without mutating global/widget preferences."""
    style = {
        key: copy.deepcopy(config[key])
        for key in ("skin", "theme", "language", "opacity", "glass_transparency", "glass_curvature")
        if key in config
    }
    appearance = config.get("top_bar", {}).get("appearance", APPEARANCE_DEFAULTS)
    if not appearance.get("follow_global", True):
        style.update(skin=appearance["skin"], glass_transparency=appearance["glass_transparency"])
    # Bare text is useful on desktop cards, but a reserved menu bar needs a
    # readable material so the entire native band has a visible affordance.
    if style.get("skin") == "minimal":
        style["skin"] = "glass"
    # Visual grouping is independent of the material inheritance switch.
    style["bar_design"] = appearance.get("design", "classic")
    return style


def default_top_bar():
    return dict(
        enabled=False,
        ai_status=False,
        power_summary=False,
        monitor_mode="primary",
        screens=[],
        height=32,
        spacing=12,
        appearance=copy.deepcopy(APPEARANCE_DEFAULTS),
        items=[
            dict(
                id="b_" + metric,
                metric=metric,
                prefs={"sensor_bindings": {}, "placement": "right", "style": "label_value"},
            )
            for metric in (
                "cpu_usage",
                "gpu_usage",
                "ram_percent",
                "cpu_temp",
                "gpu_power",
                "battery_percent",
            )
        ],
    )


def _target(value):
    if (
        not isinstance(value, str)
        or len(value) > 200
        or any(unicodedata.category(char).startswith("C") for char in value)
    ):
        raise ValueError("不支持的设备或显示器")
    return value


def validate_top_bar(value):
    if not isinstance(value, dict) or set(value) - {
        "enabled", "ai_status", "power_summary", "motion_mode", "game_mode",
        "monitor_mode",
        "screens",
        "screen_layouts",
        "height",
        "spacing",
        "items",
        "appearance",
    }:
        raise ValueError("顶部栏设置不正确")
    out = default_top_bar()
    if "appearance" in value:
        appearance = value["appearance"]
        if not isinstance(appearance, dict) or set(appearance) - set(APPEARANCE_DEFAULTS):
            raise ValueError("顶部栏材质设置不正确")
        appearance = dict(APPEARANCE_DEFAULTS, **appearance)
        if type(appearance["follow_global"]) is not bool:
            raise ValueError("顶部栏材质开关不正确")
        if appearance["skin"] not in ("glass", "frost", "tint", "card", "graphite"):
            raise ValueError("不支持的顶部栏材质")
        if appearance["design"] not in BAR_DESIGNS:
            raise ValueError("不支持的顶部栏整体样式")
        level = appearance["glass_transparency"]
        if type(level) not in (int, float) or not 0 <= level <= 100 or not math.isfinite(level):
            raise ValueError("顶部栏透明度应为 0–100%")
        out["appearance"] = appearance
    for flag in ("enabled", "ai_status", "power_summary"):
        if flag in value:
            if type(value[flag]) is not bool:
                raise ValueError("顶部栏开关不正确")
            out[flag] = value[flag]
    # Absence preserves earlier profiles byte for byte when preferences are unchanged.
    if type(value.get("game_mode", False)) is not bool:
        raise ValueError("游戏模式开关不正确")
    if value.get("game_mode"):
        out["game_mode"] = True
    mode = value.get("motion_mode", "custom")
    if mode not in ("custom", "fan", "static"):
        raise ValueError("不支持的动效模式")
    if mode != "custom":
        out["motion_mode"] = mode
    if "monitor_mode" in value:
        if value["monitor_mode"] not in ("primary", "all", "selected"):
            raise ValueError("顶部栏显示器设置不正确")
        out["monitor_mode"] = value["monitor_mode"]
    if "height" in value:
        if type(value["height"]) is not int or value["height"] not in (28, 32, 40):
            raise ValueError("顶部栏高度不正确")
        out["height"] = value["height"]
    if "spacing" in value:
        spacing = value["spacing"]
        if type(spacing) not in (int, float) or not 4 <= spacing <= 24:
            raise ValueError("顶部栏间距应为 4–24 px")
        out["spacing"] = spacing
    if "screens" in value:
        screens = value["screens"]
        if not isinstance(screens, list) or len(screens) > 16:
            raise ValueError("顶部栏显示器设置不正确")
        out["screens"] = [_target(screen) for screen in screens]
        if any(not screen for screen in screens) or len(set(screens)) != len(screens):
            raise ValueError("顶部栏显示器设置不正确")
    if "items" not in value:
        return _with_layouts(out, value)
    items = value["items"]
    if not isinstance(items, list) or len(items) > 64:
        raise ValueError("顶部栏最多添加 64 项指标")
    out["items"], identifiers = [], set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"id", "metric", "prefs"}:
            raise ValueError("顶部栏指标设置不正确")
        identifier, metric, source = item["id"], item["metric"], item["prefs"]
        if (
            not isinstance(identifier, str)
            or not re.fullmatch(r"b_[a-z0-9_]{1,46}", identifier)
            or identifier in identifiers
        ):
            raise ValueError("顶部栏指标标识不正确")
        if not isinstance(metric, str) or metric not in METRICS or not isinstance(source, dict):
            raise ValueError("顶部栏指标设置不正确")
        identifiers.add(identifier)
        if source.get('style') in ('duplex', 'duplex_inline') and not paired_channels(metric):
            raise ValueError('该指标没有可配对的双向读数')
        prefs = {}
        for field, options in (
            ("precision", ("auto", "0", "1", "2")),
            ("temperature_unit", ("C", "F")),
            ("network_unit", ("MBps", "Mbps")),
            ("icon_effect", ICON_EFFECTS),
        ):
            if field in source:
                if source[field] not in options:
                    raise ValueError("不支持的顶部栏显示格式")
                prefs[field] = source[field]
        for field, minimum, maximum in (
            ("effect_intensity", 0.0, 1.0),
            ("effect_speed", 0.5, 2.0),
        ):
            if field in source:
                selected = source[field]
                if (type(selected) not in (int, float)
                        or not minimum <= selected <= maximum
                        or not math.isfinite(selected)):
                    raise ValueError("不支持的顶部栏动效参数")
                prefs[field] = float(selected)
        for field, options, default in (
            ("placement", ("left", "right"), "right"),
            ("style", DISPLAY_STYLES, "label_value"),
        ):
            selected = source.get(field, default)
            if selected not in options:
                raise ValueError("不支持的顶部栏显示样式")
            prefs[field] = selected
        if 'metrics' in source:
            prefs['metrics'] = validate_group_metrics(metric, source['metrics'])
            if len(prefs['metrics']) > 1:
                if prefs['style'] in ('duplex', 'duplex_inline'):
                    raise ValueError('组合指标不使用双向读数样式')
                if prefs['style'] in ('bar_value', 'ring_value') and any(
                    METRICS[key]['unit'] != '%' or METRICS[key]['maximum'] != 100
                    for key in prefs['metrics']
                ):
                    raise ValueError('组合中只有百分比指标可以使用此样式')
        for field in (
            "gpu_target",
            "network_target",
            "disk_target",
            "volume_target",
            "storage_target",
        ):
            if field in source:
                prefs[field] = _target(source[field])
        prefs["sensor_bindings"] = validate_bindings(source.get("sensor_bindings", {}))
        if metric in EXTERNAL_SLOTS:
            if set(prefs["sensor_bindings"]) != {metric}:
                raise ValueError("请先绑定外部传感器")
        elif prefs["sensor_bindings"]:
            raise ValueError("顶部栏指标与传感器绑定不一致")
        if "width_dip" in source:
            if not valid_width(source["width_dip"]):
                raise ValueError("顶部栏指标宽度无效")
            if source["width_dip"]:
                prefs["width_dip"] = source["width_dip"]
        if "paused_icons" in source:
            paused = source["paused_icons"]
            choices = set(prefs.get("metrics", [metric])) | {key for key, _ in paired_channels(metric)}
            if (not isinstance(paused, list) or not 1 <= len(paused) <= len(choices)
                    or any(type(key) is not str or key not in choices for key in paused)
                    or len(set(paused)) != len(paused)):
                raise ValueError("不支持的图标动效开关")
            prefs["paused_icons"] = sorted(paused)
        unknown = set(source) - set(prefs) - {"width_dip"}
        if unknown:
            raise ValueError("不支持的顶部栏指标设置")
        out["items"].append(dict(id=identifier, metric=metric, prefs=copy.deepcopy(prefs)))
    return _with_layouts(out, value)


def screen_defaults(config):
    bar = config["top_bar"]
    return dict(height=bar["height"], spacing=bar["spacing"],
                glass_transparency=top_bar_style(config).get("glass_transparency", 50),
                entries=[dict(id=row["id"], visible=True, placement=row["prefs"].get("placement", "right"))
                         for row in bar["items"]])


def _with_layouts(bar, value):
    # A layout refers to the shared sensor inventory, never a second data source.
    # Removed metrics disappear and new metrics are appended in the global order.
    profiles = value.get("screen_layouts", {})
    if not isinstance(profiles, dict) or len(profiles) > 16:
        raise ValueError("显示器布局无效")
    ids = {item["id"] for item in bar["items"]}
    for key, spec in profiles.items():
        if (not _target(key) or not isinstance(spec, dict)
                or set(spec) != {"height", "spacing", "glass_transparency", "entries"}
                or type(spec["height"]) is not int or spec["height"] not in (28, 32, 40)
                or type(spec["spacing"]) not in (int, float) or not 4 <= spec["spacing"] <= 24
                or type(spec["glass_transparency"]) not in (int, float)
                or not 0 <= spec["glass_transparency"] <= 100
                or type(spec["entries"]) is not list or len(spec["entries"]) > 64):
            raise ValueError("显示器布局无效")
        seen, entries = set(), []
        for row in spec["entries"]:
            if (not isinstance(row, dict) or set(row) - {"width_dip"} != {"id", "visible", "placement"}
                    or not valid_width(row.get("width_dip", 0))
                    or type(row["visible"]) is not bool or row["placement"] not in ("left", "right")
                    or not _target(row["id"]) or row["id"] in seen):
                raise ValueError("显示器指标无效")
            seen.add(row["id"])
            if row["id"] in ids:
                entries.append(dict(row))
        entries.extend(dict(id=item["id"], visible=True, placement=item["prefs"].get("placement", "right"))
                       for item in bar["items"] if item["id"] not in seen)
        bar.setdefault("screen_layouts", {})[key] = dict(spec, entries=entries)
    return bar


def screen_rows(rows, layout):
    if not layout:
        return rows
    by_id = {row["id"]: row for row in rows}
    result = []
    for item in layout["entries"]:
        if item["visible"] and item["id"] in by_id:
            row = dict(by_id[item["id"]], placement=item["placement"])
            if "width_dip" in item:
                row["width_dip"] = item["width_dip"]
            result.append(row)
    return result


def screen_style(style, layout):
    return dict(style, glass_transparency=layout["glass_transparency"]) if layout else style
