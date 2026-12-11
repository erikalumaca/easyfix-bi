from __future__ import annotations

import argparse
import logging
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from easyfix import config

log = logging.getLogger("easyfix.generate")

ZONE = [
    ("Z01", "Municipio 1 – Centro storico", "Centro", 0.16, 1.10, 0.90),
    ("Z02", "Municipio 2 – Stazione Centrale/Gorla", "Semicentro", 0.11, 1.00, 1.00),
    ("Z03", "Municipio 3 – Città Studi/Lambrate", "Semicentro", 0.13, 1.00, 0.95),
    ("Z04", "Municipio 4 – Vittoria/Forlanini", "Semicentro", 0.11, 1.00, 1.00),
    ("Z05", "Municipio 5 – Vigentino/Gratosoglio", "Periferia", 0.08, 0.95, 1.20),
    ("Z06", "Municipio 6 – Barona/Lorenteggio", "Periferia", 0.10, 0.95, 1.15),
    ("Z07", "Municipio 7 – Baggio/San Siro", "Periferia", 0.10, 0.95, 1.20),
    ("Z08", "Municipio 8 – Fiera/Gallaratese", "Semicentro", 0.12, 1.00, 1.00),
    ("Z09", "Municipio 9 – Garibaldi/Niguarda", "Semicentro", 0.09, 1.00, 1.05),
]

CATEGORIE = [
    ("Smartphone e tablet", 0.42, 85.0, 26.0),
    ("Computer", 0.25, 120.0, 42.0),
    ("Piccoli elettrodomestici", 0.18, 70.0, 52.0),
    ("Console e audio", 0.15, 80.0, 38.0),
]

STAGIONALITA = np.array([1.15, 0.95, 0.95, 0.95, 1.00, 0.95, 0.90, 0.60, 1.10, 1.05, 1.05, 1.15])
PESI_SETTIMANA = np.array([1.35, 1.15, 1.05, 1.00, 0.95, 0.70, 0.45])
PESI_ORARI = np.array([0.05, 0.02, 0.02, 0.02, 0.02, 0.05, 0.2, 0.6, 1.2, 1.8, 2.0, 1.8,
                       1.4, 1.3, 1.4, 1.5, 1.6, 1.9, 2.3, 2.4, 2.0, 1.4, 0.8, 0.3])

QUOTA_RITARDI = 0.12
FMT = "%Y-%m-%d %H:%M"


def _norm(p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    return p / p.sum()


def _combinazioni_bilanciate(rng, n: int) -> list[tuple[str, str]]:
    zone = [z[0] for z in ZONE]
    cat = [c[0] for c in CATEGORIE]
    base = [(z, c) for z in zone for c in cat]
    pesi = _norm([zp * cp for _, _, _, zp, _, _ in ZONE for _, cp, _, _ in CATEGORIE])
    extra = rng.choice(len(base), size=max(0, n - len(base)), p=pesi)
    return base + [base[i] for i in extra]


def genera_zone() -> pd.DataFrame:
    return pd.DataFrame([(z, n, f) for z, n, f, *_ in ZONE],
                        columns=["zona_id", "nome_zona", "fascia"]).assign(citta="Milano")


def genera_fornitori(rng: np.random.Generator, n: int) -> tuple[pd.DataFrame, np.ndarray]:
    righe = []
    for i, (zona, cat) in enumerate(_combinazioni_bilanciate(rng, n)[:n], start=1):
        tipo = "Laboratorio certificato" if rng.random() < 0.7 else "Ricambista"
        prefisso = "Laboratorio" if tipo == "Laboratorio certificato" else "Ricambi"
        righe.append((f"FO{i:03d}", f"{prefisso} Partner {i:03d}", cat, zona, tipo))
    df = pd.DataFrame(righe, columns=["fornitore_id", "nome", "categoria_servizio", "zona_id", "tipo_partner"])
    return df, rng.gamma(0.6, 1.0, n)


def genera_operatori(rng: np.random.Generator, n: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    righe = []
    for i, (zona, cat) in enumerate(_combinazioni_bilanciate(rng, n)[:n], start=1):
        livello = "Senior" if rng.random() < 0.45 else "Junior"
        ingresso = pd.Timestamp(config.DATA_INIZIO) + pd.Timedelta(days=int(rng.integers(-500, 200)))
        righe.append((f"OP{i:03d}", zona, cat, livello, ingresso.strftime("%Y-%m-%d")))
    operatori = pd.DataFrame(righe, columns=["operatore_id", "zona_id", "tipo_attivita",
                                             "livello_esperienza", "data_ingresso"])
    base = np.where(operatori["livello_esperienza"] == "Senior", 0.85, 1.10)
    nascosti = pd.DataFrame({
        "operatore_id": operatori["operatore_id"],
        "fattore_velocita": base * rng.lognormal(0.0, 0.10, n),
        "attivita": rng.gamma(0.5, 1.0, n),
    })
    return operatori, nascosti


def genera_clienti(rng: np.random.Generator, n: int) -> tuple[pd.DataFrame, np.ndarray]:
    zone_ids = [z[0] for z in ZONE]
    pesi_zone = _norm([z[3] for z in ZONE])
    inizio = pd.Timestamp(config.DATA_INIZIO) - pd.Timedelta(days=180)
    giorni = (pd.Timestamp(config.DATA_FINE) - inizio).days
    offset = (rng.beta(1.2, 1.5, n) * giorni * 0.95).astype(int)
    tipo = rng.choice(["Privato", "Azienda"], n, p=[0.85, 0.15])
    clienti = pd.DataFrame({
        "cliente_id": [f"CL{i:04d}" for i in range(1, n + 1)],
        "zona_id": rng.choice(zone_ids, n, p=pesi_zone),
        "data_iscrizione": [(inizio + pd.Timedelta(days=int(d))).strftime("%Y-%m-%d") for d in offset],
        "tipo_cliente": tipo,
        "canale_iscrizione": rng.choice(["App Android", "App iOS", "Web"], n, p=[0.45, 0.35, 0.20]),
    })
    propensione = rng.gamma(0.7, 1.0, n) * np.where(tipo == "Azienda", 2.0, 1.0)
    return clienti, propensione


def _date_richieste(rng: np.random.Generator, n: int) -> list[datetime]:
    giorni = pd.date_range(config.DATA_INIZIO, config.DATA_FINE, freq="D")
    t = np.arange(len(giorni)) / (len(giorni) - 1)
    pesi = _norm((1.0 + 1.2 * t) * STAGIONALITA[giorni.month - 1] * PESI_SETTIMANA[giorni.day_of_week])
    idx = np.sort(rng.choice(len(giorni), n, p=pesi))
    ore = rng.choice(24, n, p=_norm(PESI_ORARI))
    minuti = rng.integers(0, 60, n)
    return [giorni[g].to_pydatetime() + timedelta(hours=int(h), minutes=int(m))
            for g, h, m in zip(idx, ore, minuti)]


def _scegli(rng, candidati: pd.DataFrame, colonna_peso: str) -> pd.Series:
    return candidati.iloc[rng.choice(len(candidati), p=_norm(candidati[colonna_peso].to_numpy()))]


def genera_richieste(rng, clienti, propensione, fornitori, attr_fornitori, operatori, nascosti, n):
    zone = {z[0]: z for z in ZONE}
    cat_nomi = [c[0] for c in CATEGORIE]
    cat_info = {c[0]: c for c in CATEGORIE}
    fo = fornitori.assign(attrattivita=attr_fornitori)
    op = operatori.merge(nascosti, on="operatore_id")
    fine_periodo = datetime.combine(config.DATA_FINE, datetime.max.time())
    iscrizione = pd.to_datetime(clienti["data_iscrizione"]).to_numpy()

    righe = []
    for i, ts in enumerate(_date_richieste(rng, n), start=1):
        idonei = np.flatnonzero(iscrizione <= np.datetime64(ts))
        cli = clienti.iloc[rng.choice(idonei, p=_norm(propensione[idonei]))]
        zona = cli["zona_id"]
        _, _, fascia, _, f_prezzo, f_tempo = zone[zona]
        pesi_cat = [c[1] * (1.8 if (cli["tipo_cliente"] == "Azienda" and c[0] == "Computer") else 1.0)
                    for c in CATEGORIE]
        cat = rng.choice(cat_nomi, p=_norm(pesi_cat))
        _, _, prezzo, ore_medie = cat_info[cat]

        u = rng.random()
        p_non_evasa = 0.07 if fascia == "Periferia" else 0.03
        if u < p_non_evasa:
            stato = "NON_EVASA"
        elif u < p_non_evasa + 0.10:
            stato = "ANNULLATA"
        else:
            stato = "COMPLETATA"

        fo_cand = fo[(fo["zona_id"] == zona) & (fo["categoria_servizio"] == cat)]
        op_cand = op[(op["zona_id"] == zona) & (op["tipo_attivita"] == cat)]
        fornitore = _scegli(rng, fo_cand, "attrattivita")
        operatore = _scegli(rng, op_cand, "attivita")

        ore = ore_medie * f_tempo * operatore["fattore_velocita"] * rng.lognormal(-0.05, 0.35)
        if rng.random() < QUOTA_RITARDI:
            ore *= rng.uniform(1.8, 3.0)
        if stato == "COMPLETATA" and ts + timedelta(hours=float(ore)) > fine_periodo:
            stato = "IN_CORSO"

        rec = {"richiesta_id": f"RQ{i:04d}", "cliente_id": cli["cliente_id"],
               "categoria_servizio": cat, "fornitore_id": "", "operatore_id": "",
               "data_ora_richiesta": ts.strftime(FMT), "importo_eur": "",
               "tempo_erogazione_ore": "", "stato": stato}
        if stato in ("COMPLETATA", "IN_CORSO"):
            rec["fornitore_id"], rec["operatore_id"] = fornitore["fornitore_id"], operatore["operatore_id"]
        elif stato == "ANNULLATA":
            rec["fornitore_id"] = fornitore["fornitore_id"]
            if rng.random() < 0.5:
                rec["operatore_id"] = operatore["operatore_id"]
        if stato == "COMPLETATA":
            maggiorazione = 1.15 if cli["tipo_cliente"] == "Azienda" else 1.0
            rec["importo_eur"] = f"{max(prezzo * f_prezzo * maggiorazione * rng.lognormal(0, 0.25), 25.0):.2f}"
            rec["tempo_erogazione_ore"] = f"{ore:.1f}"
        righe.append(rec)
    return pd.DataFrame(righe)


def _campione(rng, idx, quota: float, usati: set) -> np.ndarray:
    disponibili = np.array([i for i in idx if i not in usati])
    k = min(max(1, int(round(len(idx) * quota))), len(disponibili))
    scelti = rng.choice(disponibili, size=k, replace=False)
    usati.update(int(x) for x in scelti)
    return scelti


def sporca_richieste(rng: np.random.Generator, df: pd.DataFrame, quota: float) -> pd.DataFrame:
    df = df.copy()
    idx = df.index.to_numpy()
    comp = df.index[df["stato"] == "COMPLETATA"].to_numpy()
    usati: set[int] = set()

    for i in _campione(rng, idx, quota * 0.40, usati):
        df.at[i, "data_ora_richiesta"] = datetime.strptime(df.at[i, "data_ora_richiesta"], FMT).strftime("%d/%m/%Y %H:%M")
    for i in _campione(rng, idx, quota * 0.40, usati):
        s = df.at[i, "stato"]
        df.at[i, "stato"] = rng.choice([s.lower(), f" {s.replace('_', ' ').title()} "])
    for i in _campione(rng, idx, quota * 0.25, usati):
        df.at[i, "categoria_servizio"] = df.at[i, "categoria_servizio"].lower()
    for i in _campione(rng, comp, quota * 0.25, usati):
        df.at[i, "importo_eur"] = df.at[i, "importo_eur"].replace(".", ",")
        df.at[i, "tempo_erogazione_ore"] = df.at[i, "tempo_erogazione_ore"].replace(".", ",")
    for i in _campione(rng, comp, quota * 0.15, usati):
        df.at[i, "importo_eur"] = rng.choice(["-45.00", ""])
    for i in _campione(rng, comp, quota * 0.15, usati):
        df.at[i, "tempo_erogazione_ore"] = rng.choice(["-3.5", ""])
    for i in _campione(rng, idx, quota * 0.15, usati):
        df.at[i, "cliente_id"] = f"CL9{rng.integers(0, 999):03d}"
    for i in _campione(rng, idx, quota * 0.10, usati):
        df.at[i, "data_ora_richiesta"] = rng.choice(["", "2025-02-30 10:00", "n.d."])
    for i in _campione(rng, idx, quota * 0.10, usati):
        df.at[i, "stato"] = "SOSPESA"
    dup = df.loc[rng.choice(idx, size=max(1, int(len(df) * quota * 0.25)), replace=False)]
    df = pd.concat([df, dup], ignore_index=True)
    return df.sample(frac=1.0, random_state=int(rng.integers(0, 2**31 - 1))).reset_index(drop=True)


def sporca_anagrafiche(rng, clienti, operatori, fornitori):
    clienti = clienti.copy()
    sel = rng.choice(clienti.index, 4, replace=False)
    clienti.loc[sel, "zona_id"] = " " + clienti.loc[sel, "zona_id"].str.lower()
    clienti = pd.concat([clienti, clienti.loc[rng.choice(clienti.index, 3, replace=False)]], ignore_index=True)
    operatori = operatori.copy()
    sel = rng.choice(operatori.index, 4, replace=False)
    operatori.loc[sel, "livello_esperienza"] = operatori.loc[sel, "livello_esperienza"].str.upper()
    fornitori = fornitori.copy()
    sel = rng.choice(fornitori.index, 6, replace=False)
    fornitori.loc[sel, "nome"] = fornitori.loc[sel, "nome"] + "  "
    return clienti, operatori, fornitori


def genera_tutto(seed: int = config.SEED, n_richieste: int = config.N_RICHIESTE,
                 out_dir: Path = config.RAW_DIR, quota_errori: float = config.QUOTA_ERRORI) -> dict:
    rng = np.random.default_rng(seed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    zone = genera_zone()
    fornitori, attr_fornitori = genera_fornitori(rng, config.N_FORNITORI)
    operatori, nascosti = genera_operatori(rng, config.N_OPERATORI)
    clienti, propensione = genera_clienti(rng, config.N_CLIENTI)
    richieste = genera_richieste(rng, clienti, propensione, fornitori, attr_fornitori,
                                 operatori, nascosti, n_richieste)

    richieste = sporca_richieste(rng, richieste, quota_errori)
    clienti, operatori, fornitori = sporca_anagrafiche(rng, clienti, operatori, fornitori)

    files = {"zone.csv": zone, "clienti.csv": clienti, "fornitori.csv": fornitori,
             "operatori.csv": operatori, "richieste.csv": richieste}
    for nome, df in files.items():
        df.to_csv(out_dir / nome, index=False, encoding="utf-8")
        log.info("Creato %-15s %6d righe", nome, len(df))
    return {nome: len(df) for nome, df in files.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera i dati sintetici di EasyFix")
    parser.add_argument("--seed", type=int, default=config.SEED, help="seed del generatore casuale")
    parser.add_argument("--richieste", type=int, default=config.N_RICHIESTE, help="numero di richieste")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    log.info("Generazione dati sintetici (seed=%d, richieste=%d)", args.seed, args.richieste)
    genera_tutto(seed=args.seed, n_richieste=args.richieste)
    log.info("Sorgenti CSV salvate in %s", config.RAW_DIR)


if __name__ == "__main__":
    main()

