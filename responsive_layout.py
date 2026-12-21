"""Pure actual-DIP widget geometry shared by drawing, hit-testing and editors.

New 2-D layouts never scale a 160-unit canvas. A requested rectangle that cannot
contain all selected readings at readable density is rejected, and dimensions()
computes a legal effective rectangle before a native window is created/resized.
"""

from math import ceil, floor, isfinite, log

from card_layout import Box, CardLayout, Reading
from card_layout import plan as legacy_plan

# Manual positions, explicit arrangements and status strips keep their
# established editing grid. Auto-sized cards can stack a label over its value.
CELL_WIDTH = 128
AUTO_CELL_WIDTH = 52
ROW_HEIGHT = 30
GAP = 8
PAD_X = 10
PAD_Y = 4
TITLE_HEIGHT = 22

# Short, single-line readings need room for a value and its unit. The
# painter fits the full name, then a shorter name, into any remaining space.
STRIP_MIN_HEIGHT = 16
STRIP_HEIGHT = 24
STRIP_PAD = 8
STRIP_CELL = 64


def strip_width(count):
    return 2 * STRIP_PAD + count * STRIP_CELL + (count - 1) * GAP


def _can_strip(prefs):
    return _mode(prefs) in ("auto", "horizontal") and is_responsive(prefs)


class ResponsiveLayoutError(ValueError):
    """The requested content rectangle is incomplete or too small."""


def is_responsive(prefs):
    return (
        prefs.get("width") is not None
        or prefs.get("height") is not None
        or prefs.get("form", "square") in ("free", "bar")
        or prefs.get("layout_mode", "auto") != "auto"
    )


def metric_count(prefs):
    selected = prefs.get("content")
    if selected:
        return len(selected)
    return 2 if prefs.get("kind") == "power" and prefs.get("primary") == "watts" else 1


def _mode(prefs):
    mode = prefs.get("layout_mode", "auto")
    if mode not in ("auto", "horizontal", "vertical", "grid", "manual"):
        raise ResponsiveLayoutError("Unsupported content layout")
    return mode


def _auto_card(prefs):
    return _mode(prefs) == "auto" and prefs.get("form") != "bar"


def _columns(width, count, prefs):
    mode = _mode(prefs)
    if mode == "horizontal":
        return count
    if mode == "vertical":
        return 1
    if mode == "grid":
        return max(1, min(count, int(prefs.get("columns", 2))))
    minimum = AUTO_CELL_WIDTH if _auto_card(prefs) else CELL_WIDTH
    capacity = max(1, min(count, floor((width - 2 * PAD_X + GAP) / (minimum + GAP))))
    # Balance wrapped rows: six readings at a five-cell width use 3+3 rather
    # than leaving one isolated value below a full row of five.
    return ceil(count / ceil(count / capacity))


def _auto_columns(body, count, capacity):
    """Fit balanced rows to both axes without consulting volatile sensor text.

    Compare cell proportions on a log scale so being twice as wide and half
    as wide have equal cost. Measure the last row too, since it spans the card.
    A layout only changes at a geometry threshold, never on a sampling tick.
    """
    best, best_cost = capacity, float("inf")
    for columns in range(1, capacity + 1):
        rows = ceil(count / columns)
        if ceil(count / rows) != columns:
            continue  # e.g. four readings wrap as 2+2 rather than 3+1.
        height = (body.height + GAP) / rows - GAP
        if height < ROW_HEIGHT - 0.01:
            continue
        tail = count - columns * (rows - 1)
        cost = 0
        for n, weight in ((columns, count - tail), (tail, tail)):
            width = (body.width + GAP) / n - GAP
            # Prefer the full caption when another row can make room for it.
            narrow = max(0, (76 - width) / 76)
            cost += weight * (abs(log(width / (1.65 * height))) + 1.5 * narrow)
        if cost < best_cost:
            best, best_cost = columns, cost
    return best


def _title(prefs):
    return bool(prefs.get("show_title", prefs.get("form") != "bar"))


def _manual_positions(prefs, metrics):
    positions = prefs.get("metric_positions", {})
    if not isinstance(positions, dict) or any(metric not in positions for metric in metrics):
        raise ResponsiveLayoutError("Every selected metric needs a manual position")
    result = []
    for metric in metrics:
        item = positions[metric]
        if not isinstance(item, dict) or any(
            type(item.get(key)) not in (int, float) or not isfinite(item[key])
            for key in ("x", "y", "width", "height")
        ):
            raise ResponsiveLayoutError("Invalid manual metric rectangle")
        x, y, w, h = (item[key] for key in ("x", "y", "width", "height"))
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > 1 + 1e-8 or y + h > 1 + 1e-8:
            raise ResponsiveLayoutError("Manual metric rectangle outside content area")
        result.append((x, y, w, h))
    for index, (x, y, w, h) in enumerate(result):
        if any(
            min(x + w, bx + bw) - max(x, bx) > 1e-8 and min(y + h, by + bh) - max(y, by) > 1e-8
            for bx, by, bw, bh in result[index + 1 :]
        ):
            raise ResponsiveLayoutError("Manual metric rectangles overlap")
    return result


def _regular_minimum(prefs, width=None):
    """Readable geometry floor; optional width gives an auto-flow height floor.

    Returns a (width, height) pair in DIP. In auto mode narrow widths require
    more rows; callers must pass their candidate width for the matching height.
    """
    if width is not None and (type(width) not in (int, float) or not isfinite(width) or width <= 0):
        raise ResponsiveLayoutError("Invalid candidate width")
    count = max(1, min(6, metric_count(prefs)))
    if not is_responsive(prefs):
        edge = 132 if count >= 5 else 114
        return (edge * 2 + 8 if prefs.get("form") == "wide" else edge, edge)
    title = TITLE_HEIGHT if _title(prefs) else 0
    mode = _mode(prefs)
    if mode == "manual":
        metrics = prefs.get("content") or []
        positions = _manual_positions(prefs, metrics)
        if not positions:
            raise ResponsiveLayoutError("Manual layout needs selected metrics")
        return (
            ceil(2 * PAD_X + max(CELL_WIDTH / item[2] for item in positions) - 1e-8),
            ceil(2 * PAD_Y + title + max(ROW_HEIGHT / item[3] for item in positions) - 1e-8),
        )
    compact_cell = _auto_card(prefs) or (mode == "auto" and count == 1)
    minimum_width = max(80, 2 * PAD_X + (AUTO_CELL_WIDTH if compact_cell else CELL_WIDTH))
    if mode in ("horizontal", "grid", "vertical"):
        columns = _columns(4096, count, prefs)
        minimum_width = 2 * PAD_X + columns * CELL_WIDTH + (columns - 1) * GAP
    # Without a candidate width, report independent edge floors. Auto layouts
    # can use a single row at a sufficiently wide width; treating the smallest
    # width as mandatory here would incorrectly force every bar to 228px high.
    target_width = max(
        minimum_width,
        width if width is not None else 2 * PAD_X + count * CELL_WIDTH + (count - 1) * GAP,
    )
    columns = _columns(target_width, count, prefs)
    rows = ceil(count / columns)
    minimum_height = max(32, 2 * PAD_Y + title + rows * ROW_HEIGHT + (rows - 1) * GAP)
    return ceil(minimum_width), ceil(minimum_height)


def minimum_dimensions(prefs, width=None):
    """Width-constrained floor for desktop fitting, including narrow monitors."""
    min_width, min_height = _regular_minimum(prefs, width)
    if _can_strip(prefs):
        required = strip_width(metric_count(prefs))
        if _mode(prefs) == "horizontal" and 0 < (prefs.get("height") or 0) < 2 * PAD_Y + ROW_HEIGHT:
            min_width = required
        if width is None or width >= required:
            min_height = STRIP_MIN_HEIGHT
    return min_width, min_height


def resize_minimum(prefs, width, height):
    """Honor an intentional flat drag by growing just enough for a single line.

    Screen fitting instead calls minimum_dimensions with its fixed width and
    can wrap the content when even the shortest captions will not fit.
    """
    if 0 < height < 2 * PAD_Y + ROW_HEIGHT and _can_strip(prefs):
        return strip_width(metric_count(prefs)), STRIP_MIN_HEIGHT
    return minimum_dimensions(prefs, width)


def _strip_plan(width, height, metrics):
    body = Box(STRIP_PAD, 0, width - 2 * STRIP_PAD, height)
    stride = (body.width + GAP) / len(metrics)
    size = round(min(28, max(12, height * .68)))
    readings = tuple(
        Reading(i, Box(body.x + i * stride, 0, stride - GAP, height), "strip", size, metric)
        for i, metric in enumerate(metrics)
    )
    inset = round(height * .23)
    separators = tuple(
        Box(r.box.right + GAP / 2, inset, 0, height - 2 * inset) for r in readings[:-1]
    )
    return CardLayout(body, readings, separators=separators)


def dimensions(config, key):
    """Return effective legal DIP dimensions while preserving saved requests."""
    prefs = config["widgets"][key]
    if not is_responsive(prefs):
        floor_width, floor_height = minimum_dimensions(prefs)
        edge = max(floor_height, round((prefs.get("size") or config.get("size", 112)) * 1.5))
        return (edge * 2 + 8 if prefs.get("form") == "wide" else edge, edge)
    edge = round((prefs.get("size") or config.get("size", 112)) * 1.5)
    defaults = (
        (900, 40)
        if prefs.get("form") == "bar"
        else (edge * 2 + 8, edge)
        if prefs.get("form") in ("free", "wide")
        else (edge, edge)
    )
    requested_width = prefs.get("width") if prefs.get("width") is not None else defaults[0]
    requested_height = prefs.get("height") if prefs.get("height") is not None else defaults[1]
    if (
        type(requested_width) not in (int, float)
        or type(requested_height) not in (int, float)
        or not isfinite(requested_width)
        or not isfinite(requested_height)
    ):
        raise ResponsiveLayoutError("Invalid widget dimensions")
    minimum_width, _ = resize_minimum(prefs, requested_width, round(requested_height))
    width = max(minimum_width, round(requested_width))
    _, minimum_height = minimum_dimensions(prefs, width)
    height = max(minimum_height, round(requested_height))
    if width > 4096 or height > 2160:
        raise ResponsiveLayoutError("Readable widget exceeds supported dimensions")
    return width, height


def responsive_plan(width, height, metrics, prefs):
    """Return a CardLayout whose Box coordinates are actual widget DIP.

    metrics is the ordered metric-ID sequence (including external slot IDs).
    Manual IDs are never converted to indexes in persisted preferences.
    """
    if (
        type(width) not in (int, float)
        or type(height) not in (int, float)
        or not (isfinite(width) and isfinite(height))
        or width <= 0
        or height <= 0
    ):
        raise ResponsiveLayoutError("Invalid content rectangle")
    metrics = tuple(metrics)
    if not 1 <= len(metrics) <= 6 or len(set(metrics)) != len(metrics):
        raise ResponsiveLayoutError("Choose one to six distinct metrics")
    if not is_responsive(prefs):
        scale = height / 160
        style = prefs.get("presentation", "auto")
        old = legacy_plan(
            width / scale,
            len(metrics),
            style,
            prefs.get("show_title", True),
            chart=bool(prefs.get("chart") and style == "auto" and len(metrics) <= 2),
            footer=prefs.get("kind") == "power"
            or not prefs.get("content")
            and style != "cores"
            and prefs.get("secondary", "none") != "none",
        )

        def box(item):
            return (
                Box(item.x * scale, item.y * scale, item.width * scale, item.height * scale)
                if item
                else None
            )

        return CardLayout(
            box(old.body),
            tuple(
                Reading(r.index, box(r.box), r.mode, r.size * scale, metrics[r.index])
                for r in old.readings
            ),
            chart=box(old.chart),
            ring=box(old.ring),
            cores=box(old.cores),
            core_caption=box(old.core_caption),
            footer=box(old.footer),
        )
    options = dict(prefs, content=list(metrics))
    minimum_width, minimum_height = minimum_dimensions(options, width)
    if width + 0.01 < minimum_width or height + 0.01 < minimum_height:
        raise ResponsiveLayoutError(
            f"Readable content needs at least {minimum_width} × {minimum_height} DIP"
        )
    # A thin strip temporarily omits decorative content. Growing it restores
    # the original title, chart and presentation without a settings mutation.
    if minimum_height == STRIP_MIN_HEIGHT:
        regular_width, regular_height = _regular_minimum(options, width)
        if height < regular_height or width < regular_width:
            return _strip_plan(width, height, metrics)
    title_height = TITLE_HEIGHT if _title(prefs) else 0
    body = Box(PAD_X, PAD_Y + title_height, width - 2 * PAD_X, height - 2 * PAD_Y - title_height)
    title = Box(PAD_X, PAD_Y, width - 2 * PAD_X, TITLE_HEIGHT - 2) if title_height else None
    mode = _mode(prefs)
    auto_card = _auto_card(prefs)
    if mode == "manual":
        boxes = tuple(
            Box(body.x + x * body.width, body.y + y * body.height, w * body.width, h * body.height)
            for x, y, w, h in _manual_positions(prefs, metrics)
        )
    else:
        columns = _columns(width, len(metrics), prefs)
        if auto_card:
            columns = _auto_columns(body, len(metrics), columns)
        rows = ceil(len(metrics) / columns)
        cell_height = (body.height - (rows - 1) * GAP) / rows
        flow_boxes = []
        for index in range(len(metrics)):
            row, column = divmod(index, columns)
            row_columns = min(columns, len(metrics) - row * columns) if mode == "auto" else columns
            row_width = (body.width - (row_columns - 1) * GAP) / row_columns
            flow_boxes.append(
                Box(
                    body.x + column * (row_width + GAP),
                    body.y + row * (cell_height + GAP),
                    row_width,
                    cell_height,
                )
            )
        boxes = tuple(flow_boxes)
    chart = ring = cores = None
    presentation = prefs.get("presentation", "auto")
    if mode != "manual" and len(metrics) == 1:
        box = boxes[0]
        if presentation == "ring" and box.height >= 90:
            diameter = min(104, box.width - 8, box.height - 8)
            ring = Box(
                box.x + (box.width - diameter) / 2,
                box.y + (box.height - diameter) / 2,
                diameter,
                diameter,
            )
        elif presentation == "cores" and box.height >= 100:
            boxes = (Box(box.x, box.y, box.width, 50),)
            cores = Box(box.x, box.y + 58, box.width, box.height - 58)
        elif presentation == "bar" and box.height >= 60:
            boxes = (Box(box.x, box.y, box.width, box.height - 14),)
            chart = Box(box.x, box.bottom - 6, box.width, 4)
        elif presentation == "auto" and prefs.get("chart") and box.height >= 100:
            boxes = (Box(box.x, box.y, box.width, box.height - 30),)
            chart = Box(box.x, box.bottom - 22, box.width, 20)
    elif mode != "manual" and presentation == "ring" and boxes[0].height >= 90:
        box = boxes[0]
        diameter = min(84, box.width - 8, box.height - 8)
        ring = Box(
            box.x + (box.width - diameter) / 2,
            box.y + (box.height - diameter) / 2,
            diameter,
            diameter,
        )
    readings = []
    for index, box in enumerate(boxes):
        compact = box.height <= 60
        style = "compact" if compact else "row" if presentation == "list" else "stack"
        if ring is not None and index == 0:
            style = "ring"
        size = (14 if box.height < 38 else 17) if compact else min(36, max(20, box.height * 0.4))
        if auto_card:
            # Center cells in a grid. Wide single-column lists have room for
            # the label and the value on one line.
            if style != "ring":
                style = "row" if columns == 1 and box.width > 2.8 * box.height else "compact"
            size = max(14, min(44, box.height * 0.47, box.width * 0.34))
        readings.append(Reading(index, box, style, size, metrics[index]))
    separators = (
        ()
        if mode == "manual"
        else tuple(
            Box(a.right + GAP / 2, a.y + 4, 0, max(0, a.height - 8))
            for a, b in zip(boxes, boxes[1:])
            if abs(a.y - b.y) < 0.01
        )
    )
    return CardLayout(
        body,
        tuple(readings),
        chart=chart,
        ring=ring,
        cores=cores,
        title=title,
        separators=separators,
    )


def metric_rects(layout, metrics=None):
    result = []
    for reading in layout.readings:
        box = reading.box
        identifier = metrics[reading.index] if metrics is not None else reading.metric
        if identifier is None:
            raise ResponsiveLayoutError(
                "Metric IDs are required to serialize an unbound legacy plan"
            )
        item = dict(
            id=identifier,
            metric=identifier,
            index=reading.index,
            x=box.x,
            y=box.y,
            width=box.width,
            height=box.height,
        )
        result.append(item)
    return result
