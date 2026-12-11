from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
REJECTED_DIR = DATA_DIR / "rejected"
WAREHOUSE_DIR = DATA_DIR / "warehouse"
DB_PATH = WAREHOUSE_DIR / "easyfix_dw.sqlite"
SQL_DIR = ROOT_DIR / "sql"
SCHEMA_PATH = SQL_DIR / "schema.sql"
KPI_QUERIES_PATH = SQL_DIR / "kpi_queries.sql"
LOG_DIR = ROOT_DIR / "logs"

SEED = 42
DATA_INIZIO = date(2025, 1, 1)
DATA_FINE = date(2025, 12, 31)
N_CLIENTI = 300
N_FORNITORI = 300
N_OPERATORI = 300
N_RICHIESTE = 580
QUOTA_ERRORI = 0.04

STATI_VALIDI = ("COMPLETATA", "ANNULLATA", "NON_EVASA", "IN_CORSO")
STATO_COMPLETATA = "COMPLETATA"
ETICHETTE_STATI = {"COMPLETATA": "Completata", "ANNULLATA": "Annullata",
                   "NON_EVASA": "Non evasa", "IN_CORSO": "In corso"}
CHIAVE_SCONOSCIUTA = -1

TEMPO_PROMESSO_ORE = {
    "Smartphone e tablet": 48,
    "Computer": 72,
    "Piccoli elettrodomestici": 96,
    "Console e audio": 72,
}
CATEGORIE = tuple(TEMPO_PROMESSO_ORE)

