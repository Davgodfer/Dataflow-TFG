"""
HeaderDetectionService
─────────────────────
Reads a file, scans up to MAX_HEADER_SCAN_ROWS rows of each visible sheet,
scores them against optional column hints, and returns a FilePreview entity.

Reuses from excel_import/utils.py:
  - obtener_hojas_visibles_rapido()
  - eliminar_filtros_excel()
  - hoja_excel_a_dataframe()
"""
import os
import csv as csv_mod
from typing import Optional

import pandas as pd

from excel_import.utils import (
    hoja_excel_a_dataframe,
    obtener_hojas_visibles_rapido,
    eliminar_filtros_excel,
)
from ..domain.entities import FilePreview
from ..domain.exceptions import HeaderDetectionError, UnsupportedFileFormat

PREVIEW_ROW_COUNT = 5
MAX_HEADER_SCAN_ROWS = 20


class HeaderDetectionService:
    """
    READ-ONLY service — does not write to the database.
    Returns a FilePreview dataclass ready for the API response.
    """

    def detect(self, file_path: str,
               required_hints: Optional[list] = None) -> FilePreview:
        """
        Args:
            file_path:      Absolute path to the saved uploaded file.
            required_hints: Column names to score sheets by (from TemplateField.source_header).
                            When None, picks the first row that looks like headers.
        """
        ext = os.path.splitext(file_path)[1].lower()
        if ext in ('.xlsx', '.xlsm', '.xls'):
            return self._detect_excel(file_path, required_hints)
        elif ext == '.csv':
            return self._detect_csv(file_path)
        elif ext in ('.txt', '.tsv'):
            return self._detect_txt(file_path)
        else:
            raise UnsupportedFileFormat(f"Unsupported extension: {ext}")

    # ------------------------------------------------------------------ Excel
    def _detect_excel(self, file_path: str, required_hints: Optional[list]) -> FilePreview:
        warnings = []
        clean_path = eliminar_filtros_excel(file_path)

        # Fast sheet list (reads ZIP XML, no openpyxl overhead)
        visible_sheets = obtener_hojas_visibles_rapido(clean_path)

        try:
            xl = pd.ExcelFile(clean_path, engine='python_calamine')
        except Exception:
            xl = pd.ExcelFile(clean_path)

        if not visible_sheets:
            visible_sheets = xl.sheet_names
            warnings.append("Could not detect hidden sheets; using all sheets.")

        best_sheet = None
        best_row_idx = 0
        best_headers = []
        max_score = -1

        for sheet in visible_sheets:
            try:
                df_head = xl.parse(sheet, header=None, nrows=MAX_HEADER_SCAN_ROWS)
            except Exception:
                continue

            for i in range(len(df_head)):
                row = df_head.iloc[i].fillna('').astype(str).str.strip().tolist()
                non_empty = sum(1 for c in row if c and c.lower() != 'nan')
                if required_hints:
                    hints_lower = {h.lower() for h in required_hints}
                    score = sum(1 for c in row if c.lower() in hints_lower)
                else:
                    score = non_empty

                if score > max_score and non_empty >= 2:
                    max_score = score
                    best_sheet = sheet
                    best_row_idx = i
                    best_headers = [c for c in row if c and c.lower() != 'nan']

        if not best_sheet:
            raise HeaderDetectionError(
                "No readable header row found. "
                "Ensure the file has at least two non-empty column names."
            )

        df = hoja_excel_a_dataframe(clean_path, best_sheet, best_row_idx)
        headers = list(df.columns)
        preview = df.head(PREVIEW_ROW_COUNT).fillna('').to_dict(orient='records')

        return FilePreview(
            detected_headers=headers,
            preview_rows=preview,
            sheet_name=best_sheet,
            header_row_index=best_row_idx,
            total_rows_estimate=len(df),
            file_type='excel',
            warnings=warnings,
        )

    # ------------------------------------------------------------------ CSV
    def _detect_csv(self, file_path: str) -> FilePreview:
        for enc in ('utf-8-sig', 'latin-1', 'cp1252'):
            try:
                df = pd.read_csv(file_path, nrows=PREVIEW_ROW_COUNT + 1, encoding=enc)
                break
            except Exception:
                continue
        else:
            raise HeaderDetectionError("Cannot read CSV file with any known encoding.")

        headers = list(df.columns)
        preview = df.head(PREVIEW_ROW_COUNT).fillna('').to_dict(orient='records')

        with open(file_path, encoding='utf-8-sig', errors='replace') as f:
            total = sum(1 for _ in f) - 1

        return FilePreview(
            detected_headers=headers,
            preview_rows=preview,
            sheet_name=None,
            header_row_index=0,
            total_rows_estimate=max(total, 0),
            file_type='csv',
        )

    # ------------------------------------------------------------------ TXT/TSV
    def _detect_txt(self, file_path: str) -> FilePreview:
        for enc in ('utf-8', 'latin-1', 'cp1252'):
            try:
                with open(file_path, encoding=enc, newline='') as f:
                    reader = csv_mod.DictReader(f, delimiter='\t')
                    headers = list(reader.fieldnames or [])
                    preview = []
                    for row, _ in zip(reader, range(PREVIEW_ROW_COUNT)):
                        preview.append(dict(row))
                break
            except Exception:
                continue
        else:
            raise HeaderDetectionError("Cannot read TXT/TSV file.")

        with open(file_path, encoding='utf-8', errors='replace') as f:
            total = sum(1 for _ in f) - 1

        return FilePreview(
            detected_headers=headers,
            preview_rows=preview,
            sheet_name=None,
            header_row_index=0,
            total_rows_estimate=max(total, 0),
            file_type='txt',
        )
