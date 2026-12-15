from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from easyfix import config

log = logging.getLogger("easyfix.etl")

SORGENTI = ["zone", "clienti", "fornitori", "operatori", "richieste"]
FORMATI_DATA = ["%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M"]
NOMI_MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
             "agosto", "settembre", "ottobre", "novembre", "dicembre"]
NOMI_GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]


@dataclass
class EsitoETL:
    righe_lette: dict = field(default_factory=dict)
    duplicati_rimossi: dict = field(default_factory=dict)
    normalizzazioni: dict = field(default_factory=dict)
    scarti_per_motivo: dict = field(default_factory=dict)
    righe_caricate: dict = field(default_factory=dict)


def extract(raw_dir: Path = config.RAW_DIR) -> dict[str, pd.DataFrame]:
    raw_dir = Path(raw_dir)
    dati = {}
    for nome in SORGENTI:
        percorso = raw_dir / f"{nome}.csv"
        if not percorso.exists():
            raise FileNotFoundError(
                f"Sorgente mancante: {percorso}. Eseguire prima: python -m easyfix.generate_data")
        dati[nome] = pd.read_csv(percorso, dtype=str, keep_default_na=False, encoding="utf-8")
        log.info("Extract  | %-10s %6d righe", nome, len(dati[nome]))
    return dati


def pulisci_testo(df: pd.DataFrame) -> pd.DataFrame:
    return df.apply(lambda col: col.str.strip())


def rimuovi_duplicati(df: pd.DataFrame, chiave: str) -> tuple[pd.DataFrame, int]:
    prima = len(df)
    df = df.drop_duplicates().drop_duplicates(subset=[chiave], keep="first")
    return df.reset_index(drop=True), prima - len(df)


def converti_data_ora(serie: pd.Series) -> pd.Series:
    risultato = pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]")
    for formato in FORMATI_DATA:
        mancanti = risultato.isna()
        if not mancanti.any():
            break
        risultato.loc[mancanti] = pd.to_datetime(serie[mancanti], format=formato, errors="coerce")
    return risultato


def converti_numero(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(serie.str.replace(",", ".", regex=False), errors="coerce")


def normalizza_stato(serie: pd.Series) -> pd.Series:
    return serie.str.strip().str.upper().str.replace(" ", "_", regex=False)


def normalizza_categoria(serie: pd.Series) -> pd.Series:
    catalogo = {c.casefold(): c for c in config.CATEGORIE}
    pulita = serie.str.strip()
    return pulita.map(lambda v: catalogo.get(v.casefold(), v))


def conta_modifiche(prima: pd.Series, dopo: pd.Series) -> int:
    return int((prima != dopo).sum())


def trasforma_anagrafiche(dati: dict, esito: EsitoETL) -> dict[str, pd.DataFrame]:
    zone = pulisci_testo(dati["zone"])
    zone["zona_id"] = zone["zona_id"].str.upper()
    zone, esito.duplicati_rimossi["zone"] = rimuovi_duplicati(zone, "zona_id")

    clienti = pulisci_testo(dati["clienti"])
    originale = dati["clienti"]["zona_id"]
    clienti["zona_id"] = clienti["zona_id"].str.upper()
    esito.normalizzazioni["clienti: codice zona normalizzato"] = conta_modifiche(originale, clienti["zona_id"])
    clienti, esito.duplicati_rimossi["clienti"] = rimuovi_duplicati(clienti, "cliente_id")

    operatori = pulisci_testo(dati["operatori"])
    originale = operatori["livello_esperienza"].copy()
    operatori["livello_esperienza"] = operatori["livello_esperienza"].str.capitalize()
    operatori["tipo_attivita"] = normalizza_categoria(operatori["tipo_attivita"])
    operatori["zona_id"] = operatori["zona_id"].str.upper()
    esito.normalizzazioni["operatori: livello normalizzato"] = conta_modifiche(originale, operatori["livello_esperienza"])
    operatori, esito.duplicati_rimossi["operatori"] = rimuovi_duplicati(operatori, "operatore_id")

    fornitori = pulisci_testo(dati["fornitori"])
    esito.normalizzazioni["fornitori: spazi superflui rimossi"] = conta_modifiche(dati["fornitori"]["nome"], fornitori["nome"])
    fornitori["categoria_servizio"] = normalizza_categoria(fornitori["categoria_servizio"])
    fornitori["zona_id"] = fornitori["zona_id"].str.upper()
    fornitori, esito.duplicati_rimossi["fornitori"] = rimuovi_duplicati(fornitori, "fornitore_id")

    return {"zone": zone, "clienti": clienti, "operatori": operatori, "fornitori": fornitori}


def trasforma_richieste(richieste_raw: pd.DataFrame, anagr: dict, esito: EsitoETL,
                        data_min=config.DATA_INIZIO, data_max=config.DATA_FINE
                        ) -> tuple[pd.DataFrame, pd.DataFrame]:
    r = pulisci_testo(richieste_raw)
    r, esito.duplicati_rimossi["richieste"] = rimuovi_duplicati(r, "richiesta_id")
    for col in ["cliente_id", "fornitore_id", "operatore_id"]:
        r[col] = r[col].str.upper()

    originale = r["stato"]
    r["stato"] = normalizza_stato(r["stato"])
    esito.normalizzazioni["richieste: stato normalizzato"] = conta_modifiche(originale, r["stato"])

    originale = r["categoria_servizio"]
    r["categoria_servizio"] = normalizza_categoria(r["categoria_servizio"])
    esito.normalizzazioni["richieste: categoria normalizzata"] = conta_modifiche(originale, r["categoria_servizio"])

    esito.normalizzazioni["richieste: data in formato gg/mm/aaaa convertita"] = int(
        r["data_ora_richiesta"].str.match(r"^\d{2}/\d{2}/\d{4}").sum())
    r["dt_richiesta"] = converti_data_ora(r["data_ora_richiesta"])

    esito.normalizzazioni["richieste: numeri con virgola decimale convertiti"] = int(
        (r["importo_eur"].str.contains(",", regex=False) | r["tempo_erogazione_ore"].str.contains(",", regex=False)).sum())
    r["importo"] = converti_numero(r["importo_eur"])
    r["ore"] = converti_numero(r["tempo_erogazione_ore"])

    r["zona_id"] = r["cliente_id"].map(anagr["clienti"].set_index("cliente_id")["zona_id"])

    completata = r["stato"] == config.STATO_COMPLETATA
    assegnata = r["stato"].isin(["COMPLETATA", "IN_CORSO"])
    controlli = [
        ("data richiesta mancante o non valida", r["dt_richiesta"].isna()),
        ("data richiesta fuori dal periodo di analisi",
         (r["dt_richiesta"].dt.date < data_min) | (r["dt_richiesta"].dt.date > data_max)),
        ("stato non ammesso", ~r["stato"].isin(config.STATI_VALIDI)),
        ("categoria di servizio non ammessa", ~r["categoria_servizio"].isin(config.CATEGORIE)),
        ("cliente non presente in anagrafica", ~r["cliente_id"].isin(anagr["clienti"]["cliente_id"])),
        ("zona del cliente non censita", ~r["zona_id"].isin(anagr["zone"]["zona_id"])),
        ("fornitore non presente in archivio",
         (r["fornitore_id"] != "") & ~r["fornitore_id"].isin(anagr["fornitori"]["fornitore_id"])),
        ("operatore non presente in anagrafica",
         (r["operatore_id"] != "") & ~r["operatore_id"].isin(anagr["operatori"]["operatore_id"])),
        ("richiesta completata o in corso senza fornitore o operatore",
         assegnata & ((r["fornitore_id"] == "") | (r["operatore_id"] == ""))),
        ("tempo di erogazione mancante o negativo su richiesta completata",
         completata & (r["ore"].isna() | (r["ore"] < 0))),
        ("importo mancante o non positivo su richiesta completata",
         completata & (r["importo"].isna() | (r["importo"] <= 0))),
    ]
    motivo = pd.Series("", index=r.index, dtype=object)
    for descrizione, condizione in controlli:
        nuovi = condizione.fillna(False) & (motivo == "")
        motivo[nuovi] = descrizione
    scartate = r.loc[motivo != "", richieste_raw.columns].copy()
    scartate["motivo_scarto"] = motivo[motivo != ""]
    esito.scarti_per_motivo = scartate["motivo_scarto"].value_counts().to_dict()

    v = r.loc[motivo == ""].copy()
    completata = v["stato"] == config.STATO_COMPLETATA

    v["flag_completata"] = completata.astype(int)
    v["importo_eur"] = np.where(completata, v["importo"].round(2), 0.0)
    v["tempo_erogazione_ore"] = v["ore"].where(completata).round(1)
    v["data_sk"] = v["dt_richiesta"].dt.strftime("%Y%m%d").astype(int)
    v["ora_richiesta"] = v["dt_richiesta"].dt.hour
    return v.reset_index(drop=True), scartate.reset_index(drop=True)


def costruisci_dim_tempo(date_min: pd.Timestamp, date_max: pd.Timestamp) -> pd.DataFrame:
    giorni = pd.date_range(date_min.to_period("M").start_time.normalize(),
                           date_max.to_period("M").end_time.normalize(), freq="D")
    return pd.DataFrame({
        "data_sk": giorni.strftime("%Y%m%d").astype(int),
        "data": giorni.strftime("%Y-%m-%d"),
        "giorno": giorni.day,
        "mese": giorni.month,
        "nome_mese": [NOMI_MESI[m - 1] for m in giorni.month],
        "trimestre": giorni.quarter,
        "anno": giorni.year,
        "anno_mese": giorni.strftime("%Y-%m"),
        "giorno_settimana": giorni.day_of_week + 1,
        "nome_giorno": [NOMI_GIORNI[d] for d in giorni.day_of_week],
        "is_weekend": (giorni.day_of_week >= 5).astype(int),
    })


def assegna_chiavi(df: pd.DataFrame, chiave_naturale: str, chiave_surrogata: str) -> pd.DataFrame:
    df = df.sort_values(chiave_naturale).reset_index(drop=True)
    df.insert(0, chiave_surrogata, np.arange(1, len(df) + 1))
    return df


def _membro_non_assegnato(colonne: list[str], chiave: str, codice: str) -> pd.DataFrame:
    riga = {c: "Non assegnato" for c in colonne}
    riga.update({chiave: config.CHIAVE_SCONOSCIUTA, colonne[1]: codice})
    if "data_ingresso" in riga:
        riga["data_ingresso"] = None
    return pd.DataFrame([riga])


def costruisci_dimensioni(anagr: dict, richieste: pd.DataFrame) -> dict[str, pd.DataFrame]:
    nome_zona = anagr["zone"].set_index("zona_id")["nome_zona"]

    dim_zona = assegna_chiavi(anagr["zone"][["zona_id", "nome_zona", "citta", "fascia"]], "zona_id", "zona_sk")

    clienti = anagr["clienti"].assign(zona_residenza=lambda d: d["zona_id"].map(nome_zona).fillna("Non specificata"))
    dim_cliente = assegna_chiavi(clienti[["cliente_id", "zona_residenza", "data_iscrizione",
                                          "tipo_cliente", "canale_iscrizione"]], "cliente_id", "cliente_sk")

    fornitori = anagr["fornitori"].assign(zona=lambda d: d["zona_id"].map(nome_zona).fillna("Non specificata"))
    dim_fornitore = assegna_chiavi(fornitori[["fornitore_id", "nome", "categoria_servizio", "zona",
                                              "tipo_partner"]], "fornitore_id", "fornitore_sk")
    dim_fornitore = pd.concat([_membro_non_assegnato(list(dim_fornitore.columns), "fornitore_sk", "N/D"),
                               dim_fornitore], ignore_index=True)

    operatori = anagr["operatori"].assign(zona=lambda d: d["zona_id"].map(nome_zona).fillna("Non specificata"))
    dim_operatore = assegna_chiavi(operatori[["operatore_id", "tipo_attivita", "livello_esperienza",
                                              "data_ingresso", "zona"]], "operatore_id", "operatore_sk")
    dim_operatore = pd.concat([_membro_non_assegnato(list(dim_operatore.columns), "operatore_sk", "N/D"),
                               dim_operatore], ignore_index=True)

    dim_tempo = costruisci_dim_tempo(richieste["dt_richiesta"].min(), richieste["dt_richiesta"].max())
    return {"dim_tempo": dim_tempo, "dim_zona": dim_zona, "dim_cliente": dim_cliente,
            "dim_fornitore": dim_fornitore, "dim_operatore": dim_operatore}


def costruisci_fatti(richieste: pd.DataFrame, dim: dict) -> pd.DataFrame:
    def mappa(nome_dim, naturale, surrogata):
        return dim[nome_dim].set_index(naturale)[surrogata]

    f = richieste.sort_values("richiesta_id").reset_index(drop=True)
    f["cliente_sk"] = f["cliente_id"].map(mappa("dim_cliente", "cliente_id", "cliente_sk"))
    f["zona_sk"] = f["zona_id"].map(mappa("dim_zona", "zona_id", "zona_sk"))
    f["fornitore_sk"] = f["fornitore_id"].map(
        mappa("dim_fornitore", "fornitore_id", "fornitore_sk")).fillna(config.CHIAVE_SCONOSCIUTA)
    f["operatore_sk"] = f["operatore_id"].map(
        mappa("dim_operatore", "operatore_id", "operatore_sk")).fillna(config.CHIAVE_SCONOSCIUTA)
    f.insert(0, "richiesta_sk", np.arange(1, len(f) + 1))
    colonne = ["richiesta_sk", "richiesta_id", "data_sk", "cliente_sk",
               "fornitore_sk", "operatore_sk", "zona_sk", "ora_richiesta", "categoria_servizio", "stato",
               "flag_completata", "importo_eur", "tempo_erogazione_ore"]
    f = f[colonne]
    for col in ["cliente_sk", "fornitore_sk", "operatore_sk", "zona_sk"]:
        f[col] = f[col].astype(int)
    return f


ORDINE_CARICAMENTO = ["dim_tempo", "dim_zona", "dim_cliente", "dim_fornitore",
                      "dim_operatore", "fact_richieste"]


def load(tabelle: dict[str, pd.DataFrame], db_path: Path = config.DB_PATH,
         schema_path: Path = config.SCHEMA_PATH) -> dict[str, int]:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(Path(schema_path).read_text(encoding="utf-8"))
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            for nome in ORDINE_CARICAMENTO:
                df = tabelle[nome].astype(object).where(tabelle[nome].notna(), None)
                segnaposto = ", ".join("?" * len(df.columns))
                conn.executemany(
                    f"INSERT INTO {nome} ({', '.join(df.columns)}) VALUES ({segnaposto})",
                    df.itertuples(index=False, name=None))
        violazioni = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violazioni:
            raise RuntimeError(f"Violazioni di integrità referenziale: {violazioni[:5]}")
        conteggi = {n: conn.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0] for n in ORDINE_CARICAMENTO}
    finally:
        conn.close()
    for nome, n in conteggi.items():
        log.info("Load     | %-20s %6d righe", nome, n)
    return conteggi


def esegui_pipeline(raw_dir: Path = config.RAW_DIR, db_path: Path = config.DB_PATH,
                    rejected_dir: Path = config.REJECTED_DIR) -> EsitoETL:
    esito = EsitoETL()
    log.info("=== Avvio pipeline ETL EasyFix ===")

    dati = extract(raw_dir)
    esito.righe_lette = {k: len(v) for k, v in dati.items()}

    anagr = trasforma_anagrafiche(dati, esito)
    richieste, scartate = trasforma_richieste(dati["richieste"], anagr, esito)
    for nome, n in esito.duplicati_rimossi.items():
        if n:
            log.info("Transform| duplicati rimossi in %-10s %5d", nome, n)
    for descrizione, n in esito.normalizzazioni.items():
        if n:
            log.info("Transform| %-55s %5d", descrizione, n)
    for descrizione, n in esito.scarti_per_motivo.items():
        log.warning("Transform| scarto: %-60s %5d", descrizione, n)

    rejected_dir = Path(rejected_dir)
    rejected_dir.mkdir(parents=True, exist_ok=True)
    scartate.to_csv(rejected_dir / "richieste_scartate.csv", index=False, encoding="utf-8")
    log.info("Transform| %d richieste valide, %d scartate (dettaglio in %s)",
             len(richieste), len(scartate), rejected_dir / "richieste_scartate.csv")

    distinte = esito.righe_lette["richieste"] - esito.duplicati_rimossi["richieste"]
    if len(richieste) + len(scartate) != distinte:
        raise RuntimeError("Quadratura fallita: valide + scartate diverso dalle richieste distinte")

    dimensioni = costruisci_dimensioni(anagr, richieste)
    fatti = costruisci_fatti(richieste, dimensioni)
    esito.righe_caricate = load({**dimensioni, "fact_richieste": fatti}, db_path)
    log.info("=== Pipeline completata: Data Warehouse in %s ===", db_path)
    return esito


def configura_log() -> None:
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        handlers=[logging.StreamHandler(),
                  logging.FileHandler(config.LOG_DIR / "etl.log", mode="w", encoding="utf-8")],
    )


def main() -> None:
    configura_log()
    try:
        esegui_pipeline()
    except Exception as exc:
        log.error("Pipeline interrotta: %s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()

