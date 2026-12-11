# Dizionario dei dati – EasyFix BI

Tutti i dati sono **sintetici**: sono prodotti da `easyfix/generate_data.py` con un generatore
pseudo-casuale deterministico (`numpy.random.default_rng(seed)`, seed predefinito 42).
Clienti e operatori sono identificati solo da codici anonimi; i fornitori hanno denominazioni di fantasia
("Laboratorio Partner 058", "Ricambi Partner 268"). I municipi di Milano sono usati solo come etichette geografiche.

Parametri predefiniti (`easyfix/config.py`): anno 2025, 300 clienti, 300 fornitori, 300 operatori, 580 richieste
(intervallo 300–600 record per tipologia richiesto dalla traccia), 9 zone, 4 categorie di servizio, quota di errori controllati 4%.

## 1. Sorgenti CSV (`data/raw/`)

### richieste.csv – piattaforma che gestisce le richieste
| Campo | Significato | Regola di generazione |
|---|---|---|
| richiesta_id | Codice della richiesta (`RQ0001`) | Progressivo |
| cliente_id | Cliente che ha effettuato la richiesta | Tra i clienti già iscritti alla data, con probabilità proporzionale a una propensione individuale (distribuzione Gamma, forma 0,7; ×2 per le aziende) |
| categoria_servizio | Tipo di dispositivo da riparare | Smartphone e tablet 42%, Computer 25%, Piccoli elettrodomestici 18%, Console e audio 15% (le aziende chiedono più spesso computer) |
| fornitore_id | Laboratorio o ricambista partner coinvolto | Fornitore della stessa zona e categoria, scelto in base a un'attrattività nascosta (pochi partner molto utilizzati); vuoto per le richieste non evase |
| operatore_id | Tecnico che esegue ritiro, riparazione e riconsegna | Operatore della stessa zona e categoria; vuoto per le non evase e per metà delle annullate |
| data_ora_richiesta | Invio della richiesta (`AAAA-MM-GG hh:mm`) | Crescita della domanda nel corso dell'anno (×2,2), calo ad agosto, più richieste a inizio settimana (lunedì ×1,35, domenica ×0,45) e nelle fasce 9-12 e 17-20 |
| importo_eur | Importo pagato (solo completate) | Prezzo base della categoria (smartphone 85 €, computer 120 €, elettrodomestici 70 €, console 80 €) × fattore zona × variabilità log-normale; +15% per le aziende |
| tempo_erogazione_ore | Ore tra richiesta e riconsegna (solo completate) | Tempo medio della categoria × fattore zona (periferia più lenta) × velocità del tecnico (Senior ≈ 0,85, Junior ≈ 1,10) × variabilità; nel 12% dei casi ritardo aggiuntivo ×1,8–3,0 (ricambio da ordinare) |
| stato | COMPLETATA, ANNULLATA, NON_EVASA, IN_CORSO | Non evasa 3% (7% in periferia); annullata 10% (es. preventivo rifiutato); in corso se la riconsegna supera il 31/12/2025 |

### clienti.csv – app utilizzata dai clienti
| Campo | Significato | Regola |
|---|---|---|
| cliente_id | Codice anonimo (`CL0001`) | Progressivo |
| zona_id | Zona di residenza (luogo di ritiro e riconsegna) | Pesata per domanda (Centro storico 16%, …) |
| data_iscrizione | Data di iscrizione all'app | Da luglio 2024 a dicembre 2025, distribuzione Beta |
| tipo_cliente | Privato / Azienda | 85% / 15% |
| canale_iscrizione | App Android / App iOS / Web | 45% / 35% / 20% |

### fornitori.csv – archivio dei fornitori partner
| Campo | Significato | Regola |
|---|---|---|
| fornitore_id | Codice (`FO001`) | Progressivo |
| nome | Denominazione di fantasia | "Laboratorio Partner n" o "Ricambi Partner n" |
| categoria_servizio | Categoria di dispositivi trattata | Tutte le 36 combinazioni zona × categoria sono coperte, il resto in proporzione alla domanda |
| zona_id | Zona in cui opera | Come sopra |
| tipo_partner | Laboratorio certificato / Ricambista | 70% / 30% |

### operatori.csv – sistema di gestione degli operatori
| Campo | Significato | Regola |
|---|---|---|
| operatore_id | Codice anonimo (`OP001`) | Progressivo |
| zona_id | Zona operativa | Tutte le combinazioni zona × categoria coperte |
| tipo_attivita | Categoria di riparazioni svolte | Vedi sopra |
| livello_esperienza | Junior / Senior | 55% / 45% |
| data_ingresso | Data di ingresso nella rete di tecnici | Tra agosto 2023 e luglio 2025 |

Velocità e livello di attività dei tecnici restano interni al generatore e **non** sono esportati:
emergono solo dai dati osservati, come in un contesto reale.

### zone.csv – catalogo delle zone
`zona_id`, `nome_zona` (municipio), `fascia` (Centro, Semicentro, Periferia), `citta`.

## 2. Errori controllati introdotti nelle sorgenti

| Errore | Trattamento ETL |
|---|---|
| Righe duplicate (5 richieste, 3 clienti) | Rimosse |
| Data richiesta nel formato `gg/mm/aaaa hh:mm` | Convertita |
| Stato in minuscolo o con spazi (`" Non Evasa "`) | Normalizzato |
| Categoria in minuscolo (`computer`) | Normalizzata sul catalogo |
| Importo o tempo con virgola decimale (`45,50`) | Convertiti |
| Codice zona del cliente in minuscolo con spazio, livello operatore in maiuscolo, spazi nel nome del fornitore | Normalizzati |
| Importo negativo o mancante su richiesta completata | Scartata |
| Tempo di erogazione negativo o mancante su richiesta completata | Scartata |
| Cliente inesistente in anagrafica | Scartata |
| Data richiesta non valida (`2025-02-30`, `n.d.`, vuota) | Scartata |
| Stato fuori dominio (`SOSPESA`) | Scartata |

Le righe scartate sono salvate in `data/rejected/richieste_scartate.csv` con la colonna `motivo_scarto`.

## 3. Data Warehouse (`data/warehouse/easyfix_dw.sqlite`)

Schema completo in `sql/schema.sql`; diagramma in `docs/img/schema_stella.png`.

| Tabella | Chiave | Contenuto |
|---|---|---|
| fact_richieste | richiesta_sk | Una riga per richiesta valida: 5 chiavi esterne, ora, categoria, stato, flag_completata, importo_eur, tempo_erogazione_ore |
| dim_tempo | data_sk (AAAAMMGG) | Calendario giornaliero completo dei mesi coperti |
| dim_cliente | cliente_sk | Attributi del cliente; zona di residenza decodificata |
| dim_fornitore | fornitore_sk | Attributi del fornitore; riga −1 "Non assegnato" |
| dim_operatore | operatore_sk | Attributi del tecnico; riga −1 "Non assegnato" |
| dim_zona | zona_sk | Municipio, città, fascia |

Regole sulle misure: incassi e tempo di erogazione sono valorizzati solo per le richieste completate;
per gli altri stati l'importo vale 0 e il tempo è NULL.
