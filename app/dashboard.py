from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from easyfix import config, db, kpi  # noqa: E402

BLU, ARANCIO = "#2a78d6", "#eb6834"
COLORI_CATEGORIE = {
    "Smartphone e tablet": "#2a78d6",
    "Computer": "#eb6834",
    "Piccoli elettrodomestici": "#1baf7a",
    "Console e audio": "#eda100",
}
GRIGLIA = "#e6e5e1"
TESTO_SECONDARIO = "#52514e"
MESI_BREVI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]

st.set_page_config(page_title="EasyFix BI", page_icon="🔧", layout="wide")


def _versione_db() -> float:
    return config.DB_PATH.stat().st_mtime if config.DB_PATH.exists() else 0.0


@st.cache_data(show_spinner=False)
def leggi_valori_filtri(_versione: float) -> dict:
    with closing(db.connetti()) as conn:
        return db.valori_filtri(conn)


@st.cache_data(show_spinner="Caricamento dei dati...")
def leggi_richieste(_versione: float, data_da: date, data_a: date,
                    zone: tuple[str, ...], categorie: tuple[str, ...]) -> pd.DataFrame:
    with closing(db.connetti()) as conn:
        return db.carica_richieste(conn, data_da, data_a, list(zone), list(categorie))


def nome_breve(zona: str) -> str:
    numero, _, quartiere = zona.partition(" – ")
    return f"M{numero.split()[-1]} {quartiere}" if quartiere else zona


def stile_grafico(fig: go.Figure, altezza: int = 340) -> go.Figure:
    fig.update_layout(
        height=altezza, template="plotly_white", separators=",.",
        margin=dict(l=8, r=8, t=8, b=8),
        font=dict(family="Source Sans Pro, Arial, sans-serif", size=13, color="#0b0b0b"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title_text=""),
        hoverlabel=dict(bgcolor="white", font_size=13),
    )
    fig.update_xaxes(gridcolor=GRIGLIA, zeroline=False, title_font=dict(color=TESTO_SECONDARIO))
    fig.update_yaxes(gridcolor=GRIGLIA, zeroline=False, title_font=dict(color=TESTO_SECONDARIO))
    return fig


def barre_orizzontali(etichette, valori, testo, colore=BLU, titolo_x="", hover="%{x:,}",
                      margine: float = 1.25) -> go.Figure:
    fig = go.Figure(go.Bar(x=valori, y=etichette, orientation="h", marker_color=colore,
                           text=testo, textposition="outside", cliponaxis=False,
                           hovertemplate="<b>%{y}</b><br>" + hover + "<extra></extra>"))
    fig.update_xaxes(title_text=titolo_x, range=[0, float(max(valori)) * margine if len(valori) else 1])
    fig.update_yaxes(title_text="")
    fig.update_layout(bargap=0.3)
    return stile_grafico(fig)


def grafico_andamento(trend: pd.DataFrame) -> go.Figure:
    trend = trend.assign(mese=pd.to_datetime(trend["anno_mese"] + "-01"))
    trend["etichetta"] = [f"{MESI_BREVI[m.month - 1]} {m.year}" for m in trend["mese"]]
    fig = go.Figure()
    for colonna, nome, colore in [("richieste_totali", "Richieste totali", BLU),
                                  ("richieste_gestite", "Gestite (completate)", ARANCIO)]:
        fig.add_scatter(x=trend["mese"], y=trend[colonna], name=nome, mode="lines+markers",
                        line=dict(color=colore, width=2), marker=dict(size=7), customdata=trend["etichetta"],
                        hovertemplate="%{customdata}: %{y} " + nome.lower() + "<extra></extra>")
    passo = max(1, -(-len(trend) // 6))
    tacche = trend.iloc[::passo]
    fig.update_layout(hovermode="x")
    fig.update_xaxes(tickvals=tacche["mese"], ticktext=tacche["etichetta"], tickangle=0, title_text="")
    fig.update_yaxes(title_text="Richieste", rangemode="tozero")
    return stile_grafico(fig)


def grafico_top_fornitori(top: pd.DataFrame) -> go.Figure:
    dati = top.iloc[::-1]
    etichette = [f"{r.nome_fornitore} · {r.categoria_servizio}" for r in dati.itertuples()]
    return barre_orizzontali(etichette, dati["incassi_eur"], [kpi.formatta_euro(v) for v in dati["incassi_eur"]],
                             titolo_x="Incassi (€)", hover="Incassi: € %{x:,.2f}", margine=1.45)


def grafico_zone(dati: pd.DataFrame, colonna: str, euro: bool) -> go.Figure:
    dati = dati.sort_values(colonna)
    testo = [kpi.formatta_euro(v) for v in dati[colonna]] if euro else dati[colonna].astype(str)
    return barre_orizzontali([nome_breve(z) for z in dati["nome_zona"]], dati[colonna], testo,
                             titolo_x="Incassi (€)" if euro else "Richieste",
                             hover="Incassi: € %{x:,.2f}" if euro else "Richieste: %{x}")


def grafico_categorie(dati: pd.DataFrame) -> go.Figure:
    dati = dati.sort_values("richieste")
    fig = px.bar(dati, x="richieste", y="categoria_servizio", orientation="h", color="categoria_servizio",
                 color_discrete_map=COLORI_CATEGORIE, text="richieste",
                 labels={"richieste": "Richieste", "categoria_servizio": ""})
    fig.update_traces(textposition="outside", cliponaxis=False,
                      hovertemplate="<b>%{y}</b><br>Richieste: %{x}<extra></extra>")
    fig.update_layout(showlegend=False, bargap=0.3)
    fig.update_xaxes(range=[0, float(dati["richieste"].max()) * 1.2])
    return stile_grafico(fig, 300)


def grafico_operatori(operatori: pd.DataFrame, n: int = 10) -> go.Figure:
    dati = operatori[operatori["richieste_completate"] > 0].head(n).iloc[::-1]
    testo = [str(c) for c in dati["richieste_completate"]]
    fig = go.Figure(go.Bar(
        x=dati["richieste_completate"], y=dati["operatore_id"], orientation="h", marker_color=BLU,
        text=testo, textposition="outside", cliponaxis=False,
        customdata=dati[["zona_operatore", "livello_esperienza", "tempo_medio_ore"]],
        hovertemplate="<b>%{y}</b> · %{customdata[1]} · %{customdata[0]}<br>Completate: %{x}"
                      "<br>Tempo medio: %{customdata[2]:.1f} h<extra></extra>"))
    fig.update_xaxes(title_text="Richieste completate", range=[0, float(dati["richieste_completate"].max()) * 1.6])
    fig.update_yaxes(title_text="")
    fig.update_layout(bargap=0.3)
    return stile_grafico(fig, 360)


def main() -> None:
    st.title("EasyFix · Cruscotto direzionale")
    st.caption("Riparazione di dispositivi elettronici su richiesta a Milano · prototipo di Business "
               "Intelligence con dati sintetici generati per il project work, non riferiti ad attività reali.")

    try:
        filtri = leggi_valori_filtri(_versione_db())
    except FileNotFoundError:
        st.error("Data Warehouse non trovato. Eseguire nell'ordine:\n\n"
                 "`python -m easyfix.generate_data`\n\n`python -m easyfix.etl`")
        st.stop()
    except sqlite3.Error as exc:
        st.error(f"Impossibile leggere il Data Warehouse: {exc}")
        st.stop()

    with st.sidebar:
        st.header("Filtri")
        periodo = st.date_input("Periodo", value=(filtri["data_min"], filtri["data_max"]),
                                min_value=filtri["data_min"], max_value=filtri["data_max"],
                                format="DD/MM/YYYY")
        zone = st.multiselect("Zona", filtri["zone"], default=filtri["zone"],
                              placeholder="Selezionare una o più zone")
        categorie = st.multiselect("Categoria di servizio", filtri["categorie"], default=filtri["categorie"],
                                   placeholder="Selezionare una o più categorie")
        st.caption("Indicatori e grafici si aggiornano in base ai filtri selezionati.")

    if not isinstance(periodo, (list, tuple)) or len(periodo) != 2:
        st.info("Selezionare la data finale del periodo per aggiornare il cruscotto.")
        st.stop()
    data_da, data_a = periodo
    if not zone or not categorie:
        st.warning("Selezionare almeno una zona e una categoria di servizio.")
        st.stop()

    try:
        df = leggi_richieste(_versione_db(), data_da, data_a, tuple(zone), tuple(categorie))
    except sqlite3.Error as exc:
        st.error(f"Errore durante l'interrogazione del Data Warehouse: {exc}")
        st.stop()

    if df.empty:
        st.info("Nessuna richiesta corrisponde ai filtri selezionati. Ampliare il periodo "
                "o includere altre zone e categorie.")
        st.stop()

    k1 = kpi.kpi_richieste(df)
    incassi = kpi.kpi_incassi_totali(df)
    k3 = kpi.kpi_tempo_medio_erogazione(df)
    k4 = kpi.kpi_clienti(df)

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.metric("Richieste totali", kpi.formatta_intero(k1["richieste_totali"]), border=True,
                  help="Tutte le richieste ricevute nel perimetro, in qualsiasi stato. Sono «gestite» "
                       "quelle in stato Completata.")
        st.caption(f"{kpi.formatta_intero(k1['richieste_gestite'])} gestite "
                   f"({kpi.formatta_percentuale(k1['tasso_completamento_pct'])}) · "
                   f"{kpi.formatta_intero(k1['richieste_annullate'])} annullate")
    with c2:
        st.metric("Incassi", kpi.formatta_euro(incassi), border=True,
                  help="Somma degli importi delle sole richieste completate.")
        zone_inc = kpi.incassi_per_zona(df)
        st.caption(f"zona principale: {nome_breve(zone_inc.iloc[0]['nome_zona'])}" if len(zone_inc) else "nessun incasso")
    with c3:
        st.metric("Tempo medio", kpi.formatta_ore(k3["tempo_medio_erogazione_ore"]), border=True,
                  help="Media delle ore tra l'invio della richiesta e la riconsegna del dispositivo, "
                       "calcolata sulle sole richieste completate.")
        st.caption(f"di erogazione · mediana {kpi.formatta_ore(k3['tempo_mediano_erogazione_ore'])}")
    with c4:
        st.metric("Clienti attivi", kpi.formatta_intero(k4["clienti_attivi"]), border=True,
                  help="Clienti con almeno una richiesta completata nel perimetro selezionato.")
        st.caption(f"{kpi.formatta_intero(k4['clienti_che_tornano'])} con almeno 2 richieste")
    with c5:
        st.metric("Clienti che tornano", kpi.formatta_percentuale(k4["quota_clienti_che_tornano_pct"]),
                  border=True, help="Quota di clienti attivi con almeno due richieste completate. "
                                    "Indicatore semplificato, non un tasso di retention per coorti.")
        st.caption("sul totale dei clienti attivi")

    sx, dx = st.columns(2)
    with sx:
        st.subheader("Andamento delle richieste nel tempo")
        st.plotly_chart(grafico_andamento(kpi.andamento_mensile(df)), width="stretch")
    with dx:
        st.subheader("Primi 5 fornitori per incassi")
        top = kpi.top_fornitori(df)
        if top.empty:
            st.info("Nessun incasso nel perimetro selezionato.")
        else:
            st.plotly_chart(grafico_top_fornitori(top), width="stretch")

    sx, dx = st.columns(2)
    with sx:
        st.subheader("Richieste per zona")
        st.plotly_chart(grafico_zone(kpi.richieste_per_zona(df), "richieste", euro=False), width="stretch")
    with dx:
        st.subheader("Incassi per zona")
        if zone_inc.empty:
            st.info("Nessuna richiesta completata nel perimetro selezionato.")
        else:
            st.plotly_chart(grafico_zone(zone_inc, "incassi_eur", euro=True), width="stretch")

    st.subheader("Richieste per categoria di servizio")
    st.plotly_chart(grafico_categorie(kpi.richieste_per_categoria(df)), width="stretch")

    st.subheader("Prestazioni degli operatori")
    operatori = kpi.prestazioni_operatori(df)
    if operatori.empty or operatori["richieste_completate"].sum() == 0:
        st.info("Nessun operatore con richieste completate nel perimetro selezionato.")
    else:
        st.caption("I 10 tecnici con più richieste completate.")
        st.plotly_chart(grafico_operatori(operatori), width="stretch")
        with st.expander("Dettaglio di tutti gli operatori", expanded=False):
            st.dataframe(operatori, hide_index=True, width="stretch", column_config={
                "operatore_id": "Operatore", "zona_operatore": "Zona", "livello_esperienza": "Livello",
                "richieste_assegnate": st.column_config.NumberColumn("Assegnate"),
                "richieste_completate": st.column_config.NumberColumn("Completate"),
                "tempo_medio_ore": st.column_config.NumberColumn("Tempo medio (h)", format="%.1f"),
            })

    with st.expander("Definizioni degli indicatori", expanded=False):
        st.markdown(
            "- **Richieste totali**: tutte le richieste ricevute (Completata, In corso, Annullata, Non evasa); "
            "le **gestite** sono quelle in stato Completata.\n"
            "- **Incassi**: somma degli importi delle richieste completate; per zona si intende la zona del "
            "cliente, in cui il dispositivo viene ritirato e riconsegnato.\n"
            "- **Tempo medio di erogazione**: media delle ore tra l'invio della richiesta e la riconsegna, "
            "sulle sole richieste completate.\n"
            "- **Clienti attivi**: clienti con almeno una richiesta completata nel periodo.\n"
            "- **Clienti che tornano**: clienti con almeno 2 richieste completate / clienti attivi. È un "
            "indicatore semplificato, non un tasso di retention per coorti.")

    aggiornamento = datetime.fromtimestamp(config.DB_PATH.stat().st_mtime).strftime("%d/%m/%Y %H:%M")
    st.caption(f"Fonte: {config.DB_PATH.name} · ultimo caricamento ETL: {aggiornamento} · "
               f"{kpi.formatta_intero(len(df))} richieste nel perimetro filtrato")


main()

