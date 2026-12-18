"""
coppe.py — Fetcher coppe (Fase 7 anticipata su richiesta 18/12/2026).

Coppa Italia LBA (Final Eight Torino 18-21/02/2027, top-8 girone andata):
  API ufficiale legabasket.it, discovery competizione ctype_code=CI tra le
  current, poi GET /api/championships/get-championships-calendar-by-id?id=N.
  Verificato 18/12/2026: id 606 "FRECCIAROSSA FINAL EIGHT 2027", matches=None
  (accoppiamenti dopo la 15ª giornata, 10/01/2027). Maxima 5ª (in zona),
  BC Roma 13ª (fuori) alla verifica.

Coppa Italia LNP Serie B (Final Four 12-14/03/2027, prime 2 di ogni girone
al termine dell'andata; DOA FIP 2026-27): pagina evento
  legapallacanestro.com/mondo-lnp/lnp-coppa-italia-{anno}
  404 al 18/12/2026 (non ancora pubblicata): fetcher ritorna [] finché la
  pagina non esiste, poi parsa data + accoppiamenti dal testo.
  Virtus 1ª girone B (in zona), LUISS 17ª (fuori) alla verifica.

Sede unica/neutrale: si includono le gare della squadra anche se "ospite".
"""
from __future__ import annotations

import json
import re
from datetime import datetime

from core.models import Competition, Match, Season, Team
from ._http import http_get_text
from ._text import normalize, strip_html, team_name_matches

LBA_BASE = "https://www.legabasket.it"
LNP_BASE = "https://www.legapallacanestro.com"


class CoppaLBAFetcher:
    def __init__(self, competition: Competition, team: Team, season: Season):
        self.comp = competition
        self.team = team
        self.season = season
        self.lba_id = getattr(competition, "legabasket_id", 0)

    def _discover_competition_id(self) -> int | None:
        raw = http_get_text(
            f"{LBA_BASE}/api/championships/get-championships?current=1&items=1000",
            timeout=15)
        if not raw:
            return None
        try:
            comps = json.loads(raw).get("competitions", [])
        except (json.JSONDecodeError, ValueError, AttributeError):
            return None
        for c in comps:
            if c.get("ctype_code") == "CI":
                return c.get("id")
        return None

    def fetch_schedule(self) -> list[Match]:
        comp_id = self._discover_competition_id()
        if not comp_id:
            print(f"  · [{self.team.key}] Coppa LBA: competizione non trovata")
            return []
        raw = http_get_text(
            f"{LBA_BASE}/api/championships/get-championships-calendar-by-id?id={comp_id}",
            timeout=15)
        if not raw:
            return []
        try:
            payload = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            return []
        games = payload.get("matches") or []
        out: list[Match] = []
        for g in games:
            if self.lba_id not in (g.get("h_team_id"), g.get("v_team_id")):
                continue
            dt_raw = g.get("match_datetime") or ""
            try:
                dt = datetime.fromisoformat(dt_raw)
            except ValueError:
                continue
            played = str(g.get("game_status")) == "2"
            out.append(Match(
                id=f"{self.team.key}_coppa_lba_{g.get('id')}",
                team_key=self.team.key, competition_id=self.comp.id,
                phase="cup", date=dt.strftime("%Y-%m-%d"),
                time=dt.strftime("%H:%M"),
                home=g.get("h_team_name") or "", away=g.get("v_team_name") or "",
                sh=g.get("home_final_score") if played else None,
                sa=g.get("visitor_final_score") if played else None,
                sources=["lba_api_coppa"],
                external_id=str(g["id"]) if g.get("id") else None,
            ))
        print(f"  📋 [{self.team.key}] Coppa LBA Final Eight: {len(out)} gare "
              f"(competizione {comp_id})")
        return out

    def fetch_scores(self, matches: list[Match]) -> list[Match]:
        return matches


class CoppaLNPFetcher:
    def __init__(self, competition: Competition, team: Team, season: Season):
        self.comp = competition
        self.team = team
        self.season = season

    def fetch_schedule(self) -> list[Match]:
        end_year = self.season.season.split("-")[0]
        year = int(end_year) + 1
        url = f"{LNP_BASE}/mondo-lnp/lnp-coppa-italia-{year}"
        html = http_get_text(url, timeout=15)
        if not html:
            print(f"  · [{self.team.key}] Coppa LNP: pagina evento {year} "
                  f"non ancora pubblicata")
            return []
        text = strip_html(html)
        aliases = [self.team.display_name] + self.team.aliases
        out: list[Match] = []
        # Pattern: "sabato 13 marzo 2027 ... TeamA-TeamB" / "TeamA vs TeamB"
        date_pat = re.compile(
            r"(\d{1,2})\s+(gennaio|febbraio|marzo|aprile)\s+(\d{4})", re.I)
        months = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4}
        for m in re.finditer(
                r"([A-Z][\wÀ-ú .']{2,40}?)\s*(?:-|–|vs\.?)\s*([A-Z][\wÀ-ú .']{2,40})",
                text):
            home, away = m.group(1).strip(), m.group(2).strip()
            if not (team_name_matches(home, aliases)
                    or team_name_matches(away, aliases)):
                continue
            window = text[max(0, m.start() - 200):m.start()]
            dates = list(date_pat.finditer(window))
            if not dates:
                continue
            d = dates[-1]
            iso = f"{int(d.group(3)):04d}-{months[d.group(2).lower()]:02d}-{int(d.group(1)):02d}"
            time_m = re.search(r"(\d{1,2}:\d{2})", window + text[m.end():m.end() + 60])
            out.append(Match(
                id=f"{self.team.key}_coppa_lnp_{iso}_{normalize(away)[:12].replace(' ', '_')}",
                team_key=self.team.key, competition_id=self.comp.id,
                phase="cup", date=iso,
                time=time_m.group(1) if time_m else "20:00",
                home=home, away=away, sources=["lnp_coppa_page"],
            ))
        # Dedup stessa data+avversario
        seen, dedup = set(), []
        for m in out:
            k = (m.date, normalize(m.away))
            if k not in seen:
                seen.add(k); dedup.append(m)
        print(f"  📋 [{self.team.key}] Coppa LNP: {len(dedup)} gare da pagina evento")
        return dedup

    def fetch_scores(self, matches: list[Match]) -> list[Match]:
        return matches
