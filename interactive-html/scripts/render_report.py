#!/usr/bin/env python3
"""Render a data-driven HTML report from JSON into base-report-template.html.

Design contract
---------------
- Python standard library only.
- Every piece of *source text* (anything from the report data) is HTML-escaped.
- Only trusted, code-defined component builders emit raw structural HTML.
- The one escape hatch is the ``html`` component, for deliberately trusted markup.
- CSS and JS live in the template; this script only fills placeholders.

Usage
-----
    python3 scripts/render_report.py report.json -o report.html
    cat report.json | python3 scripts/render_report.py - -o report.html
    python3 scripts/render_report.py report.json            # -> stdout

Programmatic
------------
    from render_report import render_report, load_template
    html = render_report(data, load_template())
"""

from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

# --------------------------------------------------------------------------- #
# Paths / constants
# --------------------------------------------------------------------------- #

_HERE = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = _HERE.parent / "assets" / "base-report-template.html"

# Single-pass placeholder substitution. Because we replace in one pass, escaped
# source text that happens to contain "{{ something }}" (e.g. a Jinja snippet
# quoted as evidence) is never re-interpreted as a template placeholder.
_PLACEHOLDER_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")

_HEX_RE = re.compile(r"#?[0-9A-Fa-f]{3,8}\Z")
_STATUS_STYLE_TOKENS = {"bold", "italic", "underline"}
_VALID_CHECK_RESULTS = {"pass", "fail", "warn", "info"}
_COMPONENT_SEQ = 0

SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"]
SEVERITY_LABELS = {
    "critical": "Critical", "high": "High", "medium": "Medium",
    "low": "Low", "info": "Info",
}
_SEVERITY_ALIASES = {
    "crit": "critical", "blocker": "critical", "sev1": "critical",
    "warning": "medium", "warn": "medium", "moderate": "medium", "med": "medium",
    "minor": "low", "note": "info", "informational": "info", "ok": "info",
}
ACCENTS = {"good", "warn", "bad", "info"}


class ReportValidationError(ValueError):
    """Raised when report JSON fails the built-in schema checks."""


# --------------------------------------------------------------------------- #
# Escaping helpers
# --------------------------------------------------------------------------- #

def esc(value) -> str:
    """Escape any source value for safe HTML embedding (incl. quotes)."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def normalize_severity(value) -> str:
    s = str(value or "info").strip().lower()
    s = _SEVERITY_ALIASES.get(s, s)
    return s if s in SEVERITY_LABELS else "info"


def _safe_hex(raw) -> str:
    """Return a validated ``#rrggbb`` string, or '' if not a clean hex value."""
    s = str(raw or "").strip()
    if not _HEX_RE.match(s):
        return ""
    return s if s.startswith("#") else "#" + s


def _component_id(prefix: str) -> str:
    global _COMPONENT_SEQ
    _COMPONENT_SEQ += 1
    return f"rpt-{prefix}-{_COMPONENT_SEQ}"


def _reset_component_ids() -> None:
    global _COMPONENT_SEQ
    _COMPONENT_SEQ = 0


def _status_style_classes(raw) -> str:
    if raw is None:
        return ""
    parts = re.split(r"[\s,]+", raw) if isinstance(raw, str) else raw
    if not isinstance(parts, (list, tuple, set)):
        parts = [parts]
    tokens = []
    for part in parts:
        token = str(part).strip().lower()
        if token in _STATUS_STYLE_TOKENS and token not in tokens:
            tokens.append(token)
    return "".join(f" style-{token}" for token in tokens)


def _status_segments_html(segments) -> str:
    if segments is None:
        return ""
    if not isinstance(segments, (list, tuple)):
        segments = [segments]

    out = []
    for segment in segments:
        text, fg, bg, style = "", "", "", None
        if isinstance(segment, dict):
            text = segment.get("text", "")
            fg = segment.get("fg", segment.get("foreground", ""))
            bg = segment.get("bg", segment.get("background", ""))
            style = segment.get("style", segment.get("styles"))
        elif isinstance(segment, (list, tuple)):
            text = segment[0] if len(segment) > 0 else ""
            fg = segment[1] if len(segment) > 1 else ""
            bg = segment[2] if len(segment) > 2 else ""
            style = segment[3] if len(segment) > 3 else None
        else:
            text = segment

        safe_fg = _safe_hex(fg)
        safe_bg = _safe_hex(bg)
        styles = []
        if safe_fg:
            styles.append(f"color:{safe_fg}")
        if safe_bg:
            styles.append(f"background:{safe_bg}")
        style_attr = f' style="{";".join(styles)}"' if styles else ""
        classes = "rpt-status-segment" + _status_style_classes(style)
        out.append(f'<span class="{classes}"{style_attr}>{esc(text)}</span>')
    return "".join(out)


def _status_lines_html(lines) -> str:
    if not lines:
        lines = ["function sample()", "  return lightline#statusline()", "endfunction"]
    out = []
    for i, line in enumerate(lines, start=1):
        out.append(
            '<div class="rpt-status-line">'
            f'<span class="rpt-status-lineno">{i}</span>'
            f'<span class="rpt-status-code">{esc(line)}</span>'
            "</div>"
        )
    return "".join(out)


def _coerce_columns(columns, rows) -> list[dict]:
    if columns:
        out = []
        for i, col in enumerate(columns):
            if isinstance(col, dict):
                key = str(col.get("key", col.get("label", f"col{i + 1}")))
                label = col.get("label", key)
            else:
                key = str(col)
                label = str(col)
            out.append({"key": key, "label": label})
        return out
    for row in rows:
        if isinstance(row, dict):
            return [{"key": str(k), "label": str(k)} for k in row.keys()]
        if isinstance(row, (list, tuple)):
            return [{"key": str(i), "label": f"Column {i + 1}"} for i in range(len(row))]
    return []


def _cell_value(row, column, index):
    if isinstance(row, dict):
        return row.get(column["key"], "")
    if isinstance(row, (list, tuple)):
        return row[index] if index < len(row) else ""
    return row if index == 0 else ""


def _diff_html(before: str, after: str, before_label: str, after_label: str) -> str:
    lines = difflib.unified_diff(
        str(before or "").splitlines(),
        str(after or "").splitlines(),
        fromfile=before_label,
        tofile=after_label,
        lineterm="",
    )
    out = []
    for line in lines:
        cls = "ctx"
        if line.startswith("+") and not line.startswith("+++"):
            cls = "add"
        elif line.startswith("-") and not line.startswith("---"):
            cls = "del"
        elif line.startswith("@@"):
            cls = "hunk"
        elif line.startswith("+++") or line.startswith("---"):
            cls = "meta"
        out.append(f'<span class="rpt-diff-line rpt-diff-{cls}">{esc(line)}</span>')
    if not out:
        out.append('<span class="rpt-diff-line rpt-diff-ctx">No textual changes.</span>')
    return "".join(out)


# --------------------------------------------------------------------------- #
# Component builders (trusted: they emit structure, never raw source text)
# --------------------------------------------------------------------------- #

def render_component(spec) -> str:
    """Dispatch a component spec to its builder.

    Accepts a dict ({"type": ...}), a list of specs, a plain string
    (rendered as an escaped paragraph), or None (empty).
    """
    if spec is None or spec == "":
        return ""
    if isinstance(spec, str):
        return f'<p class="rpt-text">{esc(spec)}</p>'
    if isinstance(spec, (list, tuple)):
        return "\n".join(render_component(s) for s in spec)
    if not isinstance(spec, dict):
        return f'<p class="rpt-text">{esc(spec)}</p>'

    ctype = str(spec.get("type", "")).strip()
    builder = _COMPONENTS.get(ctype)
    if builder is None:
        return f'<div class="rpt-unknown">Unknown component type: {esc(ctype)}</div>'
    return builder(spec)


def c_tabs(spec) -> str:
    buttons, panels = [], []
    comp_id = _component_id("tabs")
    for i, tab in enumerate(spec.get("tabs", [])):
        active = " is-active" if i == 0 else ""
        selected = "true" if i == 0 else "false"
        tabindex = "0" if i == 0 else "-1"
        tab_id = f"{comp_id}-tab-{i}"
        panel_id = f"{comp_id}-panel-{i}"
        label = esc(tab.get("label", f"Tab {i + 1}"))
        content = render_component(tab.get("content"))
        buttons.append(
            f'<button id="{tab_id}" class="rpt-tab{active}" role="tab" '
            f'data-tab-target="{i}" aria-controls="{panel_id}" '
            f'aria-selected="{selected}" tabindex="{tabindex}">{label}</button>'
        )
        panels.append(
            f'<div id="{panel_id}" class="rpt-tab-panel{active}" role="tabpanel" '
            f'data-tab-panel="{i}" aria-labelledby="{tab_id}">{content}</div>'
        )
    return (
        '<div class="rpt-tabs" data-component="tabs">'
        f'<div class="rpt-tablist" role="tablist">{"".join(buttons)}</div>'
        f'<div class="rpt-tab-panels">{"".join(panels)}</div>'
        "</div>"
    )


def c_toggles(spec) -> str:
    out = []
    for i, t in enumerate(spec.get("toggles", [])):
        on = bool(t.get("on", False))
        label = esc(t.get("label", f"Option {i + 1}"))
        content = render_component(t.get("content"))
        out.append(
            '<div class="rpt-toggle" data-component="toggle">'
            '<label class="rpt-switch">'
            f'<input type="checkbox" data-toggle{" checked" if on else ""}>'
            '<span class="rpt-slider"></span>'
            f'<span class="rpt-switch-label">{label}</span>'
            "</label>"
            f'<div class="rpt-toggle-content{" is-active" if on else ""}" data-toggle-content>{content}</div>'
            "</div>"
        )
    return f'<div class="rpt-toggles">{"".join(out)}</div>'


def c_details(spec) -> str:
    out = []
    for item in spec.get("items", []):
        summary = esc(item.get("summary", "Details"))
        content = render_component(item.get("content"))
        is_open = " open" if item.get("open") else ""
        out.append(
            f'<details class="rpt-details"{is_open}>'
            f"<summary>{summary}</summary>"
            f'<div class="rpt-details-body">{content}</div>'
            "</details>"
        )
    return f'<div class="rpt-details-group">{"".join(out)}</div>'


def c_before_after(spec) -> str:
    before_label = esc(spec.get("beforeLabel", "Before"))
    after_label = esc(spec.get("afterLabel", "After"))
    before = render_component(spec.get("before"))
    after = render_component(spec.get("after"))
    return (
        '<div class="rpt-beforeafter" data-component="beforeafter">'
        '<div class="rpt-ba-switch">'
        f'<button class="rpt-ba-btn is-active" data-ba="before">{before_label}</button>'
        f'<button class="rpt-ba-btn" data-ba="after">{after_label}</button>'
        "</div>"
        f'<div class="rpt-ba-panel is-active" data-ba-panel="before">{before}</div>'
        f'<div class="rpt-ba-panel" data-ba-panel="after">{after}</div>'
        "</div>"
    )


def c_code(spec) -> str:
    code = esc(spec.get("code", spec.get("value", "")))
    lang = esc(spec.get("language", ""))
    filename = spec.get("filename", spec.get("label"))
    name_html = f'<span class="rpt-code-name">{esc(filename)}</span>' if filename else ""
    head = (
        '<div class="rpt-code-head">'
        f"{name_html}"
        f'<span class="rpt-code-lang">{lang}</span>'
        '<button class="rpt-copy" data-copy>Copy</button>'
        "</div>"
    )
    return f'<div class="rpt-code" data-component="code">{head}<pre class="rpt-pre"><code>{code}</code></pre></div>'


def c_terminal(spec) -> str:
    rows = []
    for line in spec.get("lines", []):
        if isinstance(line, str):
            rows.append(f'<div class="rpt-term-out">{esc(line)}</div>')
            continue
        prompt = esc(line.get("prompt", "$"))
        command = line.get("command")
        output = line.get("output")
        if command is not None:
            rows.append(
                f'<div class="rpt-term-cmd"><span class="rpt-term-prompt">{prompt}</span> {esc(command)}</div>'
            )
        if output is not None:
            rows.append(f'<div class="rpt-term-out">{esc(output)}</div>')
    title = esc(spec.get("title", ""))
    return (
        '<div class="rpt-terminal" data-component="terminal">'
        '<div class="rpt-term-bar">'
        '<span class="rpt-dot red"></span><span class="rpt-dot yellow"></span><span class="rpt-dot green"></span>'
        f'<span class="rpt-term-title">{title}</span>'
        "</div>"
        f'<div class="rpt-term-body">{"".join(rows)}</div>'
        "</div>"
    )


def c_color_swatches(spec) -> str:
    out = []
    for s in spec.get("swatches", []):
        raw = s.get("hex", "")
        safe = _safe_hex(raw)
        name = esc(s.get("name", ""))
        shown = esc(safe or raw)  # show original text if it wasn't a clean hex
        style = f"background:{safe};" if safe else "background:repeating-linear-gradient(45deg,#ccc,#ccc 6px,#eee 6px,#eee 12px);"
        out.append(
            '<div class="rpt-swatch">'
            f'<div class="rpt-swatch-chip" style="{style}"></div>'
            '<div class="rpt-swatch-meta">'
            f'<span class="rpt-swatch-name">{name}</span>'
            f'<span class="rpt-swatch-hex">{shown}</span>'
            "</div></div>"
        )
    return f'<div class="rpt-swatches">{"".join(out)}</div>'


def c_table(spec) -> str:
    rows = spec.get("rows", [])
    if not isinstance(rows, list):
        rows = []
    columns = _coerce_columns(spec.get("columns", []), rows)
    title = spec.get("title")
    caption = spec.get("caption")
    title_html = f'<div class="rpt-table-title">{esc(title)}</div>' if title else ""
    caption_html = f'<div class="rpt-table-caption">{esc(caption)}</div>' if caption else ""

    head = "".join(f'<th scope="col">{esc(col["label"])}</th>' for col in columns)
    body_rows = []
    for row in rows:
        cells = []
        for i, col in enumerate(columns):
            cells.append(f"<td>{esc(_cell_value(row, col, i))}</td>")
        body_rows.append(f'<tr>{"".join(cells)}</tr>')

    empty = '<div class="rpt-empty">No rows provided.</div>' if not body_rows else ""
    table = (
        '<div class="rpt-table-scroll">'
        f'<table class="rpt-table"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>'
        if columns else empty
    )
    return f'<div class="rpt-table-wrap" data-component="table">{title_html}{caption_html}{table}</div>'


def c_source_manifest(spec) -> str:
    sources = spec.get("sources", [])
    if not isinstance(sources, list):
        sources = []
    rows = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        observed = []
        for key, label in (
            ("lines", "lines"),
            ("commit", "commit"),
            ("checked", "checked"),
            ("modified", "modified"),
            ("result", "result"),
        ):
            value = source.get(key)
            if value not in (None, ""):
                observed.append(f"{label}: {value}")
        target = source.get("path") or source.get("url") or source.get("command") or source.get("label") or ""
        rows.append({
            "kind": source.get("kind", "source"),
            "target": target,
            "role": source.get("role", source.get("label", "")),
            "observed": "; ".join(str(x) for x in observed),
            "detail": source.get("detail", ""),
        })
    return c_table({
        "type": "table",
        "title": spec.get("title", "Source manifest"),
        "caption": spec.get("caption", "Inputs inspected while producing this report."),
        "columns": [
            {"key": "kind", "label": "Kind"},
            {"key": "target", "label": "Target"},
            {"key": "role", "label": "Role"},
            {"key": "observed", "label": "Observed"},
            {"key": "detail", "label": "Detail"},
        ],
        "rows": rows,
    }).replace('data-component="table"', 'data-component="sourceManifest"', 1)


def c_timeline(spec) -> str:
    out = []
    for e in spec.get("events", []):
        status = str(e.get("status", "")).strip().lower()
        status_cls = status if status in ("done", "active", "pending", "fail") else ""
        time = esc(e.get("time", ""))
        title = esc(e.get("title", ""))
        detail = e.get("detail")
        detail_html = f'<div class="rpt-tl-detail">{esc(detail)}</div>' if detail else ""
        out.append(
            f'<li class="rpt-tl-item {status_cls}">'
            '<span class="rpt-tl-marker"></span>'
            '<div class="rpt-tl-content">'
            f'<div class="rpt-tl-time">{time}</div>'
            f'<div class="rpt-tl-title">{title}</div>'
            f"{detail_html}"
            "</div></li>"
        )
    return f'<ul class="rpt-timeline">{"".join(out)}</ul>'


def c_statusline_preview(spec) -> str:
    comp_id = _component_id("status")
    title = esc(spec.get("title", "Statusline preview"))
    caption = spec.get("caption")
    caption_html = f'<div class="rpt-status-caption">{esc(caption)}</div>' if caption else ""
    bg = _safe_hex(spec.get("background")) or "#1F1F28"
    fg = _safe_hex(spec.get("foreground")) or "#DDD8BB"
    default_lines = spec.get("sampleLines")
    modes = spec.get("modes", {})

    mode_items = []
    if isinstance(modes, dict):
        iterator = list(modes.items())
    elif isinstance(modes, list):
        iterator = [(f"mode{i + 1}", mode) for i, mode in enumerate(modes)]
    else:
        iterator = []

    if not iterator:
        iterator = [("preview", {
            "label": "Preview",
            "segments": spec.get("segments", []),
            "middle": spec.get("middle", []),
            "right": spec.get("right", []),
        })]

    for i, (key, value) in enumerate(iterator):
        if isinstance(value, dict):
            label = value.get("label", key)
            left = value.get("segments", value.get("left", []))
            middle = value.get("middle", [])
            right = value.get("right", [])
            lines = value.get("sampleLines", default_lines)
        else:
            label = key
            left, middle, right, lines = value, [], [], default_lines

        mode_id = f"mode{i}"
        btn_id = f"{comp_id}-btn-{i}"
        panel_id = f"{comp_id}-panel-{i}"
        active = " is-active" if i == 0 else ""
        mode_items.append({
            "button": (
                f'<button id="{btn_id}" class="rpt-status-mode{active}" role="tab" data-status-mode="{mode_id}" '
                f'aria-controls="{panel_id}" aria-selected="{"true" if i == 0 else "false"}" tabindex="{"0" if i == 0 else "-1"}">'
                f"{esc(label)}</button>"
            ),
            "panel": (
                f'<div id="{panel_id}" class="rpt-status-panel{active}" role="tabpanel" '
                f'data-status-panel="{mode_id}" aria-labelledby="{btn_id}">'
                '<div class="rpt-status-editor">'
                f'<div class="rpt-status-lines">{_status_lines_html(lines)}</div>'
                '<div class="rpt-status-bar">'
                f'<div class="rpt-status-left">{_status_segments_html(left)}</div>'
                f'<div class="rpt-status-middle">{_status_segments_html(middle)}</div>'
                f'<div class="rpt-status-right">{_status_segments_html(right)}</div>'
                "</div></div></div>"
            ),
        })

    buttons = "".join(item["button"] for item in mode_items)
    panels = "".join(item["panel"] for item in mode_items)
    return (
        '<div class="rpt-status-preview" data-component="statuslinePreview" '
        f'style="--rpt-status-bg:{bg};--rpt-status-fg:{fg}">'
        '<div class="rpt-status-head">'
        f'<div><div class="rpt-status-title">{title}</div>{caption_html}</div>'
        f'<div class="rpt-status-modes" role="tablist">{buttons}</div>'
        "</div>"
        f"{panels}"
        "</div>"
    )


def c_before_after_code(spec) -> str:
    comp_id = _component_id("codecompare")
    before_label = str(spec.get("beforeLabel", "Before"))
    after_label = str(spec.get("afterLabel", "After"))
    before = str(spec.get("before", ""))
    after = str(spec.get("after", ""))
    language = spec.get("language", "")
    filename = spec.get("filename", "")
    diff = spec.get("diff")
    if diff is None:
        diff_html = _diff_html(before, after, before_label, after_label)
    elif isinstance(diff, list):
        diff_html = "".join(f'<span class="rpt-diff-line">{esc(line)}</span>' for line in diff)
    else:
        diff_html = "".join(f'<span class="rpt-diff-line">{esc(line)}</span>' for line in str(diff).splitlines())

    panels = [
        ("before", before_label, c_code({"type": "code", "filename": filename or before_label, "language": language, "code": before})),
        ("after", after_label, c_code({"type": "code", "filename": filename or after_label, "language": language, "code": after})),
        ("diff", "Diff", f'<div class="rpt-code rpt-diff" data-component="code"><div class="rpt-code-head"><span class="rpt-code-name">{esc(filename or "diff")}</span><span class="rpt-code-lang">diff</span></div><pre class="rpt-pre"><code>{diff_html}</code></pre></div>'),
    ]
    buttons, panel_html = [], []
    for i, (key, label, content) in enumerate(panels):
        active = " is-active" if i == 0 else ""
        selected = "true" if i == 0 else "false"
        tabindex = "0" if i == 0 else "-1"
        btn_id = f"{comp_id}-btn-{key}"
        panel_id = f"{comp_id}-panel-{key}"
        buttons.append(
            f'<button id="{btn_id}" class="rpt-codecompare-btn{active}" role="tab" data-codecompare="{key}" '
            f'aria-controls="{panel_id}" aria-selected="{selected}" tabindex="{tabindex}">{esc(label)}</button>'
        )
        panel_html.append(
            f'<div id="{panel_id}" class="rpt-codecompare-panel{active}" data-codecompare-panel="{key}" '
            f'role="tabpanel" aria-labelledby="{btn_id}">{content}</div>'
        )
    title = spec.get("title")
    title_html = f'<div class="rpt-codecompare-title">{esc(title)}</div>' if title else ""
    return (
        '<div class="rpt-codecompare" data-component="beforeAfterCode">'
        f"{title_html}"
        f'<div class="rpt-codecompare-switch" role="tablist">{"".join(buttons)}</div>'
        f'{"".join(panel_html)}'
        "</div>"
    )


def c_html(spec) -> str:
    """ESCAPE HATCH: emit raw, trusted HTML verbatim.

    Use only for markup the report author controls. Never route arbitrary
    source text (file contents, scraped pages, user input) through here --
    use a structural component (code, terminal, text) instead.
    """
    return str(spec.get("html", ""))


_COMPONENTS = {
    "tabs": c_tabs,
    "toggles": c_toggles,
    "details": c_details,
    "beforeAfter": c_before_after,
    "before_after": c_before_after,
    "code": c_code,
    "terminal": c_terminal,
    "table": c_table,
    "sourceManifest": c_source_manifest,
    "source_manifest": c_source_manifest,
    "colorSwatches": c_color_swatches,
    "color_swatches": c_color_swatches,
    "swatches": c_color_swatches,
    "statuslinePreview": c_statusline_preview,
    "statusline_preview": c_statusline_preview,
    "beforeAfterCode": c_before_after_code,
    "before_after_code": c_before_after_code,
    "diff": c_before_after_code,
    "timeline": c_timeline,
    "text": lambda s: f'<p class="rpt-text">{esc(s.get("text", ""))}</p>',
    "html": c_html,
}


# --------------------------------------------------------------------------- #
# Report validation
# --------------------------------------------------------------------------- #

def _err(errors: list[str], path: str, message: str) -> None:
    errors.append(f"{path}: {message}")


def _validate_hex_field(value, path: str, errors: list[str]) -> None:
    if value in (None, ""):
        return
    if not _safe_hex(value):
        _err(errors, path, f"expected hex color, got {value!r}")


def _validate_segments(segments, path: str, errors: list[str]) -> None:
    if segments in (None, ""):
        return
    if not isinstance(segments, list):
        _err(errors, path, "expected a list of statusline segments")
        return
    for i, segment in enumerate(segments):
        item_path = f"{path}[{i}]"
        if isinstance(segment, dict):
            if "text" not in segment:
                _err(errors, item_path, "segment should include text")
            _validate_hex_field(segment.get("fg", segment.get("foreground")), f"{item_path}.fg", errors)
            _validate_hex_field(segment.get("bg", segment.get("background")), f"{item_path}.bg", errors)
        elif isinstance(segment, list):
            if len(segment) > 1:
                _validate_hex_field(segment[1], f"{item_path}[1]", errors)
            if len(segment) > 2:
                _validate_hex_field(segment[2], f"{item_path}[2]", errors)


def _validate_component(spec, path: str, errors: list[str]) -> None:
    if spec in (None, "") or isinstance(spec, str):
        return
    if isinstance(spec, list):
        for i, item in enumerate(spec):
            _validate_component(item, f"{path}[{i}]", errors)
        return
    if not isinstance(spec, dict):
        _err(errors, path, "expected a component object, string, list, or null")
        return

    ctype = str(spec.get("type", "")).strip()
    if not ctype:
        _err(errors, path, "missing component type")
        return
    if ctype not in _COMPONENTS:
        _err(errors, path, f"unknown component type {ctype!r}")
        return

    if ctype == "tabs":
        tabs = spec.get("tabs")
        if not isinstance(tabs, list) or not tabs:
            _err(errors, f"{path}.tabs", "expected a non-empty list")
        else:
            for i, tab in enumerate(tabs):
                if not isinstance(tab, dict):
                    _err(errors, f"{path}.tabs[{i}]", "expected a tab object")
                    continue
                _validate_component(tab.get("content"), f"{path}.tabs[{i}].content", errors)
    elif ctype == "toggles":
        toggles = spec.get("toggles")
        if not isinstance(toggles, list):
            _err(errors, f"{path}.toggles", "expected a list")
        else:
            for i, toggle in enumerate(toggles):
                if isinstance(toggle, dict):
                    _validate_component(toggle.get("content"), f"{path}.toggles[{i}].content", errors)
    elif ctype == "details":
        items = spec.get("items")
        if not isinstance(items, list):
            _err(errors, f"{path}.items", "expected a list")
        else:
            for i, item in enumerate(items):
                if isinstance(item, dict):
                    _validate_component(item.get("content"), f"{path}.items[{i}].content", errors)
    elif ctype in {"beforeAfter", "before_after"}:
        _validate_component(spec.get("before"), f"{path}.before", errors)
        _validate_component(spec.get("after"), f"{path}.after", errors)
    elif ctype == "code":
        if "code" not in spec and "value" not in spec:
            _err(errors, path, "code component should include code")
    elif ctype == "terminal":
        if not isinstance(spec.get("lines", []), list):
            _err(errors, f"{path}.lines", "expected a list")
    elif ctype == "table":
        if not isinstance(spec.get("rows", []), list):
            _err(errors, f"{path}.rows", "expected a list")
        if spec.get("columns") is not None and not isinstance(spec.get("columns", []), list):
            _err(errors, f"{path}.columns", "expected a list")
    elif ctype in {"sourceManifest", "source_manifest"}:
        sources = spec.get("sources")
        if not isinstance(sources, list) or not sources:
            _err(errors, f"{path}.sources", "expected a non-empty list")
    elif ctype in {"colorSwatches", "color_swatches", "swatches"}:
        swatches = spec.get("swatches")
        if not isinstance(swatches, list) or not swatches:
            _err(errors, f"{path}.swatches", "expected a non-empty list")
        else:
            for i, swatch in enumerate(swatches):
                if isinstance(swatch, dict):
                    _validate_hex_field(swatch.get("hex"), f"{path}.swatches[{i}].hex", errors)
    elif ctype in {"statuslinePreview", "statusline_preview"}:
        _validate_hex_field(spec.get("background"), f"{path}.background", errors)
        _validate_hex_field(spec.get("foreground"), f"{path}.foreground", errors)
        modes = spec.get("modes", {})
        if modes and not isinstance(modes, (dict, list)):
            _err(errors, f"{path}.modes", "expected an object or list")
        iterator = modes.values() if isinstance(modes, dict) else modes
        for i, mode in enumerate(iterator):
            if isinstance(mode, dict):
                _validate_segments(mode.get("segments", mode.get("left", [])), f"{path}.modes[{i}].segments", errors)
                _validate_segments(mode.get("middle", []), f"{path}.modes[{i}].middle", errors)
                _validate_segments(mode.get("right", []), f"{path}.modes[{i}].right", errors)
    elif ctype in {"beforeAfterCode", "before_after_code", "diff"}:
        if "before" not in spec or "after" not in spec:
            _err(errors, path, "beforeAfterCode should include before and after")
    elif ctype == "timeline":
        if not isinstance(spec.get("events", []), list):
            _err(errors, f"{path}.events", "expected a list")


def validate_report(data: dict) -> list[str]:
    """Return validation errors for report data. Empty list means valid."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["$: expected a JSON object"]

    if "summaryCards" in data and not isinstance(data["summaryCards"], list):
        _err(errors, "summaryCards", "expected a list")
    if "findings" in data and not isinstance(data["findings"], list):
        _err(errors, "findings", "expected a list")
    if "recommendations" in data and not isinstance(data["recommendations"], list):
        _err(errors, "recommendations", "expected a list")

    _validate_component(data.get("mainVisual"), "mainVisual", errors)
    evidence = data.get("evidence")
    if isinstance(evidence, list):
        for i, item in enumerate(evidence):
            if isinstance(item, dict) and str(item.get("type", "")) in _COMPONENTS:
                _validate_component(item, f"evidence[{i}]", errors)
    elif isinstance(evidence, dict) and "type" in evidence:
        _validate_component(evidence, "evidence", errors)

    verification = data.get("verification")
    if isinstance(verification, dict):
        checks = verification.get("checks", [])
        if not isinstance(checks, list):
            _err(errors, "verification.checks", "expected a list")
        else:
            for i, check in enumerate(checks):
                if isinstance(check, dict):
                    result = str(check.get("result", "info")).strip().lower()
                    if result not in _VALID_CHECK_RESULTS:
                        _err(errors, f"verification.checks[{i}].result", f"expected one of {sorted(_VALID_CHECK_RESULTS)}")
    return errors


# --------------------------------------------------------------------------- #
# Fixed section renderers
# --------------------------------------------------------------------------- #

def render_summary_cards(cards) -> str:
    if not cards:
        return ""
    out = []
    for c in cards[:6]:  # layout stays clean at 3-5; we cap at 6
        accent = str(c.get("accent", "")).strip().lower()
        accent_cls = f" accent-{accent}" if accent in ACCENTS else ""
        value = esc(c.get("value", ""))
        label = esc(c.get("label", ""))
        detail = c.get("detail")
        detail_html = f'<div class="rpt-card-detail">{esc(detail)}</div>' if detail else ""
        out.append(
            f'<div class="rpt-card{accent_cls}">'
            f'<div class="rpt-card-value">{value}</div>'
            f'<div class="rpt-card-label">{label}</div>'
            f"{detail_html}"
            "</div>"
        )
    return "".join(out)


def render_findings(findings) -> str:
    if not findings:
        return ""
    present, rows = [], []
    for f in findings:
        sev = normalize_severity(f.get("severity"))
        if sev not in present:
            present.append(sev)
        title = esc(f.get("title", ""))
        evidence = f.get("evidence")
        detail = f.get("detail")
        blob = " ".join(
            str(f.get(k, "")) for k in ("title", "evidence", "detail", "severity")
        ).lower()
        evidence_html = (
            f'<div class="rpt-finding-evidence"><code>{esc(evidence)}</code></div>'
            if evidence else ""
        )
        detail_html = f'<div class="rpt-finding-detail">{esc(detail)}</div>' if detail else ""
        rows.append(
            f'<tr class="rpt-finding" data-severity="{sev}" data-search="{esc(blob)}">'
            f'<td class="rpt-finding-sev"><span class="rpt-sev rpt-sev-{sev}">{SEVERITY_LABELS[sev]}</span></td>'
            '<td class="rpt-finding-main">'
            f'<div class="rpt-finding-title">{title}</div>'
            f"{evidence_html}{detail_html}"
            "</td></tr>"
        )

    chips = ['<button class="rpt-chip is-active" data-filter="all">All</button>']
    for sev in SEVERITY_ORDER:
        if sev in present:
            chips.append(
                f'<button class="rpt-chip" data-filter="{sev}">'
                f'<span class="rpt-dot-sev rpt-sev-{sev}"></span>{SEVERITY_LABELS[sev]}</button>'
            )

    return (
        '<div class="rpt-findings" data-component="findings">'
        '<div class="rpt-findings-controls">'
        f'<div class="rpt-chips">{"".join(chips)}</div>'
        '<input type="search" class="rpt-search" data-findings-search placeholder="Filter findings…" aria-label="Filter findings">'
        "</div>"
        f'<table class="rpt-findings-table"><tbody>{"".join(rows)}</tbody></table>'
        '<p class="rpt-findings-empty" hidden>No findings match the current filter.</p>'
        "</div>"
    )


def render_evidence(evidence) -> str:
    if not evidence:
        return ""
    # A single component spec is allowed directly.
    if isinstance(evidence, dict) and "type" in evidence:
        return render_component(evidence)
    if isinstance(evidence, dict):
        evidence = [evidence]

    out = []
    for item in evidence:
        if isinstance(item, dict) and str(item.get("type", "")) in _COMPONENTS:
            out.append(render_component(item))
            continue
        if isinstance(item, str):
            out.append(
                '<div class="rpt-evidence-item">'
                f'<div class="rpt-evidence-text">{esc(item)}</div></div>'
            )
            continue
        label = esc(item.get("label", "Source"))
        value = item.get("value", "")
        kind = str(item.get("type", "text"))
        if kind == "code":
            body = f'<pre class="rpt-pre"><code>{esc(value)}</code></pre>'
        else:
            body = f'<div class="rpt-evidence-text">{esc(value)}</div>'
        out.append(
            '<div class="rpt-evidence-item">'
            f'<div class="rpt-evidence-label">{label}</div>{body}</div>'
        )
    return f'<div class="rpt-evidence-list">{"".join(out)}</div>'


def render_recommendations(recs) -> str:
    if not recs:
        return ""
    out = []
    for r in recs:
        if isinstance(r, str):
            out.append(f'<li class="rpt-rec"><div class="rpt-rec-body"><div class="rpt-rec-text">{esc(r)}</div></div></li>')
            continue
        text = esc(r.get("text", ""))
        priority = str(r.get("priority", "")).strip().lower()
        pri_html = (
            f'<span class="rpt-rec-pri rpt-pri-{priority}">{esc(priority)}</span>'
            if priority in ("high", "medium", "low") else ""
        )
        rationale = r.get("rationale")
        rationale_html = f'<div class="rpt-rec-rationale">{esc(rationale)}</div>' if rationale else ""
        out.append(
            '<li class="rpt-rec">'
            f"{pri_html}"
            f'<div class="rpt-rec-body"><div class="rpt-rec-text">{text}</div>{rationale_html}</div>'
            "</li>"
        )
    return f'<ol class="rpt-recs">{"".join(out)}</ol>'


def render_verification(v) -> str:
    if not v:
        return ""
    if isinstance(v, str):
        return f'<div class="rpt-verify-note">{esc(v)}</div>'

    status = v.get("status")
    status_html = f'<div class="rpt-verify-status">{esc(status)}</div>' if status else ""
    icons = {"pass": "✓", "fail": "✗", "warn": "!", "info": "•"}
    rows = []
    for c in v.get("checks", []):
        if isinstance(c, str):
            result, name, detail = "info", c, ""
        else:
            result = str(c.get("result", "info")).strip().lower()
            if result not in icons:
                result = "info"
            name = c.get("name", "")
            detail = c.get("detail", "")
        detail_html = f'<span class="rpt-check-detail">{esc(detail)}</span>' if detail else ""
        rows.append(
            f'<li class="rpt-check rpt-check-{result}">'
            f'<span class="rpt-check-icon">{icons[result]}</span>'
            f'<span class="rpt-check-name">{esc(name)}</span>{detail_html}</li>'
        )
    checks_html = f'<ul class="rpt-checks">{"".join(rows)}</ul>' if rows else ""
    return status_html + checks_html


# --------------------------------------------------------------------------- #
# Assembly
# --------------------------------------------------------------------------- #

def _embed_json(data) -> str:
    """Serialize data for the <script type="application/json"> island.

    Escapes characters that could break out of the script context.
    """
    text = json.dumps(data, ensure_ascii=False, indent=2)
    return (
        text.replace("<", "\\u003c")
            .replace(">", "\\u003e")
            .replace("&", "\\u0026")
            .replace(" ", "\\u2028")
            .replace(" ", "\\u2029")
    )


def _generated_at(data) -> str:
    if data.get("generatedAt"):
        return esc(data["generatedAt"])
    # Local time, no network, deterministic format.
    return esc(datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z").strip())


def build_fields(data: dict) -> dict:
    """Map report data to the template's placeholder names (all values are HTML)."""
    return {
        "title": esc(data.get("title", "Report")),
        "subtitle": esc(data.get("subtitle", "")),
        "generated_at": _generated_at(data),
        "source_scope": esc(data.get("sourceScope", data.get("scope", "—"))),
        "summary_cards": render_summary_cards(data.get("summaryCards", [])),
        "main_visual": render_component(data.get("mainVisual")),
        "findings": render_findings(data.get("findings", [])),
        "evidence": render_evidence(data.get("evidence")),
        "recommendations": render_recommendations(data.get("recommendations", [])),
        "verification": render_verification(data.get("verification")),
        "embedded_data_json": _embed_json(data),
    }


def fill_template(template: str, fields: dict) -> str:
    """Single-pass placeholder replacement; unknown placeholders are left intact."""
    def repl(match: re.Match) -> str:
        key = match.group(1)
        return fields[key] if key in fields else match.group(0)
    return _PLACEHOLDER_RE.sub(repl, template)


def load_template(path: Path | str = DEFAULT_TEMPLATE) -> str:
    return Path(path).read_text(encoding="utf-8")


def render_report(data: dict, template: str) -> str:
    """Render report ``data`` into a ``template`` string. Returns full HTML."""
    if not isinstance(data, dict):
        raise TypeError("report data must be a JSON object (dict)")
    _reset_component_ids()
    return fill_template(template, build_fields(data))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Render a data-driven HTML report from JSON.",
    )
    parser.add_argument("data", help="Path to report JSON, or '-' for stdin.")
    parser.add_argument("-o", "--output", help="Output HTML path (default: stdout).")
    parser.add_argument(
        "-t", "--template", default=str(DEFAULT_TEMPLATE),
        help="Template HTML path (default: assets/base-report-template.html).",
    )
    parser.add_argument(
        "--validate", action="store_true",
        help="Validate report JSON before rendering.",
    )
    parser.add_argument(
        "--validate-only", action="store_true",
        help="Validate report JSON and exit without rendering.",
    )
    args = parser.parse_args(argv)

    raw = sys.stdin.read() if args.data == "-" else Path(args.data).read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        parser.error(f"invalid JSON in report data: {e}")

    if args.validate or args.validate_only:
        errors = validate_report(data)
        if errors:
            for error in errors:
                print(f"validation error: {error}", file=sys.stderr)
            return 2
        if args.validate_only:
            print("Report data is valid")
            return 0
        print("Report data is valid", file=sys.stderr)

    html_out = render_report(data, load_template(args.template))

    if args.output:
        Path(args.output).write_text(html_out, encoding="utf-8")
        print(f"Wrote {len(html_out):,} bytes to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(html_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
