from __future__ import annotations

from typing import Any

from fpdf import FPDF

CATEGORY_ICONS: dict[str, str] = {
    "Platform": "🖥️",
    "Frontend": "🎨",
    "Backend": "⚙️",
    "Database": "🗄️",
    "Authentication": "🔐",
    "Payments": "💳",
    "Notifications": "🔔",
    "Search": "🔍",
    "Analytics": "📊",
    "Deployment": "🚀",
    "Infrastructure": "☁️",
    "Database Hosting": "💾",
    "CI/CD": "🔄",
}

_UNICODE_REPLACEMENTS: dict[str, str] = {
    "—": "-",
    "–": "-",
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "…": "...",
    "•": "-",
    "→": "->",
    "✓": "[x]",
    "\u00a0": " ",
}


def _to_latin1(text: str) -> str:
    """Normalize common typography and strip characters unsupported by core PDF fonts."""
    out = text
    for src, dst in _UNICODE_REPLACEMENTS.items():
        out = out.replace(src, dst)
    return out.encode("latin-1", errors="ignore").decode("latin-1")


def _escape_md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _format_details(entry: dict[str, Any]) -> str:
    details = entry.get("details")
    if not isinstance(details, dict):
        return ""
    parts: list[str] = []
    for label, key in (
        ("Credentials", "credentials"),
        ("APIs", "apis"),
        ("Libraries", "libraries"),
        ("Services", "services"),
    ):
        items = details.get(key)
        if isinstance(items, list) and items:
            parts.append(f"{label}: {', '.join(str(item) for item in items)}")
    return "; ".join(parts)


def _normalize_guide(guide: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(guide, dict):
        return None
    return {
        "projectStructure": list(guide.get("projectStructure") or guide.get("project_structure") or []),
        "implementationSteps": list(
            guide.get("implementationSteps") or guide.get("implementation_steps") or []
        ),
        "envVars": list(guide.get("envVars") or guide.get("env_vars") or []),
        "deploymentSteps": list(guide.get("deploymentSteps") or guide.get("deployment_steps") or []),
    }


def generate_markdown(
    idea: str,
    architecture: list[dict[str, Any]],
    guide: dict[str, Any] | None = None,
) -> str:
    """Generate a downloadable Markdown architecture blueprint."""
    lines: list[str] = [
        "# Architecture Blueprint",
        "",
        f"> **Project:** {idea or 'Untitled Project'}",
        "",
        "## Technology Stack",
        "",
        "| Category | Selection | Details |",
        "|----------|-----------|----------|",
    ]

    for entry in architecture:
        category = str(entry.get("category") or "Other")
        selection = str(entry.get("selection") or "")
        icon = CATEGORY_ICONS.get(category, "📦")
        details = _format_details(entry) or "—"
        lines.append(
            f"| {icon} {_escape_md_cell(category)} | {_escape_md_cell(selection)} | {_escape_md_cell(details)} |"
        )

    normalized_guide = _normalize_guide(guide)
    if normalized_guide:
        project_structure = normalized_guide["projectStructure"]
        implementation_steps = normalized_guide["implementationSteps"]
        env_vars = normalized_guide["envVars"]
        deployment_steps = normalized_guide["deploymentSteps"]

        lines.extend(
            [
                "",
                "## Project Structure",
                "",
                "```",
                *[str(p) for p in project_structure],
                "```",
                "",
                "## Implementation Steps",
                "",
            ]
        )
        for step in implementation_steps:
            if isinstance(step, dict):
                num = step.get("step", "")
                title = step.get("title", "")
                desc = step.get("description", "")
                lines.append(f"{num}. **{title}** — {desc}")
        if env_vars:
            lines.extend(
                [
                    "",
                    "## Environment Variables",
                    "",
                    "```env",
                    *[str(v) for v in env_vars],
                    "```",
                ]
            )
        if deployment_steps:
            lines.extend(["", "## Deployment", ""])
            for idx, item in enumerate(deployment_steps, start=1):
                lines.append(f"{idx}. {item}")

    return "\n".join(lines) + "\n"


def generate_pdf(
    idea: str,
    architecture: list[dict[str, Any]],
    guide: dict[str, Any] | None = None,
) -> bytes:
    """Generate a downloadable PDF blueprint using pure-Python fpdf2."""
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(15, 15, 15)
    pdf.add_page()

    # Title & Idea
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(26, 26, 46)
    pdf.cell(0, 10, "Architecture Blueprint", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(90, 90, 110)
    pdf.multi_cell(0, 6, _to_latin1(idea or "Untitled Project"))
    pdf.ln(5)

    # Technology Stack table
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(26, 26, 46)
    pdf.cell(0, 8, "Technology Stack", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)

    col_widths = (42.0, 50.0, 88.0)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(240, 240, 246)
    pdf.set_draw_color(210, 210, 220)
    pdf.cell(col_widths[0], 7, "Category", border=1, fill=True)
    pdf.cell(col_widths[1], 7, "Selection", border=1, fill=True)
    pdf.cell(col_widths[2], 7, "Details", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 9)
    for entry in architecture:
        category = _to_latin1(str(entry.get("category") or "Other"))
        selection = _to_latin1(str(entry.get("selection") or ""))
        details = _to_latin1(_format_details(entry) or "-")

        x_start = pdf.get_x()
        y_start = pdf.get_y()
        # Compute wrapped line counts to align row height cleanly
        line_counts: list[int] = []
        for w, txt in zip(col_widths, (category, selection, details), strict=True):
            dry_lines = pdf.multi_cell(w - 2, 5, txt, dry_run=True, output="LINES")
            count = len(dry_lines) if isinstance(dry_lines, list) else 1
            line_counts.append(max(1, count))
        row_height = max(line_counts) * 5 + 2

        if y_start + row_height > pdf.page_break_trigger:
            pdf.add_page()
            x_start = pdf.get_x()
            y_start = pdf.get_y()

        pdf.rect(x_start, y_start, col_widths[0], row_height)
        pdf.rect(x_start + col_widths[0], y_start, col_widths[1], row_height)
        pdf.rect(x_start + col_widths[0] + col_widths[1], y_start, col_widths[2], row_height)

        pdf.set_xy(x_start + 1, y_start + 1)
        pdf.multi_cell(col_widths[0] - 2, 5, category)
        pdf.set_xy(x_start + col_widths[0] + 1, y_start + 1)
        pdf.set_font("Helvetica", "B", 9)
        pdf.multi_cell(col_widths[1] - 2, 5, selection)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_xy(x_start + col_widths[0] + col_widths[1] + 1, y_start + 1)
        pdf.multi_cell(col_widths[2] - 2, 5, details)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_xy(x_start, y_start + row_height)

    normalized_guide = _normalize_guide(guide)
    if normalized_guide:
        project_structure = normalized_guide["projectStructure"]
        implementation_steps = normalized_guide["implementationSteps"]
        env_vars = normalized_guide["envVars"]
        deployment_steps = normalized_guide["deploymentSteps"]

        if project_structure:
            pdf.ln(6)
            pdf.set_font("Helvetica", "B", 13)
            pdf.set_text_color(26, 26, 46)
            pdf.cell(0, 8, "Project Structure", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Courier", "", 8.5)
            pdf.set_fill_color(245, 245, 250)
            pdf.multi_cell(0, 4.5, _to_latin1("\n".join(str(p) for p in project_structure)), fill=True)

        if implementation_steps:
            pdf.ln(6)
            pdf.set_font("Helvetica", "B", 13)
            pdf.cell(0, 8, "Implementation Steps", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 9.5)
            for step in implementation_steps:
                if not isinstance(step, dict):
                    continue
                line = _to_latin1(
                    f"{step.get('step', '')}. {step.get('title', '')} - {step.get('description', '')}"
                )
                pdf.multi_cell(0, 5, line)
                pdf.ln(1)

        if env_vars:
            pdf.ln(4)
            pdf.set_font("Helvetica", "B", 13)
            pdf.cell(0, 8, "Environment Variables", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Courier", "", 8.5)
            pdf.set_fill_color(245, 245, 250)
            pdf.multi_cell(0, 4.5, _to_latin1("\n".join(str(v) for v in env_vars)), fill=True)

        if deployment_steps:
            pdf.ln(6)
            pdf.set_font("Helvetica", "B", 13)
            pdf.cell(0, 8, "Deployment", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 9.5)
            for idx, item in enumerate(deployment_steps, start=1):
                pdf.multi_cell(0, 5, _to_latin1(f"{idx}. {item}"))
                pdf.ln(1)

    output = pdf.output()
    return bytes(output)
