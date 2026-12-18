"""
eurocup.py — Fetcher EuroCup (Fase 6b) via API ufficiale Euroleague Basketball.

Fonte verificata 18/12/2026: https://api-live.euroleague.net/v2
- GET /competitions/U/seasons/U2026/games?teamCode=BCR|MRO
- GET /competitions/U/seasons/U2026/rounds/{n}/standings
Codici squadra API: BC Roma SPQR = BCR (Gruppo D), Maxima Roma = MRO (Gruppo B).
API non documentata pubblicamente: parsing difensivo, fallback a [] su errore
(lo state precedente resta intatto grazie al merge).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from core.models import Competition, Match, Season, Standing, Team
from ._http import http_get_text

API_BASE = "https://api-live.euroleague.net/v2"
ROME = ZoneInfo("Europe/Rome")


class EuroCupFetcher:
    """Gare CASA EuroCup + classifica di gruppo per una squadra romana."""

    def __init__(self, competition: Competition, team: Team, season: Season):
        self.comp = competition
        self.team = team
        self.season = season
        self.code = competition.eurocup_code or competition.extra.get("eurocup_code", "")
        year = season.season.split("-")[0]
        self.season_code = f"U{year}"
        self._games: list[dict] | None = None

    def _url(self, path: str) -> str:
        return f"{API_BASE}/competitions/U/seasons/{self.season_code}{path}"

    def _fetch_games(self) -> list[dict]:
        if self._games is not None:
            return self._games
        self._games = []
        if not self.code:
            print(f"  ⚠️  [{self.team.key}] eurocup_code mancante in config")
            return self._games
        raw = http_get_text(self._url(f"/games?teamCode={self.code}"))
        if not raw:
            print(f"  ⚠️  [{self.team.key}] EuroCup API nessuna risposta")
            return self._games
        try:
            payload = json.loads(raw)
            data = payload.get("data", []) if isinstance(payload, dict) else []
        except (json.JSONDecodeError, ValueError):
            print(f"  ⚠️  [{self.team.key}] EuroCup API JSON non valido")
            return self._games
        self._games = [g for g in data if isinstance(g, dict)]
        return self._games

    def fetch_schedule(self) -> list[Match]:
        matches: list[Match] = []
        for g in self._fetch_games():
            local = (g.get("local") or {}).get("club") or {}
            road = (g.get("road") or {}).get("club") or {}
            if local.get("code") != self.code:
                continue  # convenzione PWA: solo gare casa
            utc_raw = g.get("utcDate") or ""
            try:
                dt_utc = datetime.fromisoformat(utc_raw.replace("Z", "+00:00"))
                if dt_utc.tzinfo is None:
                    dt_utc = dt_utc.replace(tzinfo=timezone.utc)
                dt = dt_utc.astimezone(ROME)
            except ValueError:
                continue
            played = bool(g.get("played"))
            sh = (g.get("local") or {}).get("score") if played else None
            sa = (g.get("road") or {}).get("score") if played else None
            periods: list[tuple[int, int]] = []
            if played:
                lp = (g.get("local") or {}).get("partials") or {}
                rp = (g.get("road") or {}).get("partials") or {}
                for i in range(1, 5):
                    a, b = lp.get(f"partials{i}"), rp.get(f"partials{i}")
                    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                        periods.append((int(a), int(b)))
            phase_code = ((g.get("phaseType") or {}).get("code") or "RS").upper()
            phase = "regular" if phase_code == "RS" else "playoff"
            matches.append(Match(
                id=f"{self.team.key}_eurocup_{g.get('identifier') or g.get('gameCode')}",
                team_key=self.team.key,
                competition_id=self.comp.id,
                phase=phase,
                date=dt.strftime("%Y-%m-%d"),
                time=dt.strftime("%H:%M"),
                home=local.get("name") or self.team.display_name,
                away=road.get("name") or "",
                round=g.get("round") if isinstance(g.get("round"), int) else None,
                sh=int(sh) if isinstance(sh, (int, float)) else None,
                sa=int(sa) if isinstance(sa, (int, float)) else None,
                sources=["eurocup_api"],
                external_id=str(g.get("identifier")) if g.get("identifier") else None,
                periods=periods,
            ))
        matches.sort(key=lambda m: (m.date, m.time))
        if matches:
            print(f"  📋 [{self.team.key}] EuroCup: {len(matches)} gare casa (API ufficiale)")
        return matches

    def fetch_scores(self, matches: list[Match]) -> list[Match]:
        # Gli score arrivano già in fetch_schedule + merge; niente da fare.
        return matches

    def fetch_standing(self) -> Standing | None:
        games = self._fetch_games()
        played_rounds = [g["round"] for g in games
                         if g.get("played") and isinstance(g.get("round"), int)]
        if not played_rounds:
            return None
        for rnd in range(max(played_rounds), 0, -1):
            raw = http_get_text(self._url(f"/rounds/{rnd}/standings"))
            if not raw:
                continue
            try:
                groups = json.loads(raw)
            except (json.JSONDecodeError, ValueError):
                continue
            if not isinstance(groups, list) or not groups:
                continue  # round non giocato: [] → scala indietro
            for grp in groups:
                for entry in grp.get("standings", []):
                    club = entry.get("club") or {}
                    if club.get("code") != self.code:
                        continue
                    d = entry.get("data") or {}
                    try:
                        return Standing(
                            pos=int(d["position"]), pts=int(d["gamesWon"]) * 2,
                            w=int(d["gamesWon"]), l=int(d["gamesLost"]),
                        )
                    except (KeyError, TypeError, ValueError):
                        return None
            return None
        return None
