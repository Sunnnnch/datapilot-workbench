from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from data_workbench.aliasing import DEFAULT_ALIAS_TEXT


BUILTIN_TEMPLATES = {
    "通用时间序列": {
        "version": 2,
        "column_rules": [],
        "formula_rules": [],
        "plot": {
            "x_column": "时间",
            "y_columns": ["电压"],
            "chart_type": "折线图",
            "title": "时间变化",
            "xlabel": "时间",
            "ylabel": "数值",
            "font_family": "Microsoft YaHei",
            "font_size": 12,
            "title_font_size": 14,
            "label_font_size": 12,
            "tick_font_size": 10,
            "legend_font_size": 10,
            "figure_width": 6.8,
            "figure_height": 4.2,
            "export_dpi": 300,
            "export_format": "png",
            "grid": True,
        },
        "plots": [],
        "aliases": DEFAULT_ALIAS_TEXT,
        "use_aliases": True,
    },
    "电压电流功率": {
        "version": 2,
        "column_rules": [],
        "formula_rules": [{"output": "功率", "expression": "{电压} * {电流}"}],
        "plot": {
            "x_column": "时间",
            "y_columns": ["电压"],
            "chart_type": "折线图",
            "title": "电压随时间变化",
            "xlabel": "时间",
            "ylabel": "电压",
            "font_family": "Microsoft YaHei",
            "font_size": 12,
            "title_font_size": 14,
            "label_font_size": 12,
            "tick_font_size": 10,
            "legend_font_size": 10,
            "figure_width": 6.8,
            "figure_height": 4.2,
            "export_dpi": 300,
            "export_format": "png",
            "grid": True,
        },
        "plots": [
            {
                "name": "时间-电压",
                "config": {
                    "x_column": "时间",
                    "y_columns": ["电压"],
                    "chart_type": "折线图",
                    "title": "电压随时间变化",
                    "xlabel": "时间",
                    "ylabel": "电压",
                    "font_family": "Microsoft YaHei",
                    "font_size": 12,
                    "title_font_size": 14,
                    "label_font_size": 12,
                    "tick_font_size": 10,
                    "legend_font_size": 10,
                    "figure_width": 6.8,
                    "figure_height": 4.2,
                    "export_dpi": 300,
                    "export_format": "png",
                    "grid": True,
                },
            },
            {
                "name": "时间-电流",
                "config": {
                    "x_column": "时间",
                    "y_columns": ["电流"],
                    "chart_type": "折线图",
                    "title": "电流随时间变化",
                    "xlabel": "时间",
                    "ylabel": "电流",
                    "font_family": "Microsoft YaHei",
                    "font_size": 12,
                    "title_font_size": 14,
                    "label_font_size": 12,
                    "tick_font_size": 10,
                    "legend_font_size": 10,
                    "figure_width": 6.8,
                    "figure_height": 4.2,
                    "export_dpi": 300,
                    "export_format": "png",
                    "grid": True,
                },
            },
            {
                "name": "时间-功率",
                "config": {
                    "x_column": "时间",
                    "y_columns": ["功率"],
                    "chart_type": "折线图",
                    "title": "功率随时间变化",
                    "xlabel": "时间",
                    "ylabel": "功率",
                    "font_family": "Microsoft YaHei",
                    "font_size": 12,
                    "title_font_size": 14,
                    "label_font_size": 12,
                    "tick_font_size": 10,
                    "legend_font_size": 10,
                    "figure_width": 6.8,
                    "figure_height": 4.2,
                    "export_dpi": 300,
                    "export_format": "png",
                    "grid": True,
                },
            },
        ],
        "aliases": DEFAULT_ALIAS_TEXT,
        "use_aliases": True,
    },
}


def safe_template_name(name: str) -> str:
    return "".join(char if char not in '\\/:*?"<>|' else "_" for char in name.strip()) or "未命名模板"


def list_template_paths(template_dir: Path) -> list[Path]:
    return sorted(template_dir.glob("*.json"))


def read_template(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_template(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def ensure_builtin_templates(template_dir: Path) -> list[Path]:
    created: list[Path] = []
    template_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in BUILTIN_TEMPLATES.items():
        path = template_dir / f"{safe_template_name(name)}.json"
        if path.exists():
            continue
        write_template(path, deepcopy(payload))
        created.append(path)
    return created
