"""
lba.py — Fetcher Lega Basket Serie A (Fase 6, live).

Fonte verificata 18/12/2026: API JSON ufficiale legabasket.it
  GET /api/teams/get-team-schedules?id={legabasket_id}
Ritorna team, rnk_sum (posizione/punti/V/P) e matches (30 gare, casa+trasferta,
score, orari, impianto). game_status "2" = giocata, "0" = da giocare.
Fallback: home_games statici da config se l'API non risponde.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from core.models import Competition, Match, Season, Standing, Team
from ._http import http_get_text
from ._text import normalize

LBA_BASE = "https://www.legabasket.it"
ROME = ZoneInfo("Europe/Rome")


class LBAFetcher:
    """Gare CASA Serie A LBA + classifica per BC Roma SPQR / Maxima Roma."""

    def __init__(self, competition: Competition, team: Team, season: Season):
        self.comp = competition
        self.team = team
        self.season = season
        self.enabled = getattr(competition, "enabled", True)
        self.lba_id = getattr(competition, "legabasket_id", 0)
        self._payload: dict | None = None

    def _fetch_payload(self) -> dict | None:
        if self._payload is not None:
            return self._payload
        if not self.lba_id:
            print(f"  ⚠️  [{self.team.key}] legabasket_id mancante in config")
            return None
        raw = http_get_text(
            f"{LBA_BASE}/api/teams/get-team-schedules?id={self.lba_id}", timeout=15)
        if not raw:
            print(f"  ⚠️  [{self.team.key}] API LBA nessuna risposta")
            return None
        try:
            payload = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            print(f"  ⚠️  [{self.team.key}] API LBA JSON non valido")
            return None
        self._payload = payload if isinstance(payload, dict) else None
        return self._payload

    def fetch_schedule(self) -> list[Match]:
        if not self.enabled:
            return []
        payload = self._fetch_payload()
        matches: list[Match] = []
        if payload:
            for g in payload.get("matches", []):
                if g.get("team_side") != "h":
                    continue  # convenzione PWA: solo gare casa
                raw_date = g.get("match_date") or ""
                try:
                    dt_utc = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                    if dt_utc.tzinfo is None:
                        dt_utc = dt_utc.replace(tzinfo=timezone.utc)
                    dt = dt_utc.astimezone(ROME)
                except ValueError:
                    continue
                played = str(g.get("game_status")) == "2"
                hour = g.get("match_hour")
                tentative = not played and (hour in (0, None))
                day_m = re.search(r"(\d+)", g.get("day_name") or "")
                matches.append(Match(
                    id=f"{self.team.key}_lba_{g.get('championship_match_id')}",
                    team_key=self.team.key,
                    competition_id=self.comp.id,
                    phase="regular",
                    date=dt.strftime("%Y-%m-%d"),
                    time="20:00" if tentative else dt.strftime("%H:%M"),
                    home=self.team.display_name,
                    away=g.get("opponent_name") or "",
                    round=int(day_m.group(1)) if day_m else None,
                    sh=g.get("home_final_score") if played else None,
                    sa=g.get("visitor_final_score") if played else None,
                    tentative=tentative,
                    sources=["lba_api"],
                    external_id=str(g["championship_match_id"])
                    if g.get("championship_match_id") else None,
                ))
        if matches:
            matches.sort(key=lambda m: (m.date, m.time))
            print(f"  📋 [{self.team.key}] LBA: {len(matches)} gare casa (API ufficiale)")
            return matches
        static = list(self._load_static_schedule())
        if static:
            print(f"  📋 [{self.team.key}] LBA: {len(static)} gare casa (config statico, API KO)")
        return static

    def _load_static_schedule(self):
        for g in getattr(self.comp, "home_games", None) or []:
            if not isinstance(g, dict) or not g.get("date") or not g.get("opponent"):
                continue
            yield Match(
                id=f"{self.team.key}_lba_{g['date']}_{normalize(g['opponent'])[:12].replace(' ', '_')}",
                team_key=self.team.key, competition_id=self.comp.id,
                phase="regular", date=g["date"], time=g.get("time", "20:00"),
                home=self.team.display_name, away=g["opponent"],
                round=g.get("g"), sources=["config_static"],
            )

    def fetch_scores(self, matches: list[Match]) -> list[Match]:
        return matches  # score già in fetch_schedule + merge

    def fetch_standing(self) -> Standing | None:
        payload = self._fetch_payload()
        if not payload:
            return None
        rs = (payload.get("rnk_sum") or {}).get("r_s") or {}
        try:
            return Standing(pos=int(rs["pos"]), pts=int(rs["points"]),
                            w=int(rs["mw"]), l=int(rs["ml"]))
        except (KeyError, TypeError, ValueError):
            return None
