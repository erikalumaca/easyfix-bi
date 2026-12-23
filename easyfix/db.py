from __future__ import annotations

import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import Iterable

import pandas as pd

from easyfix import config

QUERY_BASE = """
SELECT f.richiesta_id,
       t.data, t.anno, t.mese, t.anno_mese, t.giorno_settimana, f.ora_richiesta,
       f.categoria_servizio, f.stato, f.flag_completata,
       f.importo_eur, f.tempo_erogazione_ore,
       z.nome_zona, z.fascia,
       c.cliente_id, c.tipo_cliente,
       fo.fornitore_sk, fo.fornitore_id, fo.nome AS nome_fornitore,
       o.operatore_sk, o.operatore_id, o.livello_esperienza, o.zona AS zona_operatore
FROM fact_richieste f
JOIN dim_tempo     t  ON t.data_sk       = f.data_sk
JOIN dim_zona      z  ON z.zona_sk       = f.zona_sk
JOIN dim_cliente   c  ON c.cliente_sk    = f.cliente_sk
JOIN dim_fornitore fo ON fo.fornitore_sk = f.fornitore_sk
JOIN dim_operatore o  ON o.operatore_sk  = f.operatore_sk
WHERE t.data BETWEEN ? AND ?
"""


def connetti(db_path: Path = config.DB_PATH) -> sqlite3.Connection:
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(
            f"Data Warehouse non trovato in {db_path}. Eseguire: python -m easyfix.etl")
    return sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)


def _segnaposto(valori: list) -> str:
    return ", ".join("?" * len(valori))


def carica_richieste(conn: sqlite3.Connection, data_da: date, data_a: date,
                     zone: Iterable[str] | None = None,
                     categorie: Iterable[str] | None = None) -> pd.DataFrame:
    sql = QUERY_BASE
    parametri: list = [str(data_da), str(data_a)]
    if zone is not None:
        zone = list(zone)
        sql += f" AND z.nome_zona IN ({_segnaposto(zone)})" if zone else " AND 0"
        parametri += zone
    if categorie is not None:
        categorie = list(categorie)
        sql += f" AND f.categoria_servizio IN ({_segnaposto(categorie)})" if categorie else " AND 0"
        parametri += categorie
    return pd.read_sql_query(sql, conn, params=parametri)


def valori_filtri(conn: sqlite3.Connection) -> dict:
    data_min, data_max = conn.execute(
        "SELECT MIN(t.data), MAX(t.data) FROM fact_richieste f JOIN dim_tempo t USING (data_sk)").fetchone()
    zone = [r[0] for r in conn.execute("SELECT nome_zona FROM dim_zona ORDER BY zona_id")]
    categorie = [c for c in config.CATEGORIE if conn.execute(
        "SELECT 1 FROM fact_richieste WHERE categoria_servizio = ? LIMIT 1", (c,)).fetchone()]
    return {"data_min": date.fromisoformat(data_min), "data_max": date.fromisoformat(data_max),
            "zone": zone, "categorie": categorie}


def leggi_query_kpi(percorso: Path | None = None) -> dict[str, str]:
    testo = Path(percorso or config.KPI_QUERIES_PATH).read_text(encoding="utf-8")
    blocchi = re.split(r"^-- name:\s*(\w+)\s*$", testo, flags=re.MULTILINE)
    return {blocchi[i]: blocchi[i + 1].strip().rstrip(";") for i in range(1, len(blocchi), 2)}

