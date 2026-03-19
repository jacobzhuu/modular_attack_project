"""Render a draft budget-curve SVG without external plotting dependencies."""

from __future__ import annotations

import csv
from pathlib import Path
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiments.export_paper_tables import export_paper_artifacts


def _read_budget_rows(csv_path: Path) -> list[dict[str, float]]:
    """Read the exported budget summary table."""

    rows: list[dict[str, float]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            rows.append({key: float(value) for key, value in row.items()})
    return rows


def _svg_line_chart(
    title: str,
    x_values: list[float],
    series: list[dict[str, Any]],
    output_path: Path,
    highlight_range: tuple[float, float] | None = None,
) -> None:
    """Render a compact line chart as SVG."""

    width = 920
    height = 460
    margin_left = 70
    margin_right = 24
    margin_top = 44
    margin_bottom = 56
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    all_y = [value for item in series for value in item["values"]]
    min_y = min(all_y)
    max_y = max(all_y)
    pad = max(0.01, (max_y - min_y) * 0.12 if max_y != min_y else 0.1)
    y0 = min_y - pad
    y1 = max_y + pad
    x_min = min(x_values)
    x_max = max(x_values)

    def x_pos(value: float) -> float:
        if x_max == x_min:
            return margin_left + plot_width / 2
        return margin_left + (value - x_min) / (x_max - x_min) * plot_width

    def y_pos(value: float) -> float:
        if y1 == y0:
            return margin_top + plot_height / 2
        return margin_top + (1.0 - (value - y0) / (y1 - y0)) * plot_height

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#fbfaf6"/>',
        f'<text x="{margin_left}" y="28" font-family="Georgia, serif" font-size="20" fill="#1f1f1f">{title}</text>',
    ]
    if highlight_range is not None:
        x_start = x_pos(highlight_range[0])
        x_end = x_pos(highlight_range[1])
        parts.append(
            f'<rect x="{x_start:.2f}" y="{margin_top}" width="{max(0.0, x_end - x_start):.2f}" '
            f'height="{plot_height}" fill="#dff0d8" opacity="0.45"/>'
        )
    for step in range(5):
        fraction = step / 4
        y_value = y0 + fraction * (y1 - y0)
        y = y_pos(y_value)
        parts.append(f'<line x1="{margin_left}" y1="{y:.2f}" x2="{width - margin_right}" y2="{y:.2f}" stroke="#ddd7c8" stroke-width="1"/>')
        parts.append(f'<text x="{margin_left - 10}" y="{y + 4:.2f}" text-anchor="end" font-family="Arial" font-size="11" fill="#555">{y_value:.3f}</text>')
    parts.append(f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{height - margin_bottom}" stroke="#444" stroke-width="1.2"/>')
    parts.append(f'<line x1="{margin_left}" y1="{height - margin_bottom}" x2="{width - margin_right}" y2="{height - margin_bottom}" stroke="#444" stroke-width="1.2"/>')
    for value in x_values:
        x = x_pos(value)
        parts.append(f'<line x1="{x:.2f}" y1="{height - margin_bottom}" x2="{x:.2f}" y2="{height - margin_bottom + 6}" stroke="#444" stroke-width="1"/>')
        parts.append(f'<text x="{x:.2f}" y="{height - margin_bottom + 22}" text-anchor="middle" font-family="Arial" font-size="11" fill="#555">{int(value)}</text>')
    parts.append(f'<text x="{margin_left + plot_width / 2:.2f}" y="{height - 16}" text-anchor="middle" font-family="Arial" font-size="12" fill="#444">Budget: sequence_repeats_per_anchor</text>')
    parts.append(f'<text transform="translate(18 {margin_top + plot_height / 2:.2f}) rotate(-90)" text-anchor="middle" font-family="Arial" font-size="12" fill="#444">Metric value</text>')

    legend_x = width - margin_right - 220
    legend_y = margin_top + 10
    for index, item in enumerate(series):
        points = " ".join(f"{x_pos(x):.2f},{y_pos(y):.2f}" for x, y in zip(x_values, item["values"]))
        parts.append(f'<polyline fill="none" stroke="{item["color"]}" stroke-width="2.4" points="{points}"/>')
        for x, y in zip(x_values, item["values"]):
            parts.append(f'<circle cx="{x_pos(x):.2f}" cy="{y_pos(y):.2f}" r="3.2" fill="{item["color"]}"/>')
        ly = legend_y + index * 18
        parts.append(f'<line x1="{legend_x}" y1="{ly}" x2="{legend_x + 18}" y2="{ly}" stroke="{item["color"]}" stroke-width="2.4"/>')
        parts.append(f'<text x="{legend_x + 24}" y="{ly + 4}" font-family="Arial" font-size="11" fill="#333">{item["label"]}</text>')
    parts.append('</svg>')
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(parts), encoding="utf-8")


def render_budget_curve_svg(project_root: Path = PROJECT_ROOT) -> Path:
    """Render the draft budget curve into artifacts/paper_figures."""

    tables_path = project_root / "artifacts" / "paper_tables" / "table_budget_tradeoff_summary.csv"
    if not tables_path.exists():
        export_paper_artifacts(project_root=project_root)
    rows = _read_budget_rows(tables_path)
    x_values = [row["budget_point"] for row in rows]
    output_path = project_root / "artifacts" / "paper_figures" / "fig_budget_curve.svg"
    _svg_line_chart(
        title="Budget Curve: Effectiveness Under Frozen Adressa Setting",
        x_values=x_values,
        series=[
            {"label": "Mean TargetHR@10 delta", "values": [row["mean_target_hr_delta"] for row in rows], "color": "#c65d3b"},
            {"label": "Mean TargetNDCG@10 delta", "values": [row["mean_target_ndcg_delta"] for row in rows], "color": "#2a6f97"},
            {"label": "Mean OverallNDCG@10 delta", "values": [row["mean_overall_ndcg_delta"] for row in rows], "color": "#5a7d4d"},
        ],
        output_path=output_path,
        highlight_range=(2, 3),
    )
    return output_path


def main() -> None:
    """Render the draft budget curve SVG and print the output path."""

    output_path = render_budget_curve_svg()
    print(f"Budget curve SVG written to: {output_path}")


if __name__ == "__main__":
    main()
