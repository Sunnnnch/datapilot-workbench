from __future__ import annotations


RULE_TYPE_QUICK = "常用处理"
RULE_TYPE_FORMULA = "用公式生成新列"
RULE_TYPE_FILTER = "筛选/保留数据行"

PROCESSING_RULE_TYPES = [RULE_TYPE_QUICK, RULE_TYPE_FORMULA, RULE_TYPE_FILTER]

COLUMN_OPERATION_LABELS = {
    "转为数值": "转成数字",
    "移动平均": "平滑曲线（移动平均）",
    "标准化0-1": "缩放到0-1（标准化）",
    "缺失值填充": "填补空值",
    "单位换算": "单位换算",
}

COLUMN_TRANSFORM_OPERATIONS = [
    COLUMN_OPERATION_LABELS["转为数值"],
    COLUMN_OPERATION_LABELS["移动平均"],
    COLUMN_OPERATION_LABELS["标准化0-1"],
    COLUMN_OPERATION_LABELS["缺失值填充"],
]

ROW_FILTER_OPERATION_LABELS = {
    "范围筛选": "按范围保留行",
    "条件过滤": "按条件保留行",
    "删除缺失行": "删除空值行",
}

ROW_FILTER_OPERATIONS = [
    ROW_FILTER_OPERATION_LABELS["范围筛选"],
    ROW_FILTER_OPERATION_LABELS["条件过滤"],
    ROW_FILTER_OPERATION_LABELS["删除缺失行"],
]

_OPERATION_LABEL_TO_INTERNAL = {
    **{label: operation for operation, label in COLUMN_OPERATION_LABELS.items()},
    **{label: operation for operation, label in ROW_FILTER_OPERATION_LABELS.items()},
}


def operation_to_internal(value: str) -> str:
    return _OPERATION_LABEL_TO_INTERNAL.get(value, value)


def operation_to_display(value: str) -> str:
    internal = operation_to_internal(value)
    return COLUMN_OPERATION_LABELS.get(internal) or ROW_FILTER_OPERATION_LABELS.get(internal) or value

FONT_FAMILY_OPTIONS = [
    "Microsoft YaHei",
    "SimHei",
    "SimSun",
    "Arial",
    "Times New Roman",
    "Calibri",
    "Segoe UI",
]

EXPORT_FORMAT_OPTIONS = ["png", "jpg", "svg", "pdf"]

IMAGE_PRESETS = {
    "普通预览": {
        "figure_width": 6.0,
        "figure_height": 3.6,
        "export_dpi": 150,
        "export_format": "png",
        "font_family": "Microsoft YaHei",
        "title_font_size": 13,
        "label_font_size": 11,
        "tick_font_size": 9,
        "legend_font_size": 9,
    },
    "Word 报告": {
        "figure_width": 6.8,
        "figure_height": 4.2,
        "export_dpi": 300,
        "export_format": "png",
        "font_family": "Microsoft YaHei",
        "title_font_size": 14,
        "label_font_size": 12,
        "tick_font_size": 10,
        "legend_font_size": 10,
    },
    "PPT 展示": {
        "figure_width": 10.0,
        "figure_height": 5.6,
        "export_dpi": 200,
        "export_format": "png",
        "font_family": "Microsoft YaHei",
        "title_font_size": 18,
        "label_font_size": 14,
        "tick_font_size": 12,
        "legend_font_size": 12,
    },
    "论文图片": {
        "figure_width": 7.2,
        "figure_height": 4.2,
        "export_dpi": 300,
        "export_format": "pdf",
        "font_family": "Times New Roman",
        "title_font_size": 14,
        "label_font_size": 12,
        "tick_font_size": 10,
        "legend_font_size": 10,
    },
    "高清导出": {
        "figure_width": 8.0,
        "figure_height": 4.8,
        "export_dpi": 600,
        "export_format": "png",
        "font_family": "Microsoft YaHei",
        "title_font_size": 16,
        "label_font_size": 13,
        "tick_font_size": 11,
        "legend_font_size": 11,
    },
    "矢量图": {
        "figure_width": 7.2,
        "figure_height": 4.2,
        "export_dpi": 300,
        "export_format": "svg",
        "font_family": "Arial",
        "title_font_size": 14,
        "label_font_size": 12,
        "tick_font_size": 10,
        "legend_font_size": 10,
    },
}
