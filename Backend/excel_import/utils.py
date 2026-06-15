"""
Only the standalone functions needed by ingestion_engine are included here.
Model-dependent functions (buscar_empresa_id_por_nombre, buscar_mca_por_PN_Alias,
"""
import os
import csv
import shutil
import logging
import tempfile
import time
import zipfile
from datetime import datetime, timedelta
from typing import IO
from xml.etree import ElementTree as ET

import pandas as pd
import psycopg2
import python_calamine
from decouple import config
from openpyxl import load_workbook

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# File cleanup
# ═══════════════════════════════════════════════════════════════════════════════
def limpiar_archivos_temporales_antiguos(dias_antiguedad: int = 7):
    """
    Deletes temporary folders/files older than `dias_antiguedad` days
    inside MEDIA_ROOT/temp_uploads.
    """
    from django.conf import settings

    try:
        temp_uploads_dir = os.path.join(settings.MEDIA_ROOT, 'temp_uploads')
        if not os.path.exists(temp_uploads_dir):
            return

        fecha_limite = datetime.now() - timedelta(days=dias_antiguedad)
        for item in os.listdir(temp_uploads_dir):
            item_path = os.path.join(temp_uploads_dir, item)
            try:
                item_mtime = datetime.fromtimestamp(os.path.getmtime(item_path))
                if item_mtime < fecha_limite:
                    if os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                    else:
                        os.remove(item_path)
            except Exception as e:
                logger.warning(f"Could not delete {item_path}: {e}")
    except Exception as e:
        logger.error(f"Error during temp file cleanup: {e}")

# ═══════════════════════════════════════════════════════════════════════════════
# Excel filter removal
# ═══════════════════════════════════════════════════════════════════════════════
def eliminar_filtros_excel(file_path: str) -> str:
    """
    Removes AutoFilter and unhides rows in .xlsx/.xlsm files.
    Returns path to a temp file (or original if no changes needed).
    """
    try:
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in ('.xlsx', '.xlsm'):
            return file_path

        wb = load_workbook(file_path)
        modificado = False

        for sheet in wb.worksheets:
            if sheet.auto_filter and sheet.auto_filter.ref:
                sheet.auto_filter.ref = None
                modificado = True
            for row_idx in sheet.row_dimensions:
                if sheet.row_dimensions[row_idx].hidden:
                    sheet.row_dimensions[row_idx].hidden = False
                    modificado = True

        if modificado:
            temp_fd, temp_path = tempfile.mkstemp(suffix=ext)
            os.close(temp_fd)
            wb.save(temp_path)
            wb.close()
            return temp_path
        else:
            wb.close()
            return file_path
    except Exception as e:
        logger.warning(f"Could not remove Excel filters: {e}")
        return file_path

# ═══════════════════════════════════════════════════════════════════════════════
# Fast visible sheet detection (reads ZIP XML, no openpyxl overhead)
# ═══════════════════════════════════════════════════════════════════════════════
def obtener_hojas_visibles_rapido(file_path: str) -> list | None:
    """
    Returns list of visible sheet names for .xlsx/.xlsm.
    Returns None for .xls/.xlsb (caller should fall back to all sheets).
    """
    try:
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in ('.xlsx', '.xlsm'):
            return None

        with zipfile.ZipFile(file_path, 'r') as zip_file:
            workbook_xml = zip_file.read('xl/workbook.xml')
            root = ET.fromstring(workbook_xml)
            ns = {'main': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            sheets = root.findall('.//main:sheet', ns)

            hojas_visibles = []
            for sheet in sheets:
                name = sheet.get('name')
                state = sheet.get('state', 'visible')
                if state not in ('hidden', 'veryHidden'):
                    hojas_visibles.append(name)

            return hojas_visibles if hojas_visibles else None
    except Exception as e:
        logger.warning(f"Fast sheet detection failed: {e}")
        return None

# ═══════════════════════════════════════════════════════════════════════════════
# Excel sheet → DataFrame (python_calamine for speed)
# ═══════════════════════════════════════════════════════════════════════════════
def hoja_excel_a_dataframe(
    file_path: str,
    hoja_nombre: str,
    fila_cabeceras: int = 0,
    columnas_a_entero: list = None,
) -> pd.DataFrame:
    """
    Reads a single Excel sheet into a pandas DataFrame using python_calamine.
    """
    if columnas_a_entero is None:
        columnas_a_entero = []

    if not os.path.exists(file_path):
        raise FileNotFoundError(f'File not found: "{file_path}"')

    with open(file_path, "rb") as file:
        workbook = python_calamine.CalamineWorkbook.from_filelike(file)
        sheet = workbook.get_sheet_by_name(hoja_nombre)
        if sheet is None:
            raise ValueError(f'Sheet "{hoja_nombre}" does not exist.')

        data = sheet.to_python()
        if not data or fila_cabeceras >= len(data):
            return pd.DataFrame()

        headers = list(map(str, data[fila_cabeceras]))
        registros = data[fila_cabeceras + 1:]

        df = pd.DataFrame(registros, columns=headers)
        df = df.dropna(how='all')

        for col in columnas_a_entero:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce').dropna().astype(int)

        return df

# ═══════════════════════════════════════════════════════════════════════════════
# DataFrame → temp CSV
# ═══════════════════════════════════════════════════════════════════════════════
def df_a_csv_temporal(df: pd.DataFrame) -> str:
    """Writes DataFrame to a temp CSV file. Returns the file path."""
    temp = tempfile.NamedTemporaryFile(
        mode="w+", delete=False, suffix=".csv", encoding="utf-8"
    )
    df.to_csv(temp.name, index=False, header=True)
    temp.close()
    return temp.name

# ═══════════════════════════════════════════════════════════════════════════════
# PostgreSQL COPY import (dynamic columns)
# ═══════════════════════════════════════════════════════════════════════════════
def importar_staging_con_copy(ruta_csv: str, tabla_destino: str, db_params: dict):
    """
    Imports a CSV file into a PostgreSQL staging table via COPY.

    IMPORTANT: This version reads the CSV header to determine columns

    Steps:
      1. DELETE FROM staging table
      2. COPY FROM STDIN WITH CSV HEADER
      3. Verify row count

    Args:
        ruta_csv:       Absolute path to the CSV file.
        tabla_destino:  Target staging table name (e.g. "EstructuraSNT_staging").
        db_params:      psycopg2 connection parameters dict.
"""
    conn = psycopg2.connect(**db_params)
    cur = conn.cursor()

    schema = config('DB_SCHEMA', default='public')
    cur.execute(f"SET search_path TO {schema},public;")

    # Read header from CSV to build dynamic column list
    with open(ruta_csv, "r", encoding="utf-8") as f:
        header_line = f.readline().strip()
    campos = [col.strip().strip('"') for col in header_line.split(',')]
    columnas_sql = ', '.join(f'"{col}"' for col in campos)

    logger.info(f"COPY to '{tabla_destino}' | Columns: {columnas_sql[:200]}")

    try:
        # Verify the table exists before attempting DELETE + COPY
        cur.execute("SELECT to_regclass(%s)::text", [f'{schema}.{tabla_destino}'])
        table_oid = cur.fetchone()[0]
        if table_oid is None:
            raise ValueError(
                f"La tabla '{tabla_destino}' no existe en el esquema '{schema}'. "
                f"Ejecute el comando de provisioning o cree la tabla antes de importar."
            )

        cur.execute(f'DELETE FROM "{tabla_destino}";')
        logger.info(f"Staging table '{tabla_destino}' cleared")

        with open(ruta_csv, "r", encoding="utf-8") as f:
            cur.copy_expert(
                f'COPY "{tabla_destino}" ({columnas_sql}) FROM STDIN WITH CSV HEADER',
                f,
            )

        filas_insertadas = cur.rowcount
        logger.info(f"COPY completed: {filas_insertadas} rows inserted")

        conn.commit()

        # Post-commit verification
        cur.execute(f'SELECT COUNT(*) FROM "{tabla_destino}";')
        filas_post = cur.fetchone()[0]
        logger.info(f"Post-commit verification: {filas_post} rows in '{tabla_destino}'")

    except Exception:
        conn.rollback()
        logger.exception(f"COPY to '{tabla_destino}' failed — ROLLBACK executed")
        raise
    finally:
        cur.close()
        conn.close()

# ═══════════════════════════════════════════════════════════════════════════════
# SQL merge stored procedure execution
# ═══════════════════════════════════════════════════════════════════════════════
def ejecutar_merge(fichero_tipo: str, programa=None, version=None):
    """
    Calls a PostgreSQL stored procedure: CALL merge_<fichero_tipo>(...).

    Returns:
        (True, None) on success.
        (False, error_message) on failure.
    """
    try:
        db_schema = config('DB_SCHEMA', default='public')
        conn = psycopg2.connect(
            dbname=config('DB_NAME', default='TFG'),
            user=config('DB_USER', default='postgres'),
            password=config('DB_PASSWORD'),
            host=config('DB_HOST', default='localhost'),
            port=config('DB_PORT', default='5432'),
            options=f'-c search_path={db_schema},public',
        )
        try:
            with conn:
                with conn.cursor() as cursor:
                    version_valida = version and version not in [
                        '-', '', 'None', 'none', 'null',
                    ]

                    if programa and version_valida:
                        cursor.execute(
                            f"CALL merge_{fichero_tipo}(%s, %s);",
                            (programa, version),
                        )
                    elif programa:
                        cursor.execute(
                            f"CALL merge_{fichero_tipo}(%s);", (programa,)
                        )
                    else:
                        cursor.execute(f"CALL merge_{fichero_tipo}();")

                    logger.info(
                        f"Merge '{fichero_tipo}' executed "
                        f"(programa={programa}, version={version})"
                    )
        finally:
            conn.close()

        return True, None

    except Exception as e:
        import traceback
        error_msg = (
            f"Error executing merge_{fichero_tipo}: {e}\n"
            f"{traceback.format_exc()}"
        )
        logger.error(error_msg)
        return False, error_msg

# ═══════════════════════════════════════════════════════════════════════════════
# TXT/TSV → CSV conversion
# ═══════════════════════════════════════════════════════════════════════════════
def txt_to_csv_temp(
    input_path: str,
    output_columns: list,
    mapeo_columnas: dict,
    preprocesado_func=None,
    campos_obligatorios=None,
) -> str:
    """
    Reads a TSV/TXT file, applies column mapping and optional preprocessing,
    and writes a temporary CSV file. Returns the temp CSV path.
    """
    temp = tempfile.NamedTemporaryFile(
        mode="w+", delete=False, suffix=".csv", encoding="utf-8", newline=""
    )
    writer = csv.DictWriter(temp, fieldnames=output_columns)
    writer.writeheader()

    filas = []
    with open(input_path, "r", encoding="utf-8") as fin:
        reader = csv.DictReader(fin, delimiter="\t")
        for row in reader:
            if not row or all(
                (v is None or str(v).strip() == "") for v in row.values()
            ):
                continue
            if campos_obligatorios:
                if any(not row.get(col, "").strip() for col in campos_obligatorios):
                    continue

            mapped_row = {}
            for origen, destino in mapeo_columnas.items():
                mapped_row[destino] = row.get(origen, "")

            if "cantidad_por_padre" in mapped_row:
                val = mapped_row.get("cantidad_por_padre", "")
                if isinstance(val, str):
                    mapped_row["cantidad_por_padre"] = val.replace(",", ".")

            filas.append(mapped_row)

    if preprocesado_func and filas:
        filas = preprocesado_func(filas)

    for mapped_row in filas:
        if 'fin' in output_columns and 'fin' not in mapped_row:
            mapped_row['fin'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if 'fout' in output_columns and 'fout' not in mapped_row:
            mapped_row['fout'] = "9999-12-31 23:59:59"
        for col in output_columns:
            if col not in mapped_row or mapped_row[col] is None:
                mapped_row[col] = ""
        writer.writerow(mapped_row)

    temp.close()
    return temp.name
