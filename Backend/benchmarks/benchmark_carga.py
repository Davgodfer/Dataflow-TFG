"""
Benchmark de rendimiento de carga de datos.

Compara dos estrategias para volcar N filas en una tabla de PostgreSQL:
  1. Inserción fila a fila (cursor.executemany de INSERT).
  2. Carga masiva con la orden COPY (la usada por el sistema).

Crea una tabla temporal `benchmark_carga`, mide los tiempos para distintos
tamaños y la elimina al terminar. Pensado para ejecutarse de forma puntual,
no forma parte de la batería de pruebas automatizadas.

Uso:  .venv\\Scripts\\python.exe benchmarks\\benchmark_carga.py
"""
import io
import time

import psycopg2
from decouple import config

DB = dict(
    dbname=config('DB_NAME', default='TFG'),
    user=config('DB_USER', default='postgres'),
    password=config('DB_PASSWORD', default='root'),
    host=config('DB_HOST', default='localhost'),
    port=config('DB_PORT', default='5432'),
)

DDL = """
DROP TABLE IF EXISTS benchmark_carga;
CREATE TABLE benchmark_carga (
    id      SERIAL PRIMARY KEY,
    codigo  VARCHAR(50),
    cantidad INTEGER,
    precio  NUMERIC(12,2),
    fecha   DATE
);
"""

COLS = "codigo, cantidad, precio, fecha"


def gen_rows(n):
    return [(f"COD{i:08d}", i % 1000, round((i % 10000) / 100.0, 2), "2026-01-01")
            for i in range(n)]


def bench_insert(cur, conn, rows):
    cur.execute("TRUNCATE benchmark_carga;")
    conn.commit()
    t0 = time.perf_counter()
    cur.executemany(
        f"INSERT INTO benchmark_carga ({COLS}) VALUES (%s,%s,%s,%s)", rows)
    conn.commit()
    return time.perf_counter() - t0


def bench_copy(cur, conn, rows):
    cur.execute("TRUNCATE benchmark_carga;")
    conn.commit()
    buf = io.StringIO()
    for r in rows:
        buf.write(f"{r[0]},{r[1]},{r[2]},{r[3]}\n")
    buf.seek(0)
    t0 = time.perf_counter()
    cur.copy_expert(f"COPY benchmark_carga ({COLS}) FROM STDIN WITH CSV", buf)
    conn.commit()
    return time.perf_counter() - t0


def fmt(n):
    return f"{n:,}".replace(",", ".")


def main():
    conn = psycopg2.connect(**DB)
    cur = conn.cursor()
    cur.execute(DDL)
    conn.commit()

    sizes_both = [50_000, 100_000, 250_000]
    copy_extra = [500_000, 1_000_000]

    print(f"{'Filas':>11} | {'INSERT fila a fila (s)':>22} | "
          f"{'COPY masivo (s)':>16} | {'Aceleracion':>12}")
    print("-" * 72)

    for n in sizes_both:
        rows = gen_rows(n)
        ti = bench_insert(cur, conn, rows)
        tc = bench_copy(cur, conn, rows)
        spd = ti / tc if tc else 0
        print(f"{fmt(n):>11} | {ti:>22.2f} | {tc:>16.2f} | {spd:>11.1f}x")

    for n in copy_extra:
        rows = gen_rows(n)
        tc = bench_copy(cur, conn, rows)
        print(f"{fmt(n):>11} | {'(no medido)':>22} | {tc:>16.2f} | {'-':>12}")

    cur.execute("DROP TABLE IF EXISTS benchmark_carga;")
    conn.commit()
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
