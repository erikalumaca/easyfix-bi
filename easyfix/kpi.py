from __future__ import annotations

import math

import pandas as pd

from easyfix import config


def _completate(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["flag_completata"] == 1]


def kpi_richieste(df: pd.DataFrame) -> dict:
    totali = int(len(df))
    gestite = int(df["flag_completata"].sum()) if totali else 0
    return {
        "richieste_totali": totali,
        "richieste_gestite": gestite,
        "richieste_annullate": int((df["stato"] == "ANNULLATA").sum()),
        "tasso_completamento_pct": round(100.0 * gestite / totali, 2) if totali else None,
    }


def kpi_incassi_totali(df: pd.DataFrame) -> float:
    return round(float(_completate(df)["importo_eur"].sum()), 2)


def incassi_per_zona(df: pd.DataFrame) -> pd.DataFrame:
    comp = _completate(df)
    if comp.empty:
        return pd.DataFrame(columns=["nome_zona", "incassi_eur", "richieste_completate"])
    out = (comp.groupby("nome_zona", as_index=False)
               .agg(incassi_eur=("importo_eur", "sum"), richieste_completate=("richiesta_id", "count")))
    out["incassi_eur"] = out["incassi_eur"].round(2)
    return out.sort_values("incassi_eur", ascending=False).reset_index(drop=True)


def kpi_tempo_medio_erogazione(df: pd.DataFrame) -> dict:
    comp = _completate(df)
    tempi = comp["tempo_erogazione_ore"].dropna()
    tempi = tempi[tempi >= 0]
    if tempi.empty:
        return {"tempo_medio_erogazione_ore": None, "tempo_mediano_erogazione_ore": None,
                "richieste_considerate": 0}
    return {
        "tempo_medio_erogazione_ore": round(float(tempi.mean()), 1),
        "tempo_mediano_erogazione_ore": round(float(tempi.median()), 1),
        "richieste_considerate": int(len(tempi)),
    }


def kpi_clienti(df: pd.DataFrame) -> dict:
    per_cliente = _completate(df).groupby("cliente_id").size()
    attivi = int(len(per_cliente))
    tornano = int((per_cliente >= 2).sum())
    return {
        "clienti_attivi": attivi,
        "clienti_che_tornano": tornano,
        "quota_clienti_che_tornano_pct": round(100.0 * tornano / attivi, 2) if attivi else None,
    }


def andamento_mensile(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["anno_mese", "richieste_totali", "richieste_gestite"])
    return (df.groupby("anno_mese", as_index=False)
              .agg(richieste_totali=("richiesta_id", "count"), richieste_gestite=("flag_completata", "sum"))
              .sort_values("anno_mese").reset_index(drop=True))


def top_fornitori(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    comp = _completate(df)
    comp = comp[comp["fornitore_sk"] != config.CHIAVE_SCONOSCIUTA]
    if comp.empty:
        return pd.DataFrame(columns=["fornitore_id", "nome_fornitore", "categoria_servizio",
                                     "incassi_eur", "richieste_completate"])
    out = (comp.groupby(["fornitore_id", "nome_fornitore", "categoria_servizio"], as_index=False)
               .agg(incassi_eur=("importo_eur", "sum"), richieste_completate=("richiesta_id", "count")))
    out["incassi_eur"] = out["incassi_eur"].round(2)
    return out.sort_values(["incassi_eur", "fornitore_id"], ascending=[False, True]).head(n).reset_index(drop=True)


def _conteggio(df: pd.DataFrame, colonna: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=[colonna, "richieste"])
    return (df.groupby(colonna, as_index=False).agg(richieste=("richiesta_id", "count"))
              .sort_values(["richieste", colonna], ascending=[False, True]).reset_index(drop=True))


def richieste_per_zona(df: pd.DataFrame) -> pd.DataFrame:
    return _conteggio(df, "nome_zona")


def richieste_per_categoria(df: pd.DataFrame) -> pd.DataFrame:
    return _conteggio(df, "categoria_servizio")


def prestazioni_operatori(df: pd.DataFrame) -> pd.DataFrame:
    colonne = ["operatore_id", "zona_operatore", "livello_esperienza", "richieste_assegnate",
               "richieste_completate", "tempo_medio_ore"]
    ass = df[df["operatore_sk"] != config.CHIAVE_SCONOSCIUTA]
    if ass.empty:
        return pd.DataFrame(columns=colonne)
    out = (ass.groupby(["operatore_id", "zona_operatore", "livello_esperienza"], as_index=False)
              .agg(richieste_assegnate=("richiesta_id", "count"),
                   richieste_completate=("flag_completata", "sum"),
                   tempo_medio_ore=("tempo_erogazione_ore", "mean")))
    out["tempo_medio_ore"] = out["tempo_medio_ore"].round(1)
    return out[colonne].sort_values(["richieste_completate", "operatore_id"],
                                    ascending=[False, True]).reset_index(drop=True)


def formatta_intero(valore: int) -> str:
    return f"{int(valore):,}".replace(",", ".")


def formatta_euro(valore: float | None) -> str:
    if valore is None or (isinstance(valore, float) and math.isnan(valore)):
        return "n.d."
    return "€ " + f"{valore:,.0f}".replace(",", ".")


def formatta_ore(ore: float | None) -> str:
    if ore is None:
        return "n.d."
    return f"{ore:.1f} h".replace(".", ",")


def formatta_percentuale(valore: float | None) -> str:
    return "n.d." if valore is None else f"{valore:.1f}%".replace(".", ",")

