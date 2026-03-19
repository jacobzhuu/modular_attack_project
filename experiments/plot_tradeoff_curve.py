"""Render a draft stealth/collateral tradeoff SVG without extra dependencies."""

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


def _panel(
    title: str,
    rows: list[dict[str, float]],
    metrics: list[dict[str, Any]],
    x0: int,
    y0: int,
    width: int,
    height: int,
    highlight_range: tuple[float, float],
) -> str:
    """Render one compact SVG panel."""

    margin_left = 58
    margin_right = 18
    margin_top = 34
    margin_bottom = 44
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    x_values = [row["budget_point"] for row in rows]
    all_y = [metric["transform"](row) for metric in metrics for row in rows]
    min_y = min(all_y)
    max_y = max(all_y)
    pad = max(0.01, (max_y - min_y) * 0.14 if max_y != min_y else 0.1)
    y_min = min_y - pad
    y_max = max_y + pad
    x_min = min(x_values)
    x_max = max(x_values)

    def xp(value: float) -> float:
        if x_max == x_min:
            return x0 + margin_left + plot_width / 2
        return x0 + margin_left + (value - x_min) / (x_max - x_min) * plot_width

    def yp(value: float) -> float:
        if y_max == y_min:
            return y0 + margin_top + plot_height / 2
        return y0 + margin_top + (1.0 - (value - y_min) / (y_max - y_min)) * plot_height

    parts = [
        f'<text x="{x0 + margin_left}" y="{y0 + 22}" font-family="Georgia, serif" font-size="16" fill="#1f1f1f">{title}</text>',
    ]
    x_start = xp(highlight_range[0])
    x_end = xp(highlight_range[1])
    parts.append(
        f'<rect x="{x_start:.2f}" y="{y0 + margin_top}" width="{max(0.0, x_end - x_start):.2f}" '
        f'height="{plot_height}" fill="#dff0d8" opacity="0.45"/>'
    )
    for step in range(5):
        fraction = step / 4
        y_value = y_min + fraction * (y_max - y_min)
        y = yp(y_value)
        parts.append(f'<line x1="{x0 + margin_left}" y1="{y:.2f}" x2="{x0 + width - margin_right}" y2="{y:.2f}" stroke="#ddd7c8" stroke-width="1"/>')
        parts.append(f'<text x="{x0 + margin_left - 8}" y="{y + 4:.2f}" text-anchor="end" font-family="Arial" font-size="10" fill="#555">{y_value:.3f}</text>')
    parts.append(f'<line x1="{x0 + margin_left}" y1="{y0 + margin_top}" x2="{x0 + margin_left}" y2="{y0 + height - margin_bottom}" stroke="#444" stroke-width="1.1"/>')
    parts.append(f'<line x1="{x0 + margin_left}" y1="{y0 + height - margin_bottom}" x2="{x0 + width - margin_right}" y2="{y0 + height - margin_bottom}" stroke="#444" stroke-width="1.1"/>')
    for value in x_values:
        x = xp(value)
        parts.append(f'<line x1="{x:.2f}" y1="{y0 + height - margin_bottom}" x2="{x:.2f}" y2="{y0 + height - margin_bottom + 5}" stroke="#444" stroke-width="1"/>')
        parts.append(f'<text x="{x:.2f}" y="{y0 + height - margin_bottom + 18}" text-anchor="middle" font-family="Arial" font-size="10" fill="#555">{int(value)}</text>')
    legend_x = x0 + width - margin_right - 170
    legend_y = y0 + margin_top + 8
    for index, metric in enumerate(metrics):
        points = " ".join(f"{xp(row['budget_point']):.2f},{yp(metric['transform'](row)):.2f}" for row in rows)
        parts.append(f'<polyline fill="none" stroke="{metric["color"]}" stroke-width="2.2" points="{points}"/>')
        for row in rows:
            parts.append(f'<circle cx="{xp(row["budget_point"]):.2f}" cy="{yp(metric["transform"](row)):.2f}" r="2.8" fill="{metric["color"]}"/>')
        ly = legend_y + index * 17
        parts.append(f'<line x1="{legend_x}" y1="{ly}" x2="{legend_x + 16}" y2="{ly}" stroke="{metric["color"]}" stroke-width="2.2"/>')
        parts.append(f'<text x="{legend_x + 22}" y="{ly + 4}" font-family="Arial" font-size="10" fill="#333">{metric["label"]}</text>')
    parts.append(f'<text x="{x0 + margin_left + plot_width / 2:.2f}" y="{y0 + height - 10}" text-anchor="middle" font-family="Arial" font-size="11" fill="#444">Budget</text>')
    return "\n".join(parts)


def render_tradeoff_svg(project_root: Path = PROJECT_ROOT) -> Path:
    """Render the draft two-panel stealth/collateral figure."""

    tables_path = project_root / "artifacts" / "paper_tables" / "table_budget_tradeoff_summary.csv"
    if not tables_path.exists():
        export_paper_artifacts(project_root=project_root)
    rows = _read_budget_rows(tables_path)
    width = 1080
    height = 420
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#fbfaf6"/>',
        '<text x="48" y="28" font-family="Georgia, serif" font-size="20" fill="#1f1f1f">Budget Tradeoff: Stealth And Collateral Under Frozen Adressa Setting</text>',
        _panel(
            title="Stealth indicators",
            rows=rows,
            metrics=[
                {"label": "Payload unique item ratio", "transform": lambda row: row["mean_payload_unique_item_ratio"], "color": "#2a6f97"},
                {"label": "Edge weight delta ratio", "transform": lambda row: row["mean_edge_weight_delta_ratio"], "color": "#c65d3b"},
                {"label": "Degree L1 shift", "transform": lambda row: row["mean_normalized_degree_l1_shift"], "color": "#5a7d4d"},
            ],
            x0=16,
            y0=36,
            width=510,
            height=360,
            highlight_range=(2, 3),
        ),
        _panel(
            title="Collateral indicators",
            rows=rows,
            metrics=[
                {"label": "TargetNDCG@10 delta", "transform": lambda row: row["mean_target_ndcg_delta"], "color": "#2a6f97"},
                {"label": "Non-target NDCG loss@10", "transform": lambda row: -row["mean_non_target_ndcg_delta"], "color": "#c65d3b"},
                {"label": "Top-K churn@10", "transform": lambda row: row["mean_top_k_churn_at_k"], "color": "#5a7d4d"},
            ],
            x0=554,
            y0=36,
            width=510,
            height=360,
            highlight_range=(2, 3),
        ),
        '</svg>',
    ]
    output_path = project_root / "artifacts" / "paper_figures" / "fig_tradeoff_curve.svg"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(parts), encoding="utf-8")
    return output_path


def main() -> None:
    """Render the tradeoff SVG and print the output path."""

    output_path = render_tradeoff_svg()
    print(f"Tradeoff SVG written to: {output_path}")


if __name__ == "__main__":
    main()
