[README.md](https://github.com/user-attachments/files/32595317/README.md)
# 🏀 Roma Basket Sport

**Live → [bad-think.github.io/basket-roma](https://bad-think.github.io/basket-roma)**

PWA per seguire le squadre romane di pallacanestro: calendario gare casalinghe, risultati, classifica, countdown e notifiche. Stile brutalist nero/giallo. Mobile-first, funziona offline.

---

## Squadre tracciate — stagione 2026-27

| Squadra | Categoria | Palazzetto |
|---|---|---|
| Virtus GVM Roma 1960 | Serie B Nazionale (gir. B) | PalaTiziano |
| LUISS Roma | Serie B Nazionale (gir. B) | PalaTiziano |
| BC Roma SPQR | Serie A LBA + EuroCup | PalaTiziano |
| Maxima Roma | Serie A LBA + EuroCup | PalaEUR |

---

## Architettura

```
cron (8/giorno) — .github/workflows/update-data.yml
│
└── scripts/main.py  (v9.1, Fase 4 cutover 18/12/2026: unico sistema, stateful)
        ├── fetchers/lnp.py      → Serie B regular+classifica (API Domino LNP),
        │                          tabellini, parziali, playoff dedotti
        ├── fetchers/lba.py      → Serie A BC Roma e Maxima (API legabasket.it)
        ├── fetchers/eurocup.py  → EuroCup BCR/MRO (api-live.euroleague.net)
        ├── fetchers/coppe.py    → Coppa Italia LBA Final Eight + Coppa LNP
        ├── fetchers/rss_pool.py → score da feed RSS (Sportando)
        └── core/ (models, state)
        → data-v9.json  (schema v9.0, fonte primaria frontend)
                │
                ▼
          index.html (PWA)
          Legge data-v9.json · 4 tab squadra + PLAYOFF/COPPE/EUROCUP · standings · countdown
```

**Principi operativi:**
- Niente `continue-on-error`: se v9 fallisce o la validazione anti-corruzione blocca, il workflow fallisce visibilmente
- `concurrency: update-data` → nessun push parallelo
- Dedup + prune gare obsolete nello state a ogni run
- Freshness-check alert se cron fermo >24h
- Costo: **€0** (repo pubblico, GitHub Actions free)

---

## Struttura repository

```
basket-roma/
├── index.html              # PWA frontend (single file, 4 team)
├── sw.js                   # service worker offline
├── manifest.json
├── data-v9.json            # output v9  (4 squadre, schema 9.0)
│
├── scripts/
│   ├── main.py             # v9.1 orchestrator (unico sistema)
│   ├── core/
│   │   ├── models.py       # Match, Team, Competition, Season, Standing
│   │   └── state.py        # state loader + merge + save_v9
│   └── fetchers/
│       ├── lnp.py          # LNP: Domino regular/classifica, tabellino, probing
│       ├── lba.py          # LBA: API legabasket.it get-team-schedules
│       ├── eurocup.py      # EuroCup: api-live.euroleague.net
│       ├── coppe.py        # Coppa Italia LBA + Coppa Italia LNP
│       ├── rss_pool.py     # RSS pool multi-source con guard pubDate
│       ├── _http.py
│       └── _text.py
│
├── config/
│   └── seasons/
│       ├── 2025-26.json    # stagione chiusa (series_closed completi)
│       └── 2026-27.json    # stagione corrente (4 team, 8 competizioni)
│
└── .github/workflows/
    ├── update-data.yml         # cron principale
    └── freshness-check.yml
```

---

## Stato del progetto

### ✅ Completato — stagione 2025-26

- Fase 1 — Architettura v9 multi-team
- Fase 2.1 — Hybrid mode (v9 arricchisce v8.9)
- Fase 2.2 — Deducer playoff (genera schedule SF/F automaticamente)
- Fase 2.3a/b/c — Tabellino LNP: parser score+parziali, discovery external_id via pagina avversario, probing sequenziale (`MAX_MISSES=12`) per id inter-girone
- Fase 2.3c-fix — Guardia pubDate in rss_pool (anti-contaminazione gare stesso avversario)
- Frontend v9: parziali per quarto, bottone TABELLINO ↗, caveat gare tentative

### ✅ Completato — stagione 2026-27

- Transizione automatica a 2026-27 (slugs LNP invariati)
- `config/seasons/2026-27.json`: 4 squadre, home_games LBA statici, RSS disabilitati se 404
- Slugs LBA verificati su legabasket.it (23/09/2026): BC Roma SPQR = `bc-roma-spqr` (ID 1761), Maxima Roma = `maxima-roma` (ID 1762)
- `fetchers/lba.py`: __NEXT_DATA__ + HTML scraping + fallback statico da config
- `core/models.py`: Competition espone `enabled`, `home_games`, `legabasket_id`
- Frontend: 4 tab squadra, score-bar per team, PLAYOFF nascosto fino a playoff esistenti
- Standings iniettati per tutti i team (inclusi LBA, inizialmente pos=0)

### 🔜 Roadmap

| Fase | Target | Descrizione |
|---|---|---|
| 4 | ✅ 18/12/2026 | Cutover completo: v9 unico sistema stateful, legacy dismesso |
| 6 | ✅ 18/12/2026 | Fetcher LBA live via API legabasket.it (score + classifica) |
| 6b | ✅ 18/12/2026 | Fetcher EuroCup via api-live.euroleague.net (BC Roma Gruppo D, Maxima Gruppo B) |
| 7 | ✅ 18/12/2026 | Fetcher coppe: Final Eight Torino 18-21/02/2027 + Coppa LNP Final Four 12-14/03/2027 (gare quando pubblicate) |
| 7.1 | ✅ 18/12/2026 | v9.2: loghi BC/Maxima, tabellino solo LNP, cache SW v5, tab Playoff guidata dai dati |
| 7.2 | ✅ 18/12/2026 | v9.3: schede COPPE (Final Eight LBA + Coppa LNP) ed EUROCUP extra-campionato, cache SW v6 |
| 7.3 | ✅ 19/12/2026 | v9.3.1: contrasto chip classifica BC/Maxima (sfondi team scuri, AA), cache SW v7 |
| 8 | 2027-28 | Fetcher NBA Europe (se slot confermato per Roma) |

---

## Note tecniche

**LBA fetcher (Fase 6):** API JSON ufficiale `legabasket.it/api/teams/get-team-schedules?id=1761|1762` (calendario, score, classifica). `home_games` in config resta solo fallback se l'API non risponde.

**EuroCup 2026-27:** BC Roma Gruppo D (codice API `BCR`), Maxima Roma Gruppo B (codice `MRO`), via `api-live.euroleague.net`. Gare casa, score, parziali e classifica di gruppo aggiornati a ogni run.

**Modalità sviluppo:** browser-only — tutte le modifiche via GitHub web editor. Nessun terminale locale. Documento operativo: [`CONTINUITA.md`](CONTINUITA.md).

---

## Stack

- **Frontend:** HTML5 + CSS3 + Vanilla JS + Service Worker
- **Backend:** Python 3.11 (stdlib + requests)
- **Hosting:** GitHub Pages (branch `main`)
- **CI/CD:** GitHub Actions (free tier illimitato su repo pubblici)
- **Storage:** JSON committati nel repo
- **Dati:** LNP (Domino), legabasket.it API, Euroleague API, RSS (Sportando)

---

*PWA non ufficiale — nessuna affiliazione con le società o le leghe citate. Dati di proprietà delle rispettive organizzazioni.*
