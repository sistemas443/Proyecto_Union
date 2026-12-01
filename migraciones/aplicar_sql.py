# aplicar_sql.py
"""
Ejecuta un archivo .sql contra data_vargas con tres modos:

    python aplicar_sql.py validar  migraciones/2026_12_01_necropsias.sql
        Ejecuta el SQL y hace ROLLBACK. Sirve para comprobar sintaxis,
        permisos y dependencias sin dejar cambios.

    python aplicar_sql.py aplicar  migraciones/2026_12_01_necropsias.sql --si
        Ejecuta y confirma (COMMIT). Exige --si para evitar accidentes.

    python aplicar_sql.py rollback migraciones/2026_12_01_necropsias_rollback.sql --si
        Igual que aplicar, pero el nombre del archivo indica que revierte.

Todo va en una sola transacción: si algo falla, no queda nada a medias.
"""
import sys

sys.path.insert(0, r"C:\Users\Lider sistemas\Documents\Proyecto_Union")

import psycopg2

from config import Config


def conectar():
    return psycopg2.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        dbname=Config.DB_NAME,
        connect_timeout=30,
    )


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1

    modo = sys.argv[1].lower()
    ruta = sys.argv[2]
    confirmado = "--si" in sys.argv[3:]

    if modo not in ("validar", "aplicar", "rollback"):
        print(f"Modo desconocido: {modo}")
        return 1

    if modo in ("aplicar", "rollback") and not confirmado:
        print("Falta --si para ejecutar de verdad. No se tocó la base.")
        return 1

    with open(ruta, "r", encoding="utf-8") as f:
        sql = f.read()

    print(f"Modo     : {modo}")
    print(f"Archivo  : {ruta}")
    print(f"Sentencias: {sql.count(';')}")
    print("-" * 60)

    conn = conectar()
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            if modo == "validar":
                conn.rollback()
                print("VALIDADO: el SQL corrió sin errores y se revirtió.")
            else:
                conn.commit()
                print("CONFIRMADO: cambios aplicados.")
    except Exception as e:
        conn.rollback()
        print("ERROR: la transacción se revirtió completa.")
        print(f"  {type(e).__name__}: {e}")
        return 1
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
