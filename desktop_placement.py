"""Pure multi-monitor placement: independent geometry, dock rows, no work-area edits."""

from copy import deepcopy
from hashlib import blake2s

from magnet_layout import separated, settle
from native_layout import LayoutCapacityError, constrain, grid_plan, windows


def _copy_key(widget_id, identity):
    # @ cannot occur in a widget key. Display names can contain arbitrary
    # Unicode and are not exposed in window IDs or the position file.
    token = blake2s(identity.encode("utf-8"), digest_size=10).hexdigest()
    return f"{widget_id}@{token}"


def distinguish_screens(screens):
    """Keep legacy names unless identical displays would share a placement bucket."""
    names = [screen["id"] for screen in screens]
    result = []
    for index, screen in enumerate(screens):
        name = screen["id"]
        if not name or names.count(name) > 1:
            identity = screen.get("native_id") or f"{name}@{screen.get('x', index)},{screen.get('y', 0)}"
            screen = dict(screen, id=identity, legacy_id=name)
        result.append(screen)
    return result


def rebase_mirrors(positions, screens):
    """Keep local offsets if a display moves, even for dormant copies.

    The reserved @token point is the display origin at the last arrangement.
    Ordinary widget positions remain in the legacy desktop coordinate system.
    """
    for screen in screens:
        suffix = _copy_key("", screen.get("native_id") or screen["id"])
        previous = positions.get(suffix)
        origin = [screen["x"], screen["y"]]
        if previous is None or previous == origin:
            continue
        dx, dy = origin[0] - previous[0], origin[1] - previous[1]
        for key, (x, y) in positions.items():
            if key.endswith(suffix):
                positions[key] = [x + dx, y + dy]


def _instances(config, screens, positions):
    primary = next((s for s in screens if s.get("primary")), screens[0])
    indexed = {s["id"]: s for s in screens}
    for screen in screens:
        for alias in (screen.get("native_id"), screen.get("legacy_id")):
            if alias:
                indexed.setdefault(alias, screen)
    for spec in windows(config):
        mode = spec.get("screen_mode", "auto")
        target = spec.get("screen_target")
        if mode == "all":
            # Copies have independent geometry and positions but always draw
            # and edit the same logical widget. A remembered target is dormant.
            for screen in screens:
                instance = deepcopy(spec)
                identity = screen.get("native_id") or screen["id"]
                instance["id"] = _copy_key(spec["widget_id"], identity)
                instance["position_origin"] = _copy_key("", identity)
                yield instance, screen
            continue
        if mode == "primary":
            selected = primary
        elif target or mode == "selected":
            selected = indexed.get(target)
            if selected is None:
                # The temporary location must not erase the real display's
                # last known position while it is disconnected.
                spec["position_id"] = _copy_key(spec["id"], "fallback:" + (target or ""))
            else:
                # Reuse this display's local position across pinned and
                # mirrored modes, keeping the runtime window ID unchanged.
                identity = selected.get("native_id") or selected["id"]
                spec["position_id"] = _copy_key(spec["id"], identity)
                spec["position_origin"] = _copy_key("", identity)
        else:
            # A free window follows its last drag, even when rearranging.
            point = positions.get(spec["id"])
            selected = next(
                (
                    s
                    for s in screens
                    if point
                    and s["x"] <= point[0] + spec["width"] / 2 < s["x"] + s["width"]
                    and s["y"] <= point[1] + spec["height"] / 2 < s["y"] + s["height"]
                ),
                None,
            )
        yield spec, selected or primary


def desktop_plan(config, screens, positions=None, rearrange=False):
    """Return fitted specs and positions keyed by window ID, all in logical DIP.

    Saved free positions stay on their monitor. Docked bars are centered at its
    top edge. Newly arranged windows avoid each other; this never reserves space
    from other applications or changes Windows' desktop work area.
    """
    if not config.get("visible", True) or not screens:
        return [], {}
    positions = dict(positions or {})
    screens = distinguish_screens(screens)
    rebase_mirrors(positions, screens)
    buckets = {s["id"]: [] for s in screens}
    order = {}
    for spec, selected in _instances(config, screens, positions):
        order[spec["id"]] = len(order)
        if spec.get("position_id") in positions:
            positions[spec["id"]] = positions[spec["position_id"]]
        if spec.get("screen_mode", "auto") != "auto" or spec.get("screen_target"):
            spec["screen_area"] = [selected[k] for k in ("x", "y", "width", "height")]
        point = positions.get(spec["id"])
        saved_free = point is not None and not rearrange and spec.get("dock") != "top"
        # constrain reserves 36 DIP; saved free windows may use the complete
        # work area, while new/rearranged windows keep the existing inset.
        allowance = 36 if saved_free else 12
        fitted = constrain(spec, selected["width"] + allowance, selected["height"] + allowance)
        fitted["screen_id"] = selected["id"]
        buckets[selected["id"]].append(fitted)
    results, points = [], {}
    gap = config["magnet_gap"] if config.get("magnet_enabled") else 10
    for screen in screens:
        group = buckets[screen["id"]]
        occupied = []
        top = screen["y"] + 8
        for spec in [s for s in group if s.get("dock") == "top"]:
            x = screen["x"] + round((screen["width"] - spec["width"]) / 2)
            if top + spec["height"] > screen["y"] + screen["height"] - 8:
                raise LayoutCapacityError("Too many docked bars for this screen")
            points[spec["id"]] = [x, top]
            occupied.append((x, top, spec["width"], spec["height"]))
            top += spec["height"] + 8
            results.append(spec)
        floating = [s for s in group if s.get("dock") != "top"]
        area = (screen["x"] + 12, screen["y"] + 12, screen["width"] - 24, screen["height"] - 24)
        # Place saved windows first; ordinary manual overlaps remain intentional.
        floating.sort(key=lambda s: not (not rearrange and s["id"] in positions))
        fresh = [s for s in floating if rearrange or s["id"] not in positions]
        fresh_points = {}
        if fresh:
            # Apply the user's row/column/grid preference before collision
            # avoidance. Existing manually placed windows remain untouched.
            available_height = screen["y"] + screen["height"] - max(screen["y"], top)
            packed, locations = grid_plan(
                fresh, screen["width"], available_height, config.get("layout", "grid"), gap
            )
            fitted_by_id = {s["id"]: s for s in packed}
            floating = [fitted_by_id.get(s["id"], s) for s in floating]
            fresh_points = {
                s["id"]: (screen["x"] + p[0], max(screen["y"], top) + p[1])
                for s, p in zip(packed, locations)
            }
        for index, spec in enumerate(floating):
            old = positions.get(spec["id"]) if not rearrange else None
            if old is not None:
                # Dragging permits the full work area. Restoring a saved window
                # must use the same bounds rather than the fresh-layout inset.
                saved_area = (screen["x"], screen["y"], screen["width"], screen["height"])
                x = max(saved_area[0], min(round(old[0]), saved_area[0] + saved_area[2] - spec["width"]))
                y = max(saved_area[1], min(round(old[1]), saved_area[1] + saved_area[3] - spec["height"]))
                if config.get("magnet_enabled") and not separated(
                    (x, y, spec["width"], spec["height"]), occupied, gap
                ):
                    placed = settle(
                        (x, y, spec["width"], spec["height"]), occupied, [saved_area], gap=gap
                    )
                    if not placed.legal:
                        raise LayoutCapacityError("Saved windows cannot keep the selected spacing")
                    x, y = placed.x, placed.y
            else:
                x, y = fresh_points[spec["id"]]
                placed = settle((x, y, spec["width"], spec["height"]), occupied, [area], gap=gap)
                if not placed.legal:
                    raise LayoutCapacityError(
                        "Screen cannot fit all selected widgets at readable sizes"
                    )
                x, y = placed.x, placed.y
            occupied.append((x, y, spec["width"], spec["height"]))
            points[spec["id"]] = [x, y]
            results.append(spec)
    # Preserve instance order for z-order and context menus; dock geometry is set.
    results.sort(key=lambda s: order[s["id"]])
    return results, points
