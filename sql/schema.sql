PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS fact_richieste;
DROP TABLE IF EXISTS dim_tempo;
DROP TABLE IF EXISTS dim_cliente;
DROP TABLE IF EXISTS dim_fornitore;
DROP TABLE IF EXISTS dim_operatore;
DROP TABLE IF EXISTS dim_zona;

CREATE TABLE dim_tempo (
    data_sk          INTEGER PRIMARY KEY,
    data             TEXT    NOT NULL UNIQUE,
    giorno           INTEGER NOT NULL CHECK (giorno BETWEEN 1 AND 31),
    mese             INTEGER NOT NULL CHECK (mese BETWEEN 1 AND 12),
    nome_mese        TEXT    NOT NULL,
    trimestre        INTEGER NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    anno             INTEGER NOT NULL,
    anno_mese        TEXT    NOT NULL,
    giorno_settimana INTEGER NOT NULL CHECK (giorno_settimana BETWEEN 1 AND 7),
    nome_giorno      TEXT    NOT NULL,
    is_weekend       INTEGER NOT NULL CHECK (is_weekend IN (0, 1))
);

CREATE TABLE dim_zona (
    zona_sk    INTEGER PRIMARY KEY,
    zona_id    TEXT NOT NULL UNIQUE,
    nome_zona  TEXT NOT NULL,
    citta      TEXT NOT NULL,
    fascia     TEXT NOT NULL CHECK (fascia IN ('Centro', 'Semicentro', 'Periferia'))
);

CREATE TABLE dim_cliente (
    cliente_sk        INTEGER PRIMARY KEY,
    cliente_id        TEXT NOT NULL UNIQUE,
    zona_residenza    TEXT NOT NULL,
    data_iscrizione   TEXT NOT NULL,
    tipo_cliente      TEXT NOT NULL CHECK (tipo_cliente IN ('Privato', 'Azienda')),
    canale_iscrizione TEXT NOT NULL
);

CREATE TABLE dim_fornitore (
    fornitore_sk       INTEGER PRIMARY KEY,
    fornitore_id       TEXT NOT NULL UNIQUE,
    nome               TEXT NOT NULL,
    categoria_servizio TEXT NOT NULL,
    zona               TEXT NOT NULL,
    tipo_partner       TEXT NOT NULL
);

CREATE TABLE dim_operatore (
    operatore_sk       INTEGER PRIMARY KEY,
    operatore_id       TEXT NOT NULL UNIQUE,
    tipo_attivita      TEXT NOT NULL,
    livello_esperienza TEXT NOT NULL,
    data_ingresso      TEXT,
    zona               TEXT NOT NULL
);

CREATE TABLE fact_richieste (
    richiesta_sk         INTEGER PRIMARY KEY,
    richiesta_id         TEXT    NOT NULL UNIQUE,
    data_sk              INTEGER NOT NULL REFERENCES dim_tempo (data_sk),
    cliente_sk           INTEGER NOT NULL REFERENCES dim_cliente (cliente_sk),
    fornitore_sk         INTEGER NOT NULL REFERENCES dim_fornitore (fornitore_sk),
    operatore_sk         INTEGER NOT NULL REFERENCES dim_operatore (operatore_sk),
    zona_sk              INTEGER NOT NULL REFERENCES dim_zona (zona_sk),
    ora_richiesta        INTEGER NOT NULL CHECK (ora_richiesta BETWEEN 0 AND 23),
    categoria_servizio   TEXT    NOT NULL
                         CHECK (categoria_servizio IN ('Smartphone e tablet', 'Computer',
                                                       'Piccoli elettrodomestici', 'Console e audio')),
    stato                TEXT    NOT NULL
                         CHECK (stato IN ('COMPLETATA', 'ANNULLATA', 'NON_EVASA', 'IN_CORSO')),
    flag_completata      INTEGER NOT NULL CHECK (flag_completata IN (0, 1)),
    importo_eur          REAL    NOT NULL DEFAULT 0 CHECK (importo_eur >= 0),
    tempo_erogazione_ore REAL    CHECK (tempo_erogazione_ore >= 0),
    CHECK ((flag_completata = 1) = (stato = 'COMPLETATA')),
    CHECK (stato = 'COMPLETATA'
           OR (importo_eur = 0 AND tempo_erogazione_ore IS NULL))
);

CREATE INDEX idx_fact_data      ON fact_richieste (data_sk);
CREATE INDEX idx_fact_zona      ON fact_richieste (zona_sk);
CREATE INDEX idx_fact_cliente   ON fact_richieste (cliente_sk);
CREATE INDEX idx_fact_fornitore ON fact_richieste (fornitore_sk);

