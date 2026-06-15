"""
MappingEngine
─────────────
Applies a user-supplied { source_header: destination_field } mapping dict
to a raw DataFrame, producing a normalised DataFrame ready for validation.

Reuses from excel_import/utils.py:
  - hoja_excel_a_dataframe()
  - eliminar_filtros_excel()
"""
import os
from typing import Optional

import pandas as pd

from excel_import.utils import hoja_excel_a_dataframe, eliminar_filtros_excel
from ..domain.entities import MappingSpec


class MappingEngine:
    """
    Single responsibility: rename + filter DataFrame columns according to
    the user-confirmed mapping dict.
    """

    def apply(self, df: pd.DataFrame,
              mapping: dict,
              destination_fields: list) -> tuple:
        """
        Args:
            df:                 Raw DataFrame with source headers as columns.
            mapping:            { source_header: destination_field }
            destination_fields: All fields expected by the template
                                (from TemplateField.destination_field queryset).

        Returns:
            (mapped_df: pd.DataFrame, spec: MappingSpec)
        """
        # Build case-insensitive lookup: lowercase_col -> real_col_name
        col_lower = {c.lower().strip(): c for c in df.columns}

        resolved: dict = {}
        for src, dst in mapping.items():
            key = src.lower().strip()
            real_col = col_lower.get(key) or col_lower.get(src.strip())
            if real_col:
                resolved[real_col] = dst

        # Rename matched columns
        df_mapped = df.rename(columns=resolved)

        # Add empty columns for destination fields absent from the mapping
        cols_present = set(df_mapped.columns)
        for dst_field in destination_fields:
            if dst_field not in cols_present:
                df_mapped[dst_field] = ''

        # Keep only destination fields in the declared order
        df_mapped = df_mapped[[f for f in destination_fields if f in df_mapped.columns]]

        mapped_dests = set(resolved.values())
        spec = MappingSpec(
            mapping=resolved,
            unmapped_sources=[c for c in df.columns if c not in resolved],
            unmapped_destinations=[d for d in destination_fields if d not in mapped_dests],
        )
        return df_mapped, spec

    def load_dataframe(self, file_path: str,
                       sheet_name: Optional[str],
                       header_row_index: int,
                       file_type: str) -> pd.DataFrame:
        """
        Load the FULL DataFrame from the stored file.
        Called by ImportExecutor before apply().
        """
        if file_type == 'excel':
            clean_path = eliminar_filtros_excel(file_path)
            return hoja_excel_a_dataframe(clean_path, sheet_name, header_row_index)
        elif file_type == 'csv':
            for enc in ('utf-8-sig', 'latin-1', 'cp1252'):
                try:
                    return pd.read_csv(file_path, encoding=enc).fillna('')
                except Exception:
                    continue
            raise ValueError(f"Cannot read CSV: {file_path}")
        elif file_type in ('txt', 'tsv'):
            for enc in ('utf-8', 'latin-1', 'cp1252'):
                try:
                    return pd.read_csv(file_path, sep='\t', encoding=enc).fillna('')
                except Exception:
                    continue
            raise ValueError(f"Cannot read TXT/TSV: {file_path}")
        else:
            raise ValueError(f"Unsupported file_type: {file_type}")
