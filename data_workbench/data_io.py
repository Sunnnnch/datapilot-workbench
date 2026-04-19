from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

import pandas as pd
from charset_normalizer import from_bytes


SUPPORTED_EXTENSIONS = {".csv", ".txt", ".tsv", ".xlsx", ".xls"}


class DataReadError(RuntimeError):
    pass


def discover_data_files(paths: Iterable[str | Path]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and child.suffix.lower() in SUPPORTED_EXTENSIONS:
                    files.append(child)
        elif path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(path)
    return files


def detect_encoding(path: str | Path, sample_size: int = 128_000) -> str:
    raw = Path(path).read_bytes()[:sample_size]
    if not raw:
        return "utf-8"
    result = from_bytes(raw).best()
    if result and result.encoding:
        return result.encoding
    return "utf-8-sig"


def detect_delimiter(path: str | Path, encoding: str) -> str | None:
    suffix = Path(path).suffix.lower()
    if suffix == ".tsv":
        return "\t"

    sample = Path(path).read_text(encoding=encoding, errors="replace")[:8192]
    if not sample.strip():
        return ","

    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=[",", "\t", ";", "|", " "])
        if dialect.delimiter == " ":
            return r"\s+"
        return dialect.delimiter
    except csv.Error:
        if suffix == ".txt":
            return r"\s+"
        return None


def list_excel_sheets(path: str | Path) -> list[str]:
    suffix = Path(path).suffix.lower()
    if suffix not in {".xlsx", ".xls"}:
        return []
    return pd.ExcelFile(path).sheet_names


def read_table(path: str | Path, sheet_name: str | int | None = 0) -> pd.DataFrame:
    path = Path(path)
    suffix = path.suffix.lower()

    try:
        if suffix in {".xlsx", ".xls"}:
            df = pd.read_excel(path, sheet_name=sheet_name if sheet_name is not None else 0)
        elif suffix in {".csv", ".txt", ".tsv"}:
            encoding = detect_encoding(path)
            delimiter = detect_delimiter(path, encoding)
            df = _read_delimited(path, encoding, delimiter)
        else:
            raise DataReadError(f"不支持的文件类型: {path.suffix}")
    except Exception as exc:  # noqa: BLE001 - convert low-level reader errors to UI-facing text
        raise DataReadError(f"读取失败: {path.name}，原因: {exc}") from exc

    df = df.dropna(axis=1, how="all")
    return df


def _read_delimited(path: Path, encoding: str, delimiter: str | None) -> pd.DataFrame:
    attempts = []
    if delimiter:
        attempts.append({"sep": delimiter, "engine": "python"})
    attempts.append({"sep": None, "engine": "python"})
    attempts.append({"sep": r"\s+", "engine": "python"})

    last_error: Exception | None = None
    for kwargs in attempts:
        try:
            return pd.read_csv(path, encoding=encoding, **kwargs)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise DataReadError(str(last_error) if last_error else "无法识别文本分隔符")


def export_dataframe(df: pd.DataFrame, output_path: str | Path) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = output_path.suffix.lower()
    if suffix == ".xlsx":
        df.to_excel(output_path, index=False)
    elif suffix == ".csv":
        df.to_csv(output_path, index=False, encoding="utf-8-sig")
    else:
        raise ValueError("导出文件只支持 .xlsx 或 .csv")
