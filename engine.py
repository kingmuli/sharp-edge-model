import io
import csv
import math
from itertools import combinations
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import requests

EAT_TZ = timezone(timedelta(hours=3))

GEMINI_FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-neon",
]

# ==========================================
# MULTI-LEAGUE CONFIGURATION REGISTRY
# ==========================================
LEAGUES = {
    "epl": {
        "name": "Premier League",
        "fd_code": "E0",
        "espn_slug": "eng.1",
        "odds_key": "soccer_epl",
        "has_fd_csv": True,
        "has_odds_api": True,
    },
    "efl_champ": {
        "name": "EFL Championship",
        "fd_code": "E1",
        "espn_slug": "eng.2",
        "odds_key": "soccer_efl_champ",
        "has_fd_csv": True,
        "has_odds_api": True,
    },
    "efl_l1": {
        "name": "EFL League One",
        "fd_code": "E2",
        "espn_slug": "eng.3",
        "odds_key": "soccer_england_league1",
        "has_fd_csv": True,
        "has_odds_api": True,
    },
    "efl_l2": {
        "name": "EFL League Two",
        "fd_code": "E3",
        "espn_slug": "eng.4",
        "odds_key": "soccer_england_league2",
        "has_fd_csv": True,
        "has_odds_api": True,
    },
    "eng_nl": {
        "name": "English National League",
        "fd_code": "EC",
        "espn_slug": "eng.5",
        "odds_key": None,
        "has_fd_csv": True,
        "has_odds_api": False,
    },
    "laliga": {
        "name": "La Liga",
        "fd_code": "SP1",
        "espn_slug": "esp.1",
        "odds_key": "soccer_spain_la_liga",
        "has_fd_csv": True,
        "has_odds_api": True,
    },
    "seriea": {
        "name": "Serie A",
        "fd_code": "I1",
        "espn_slug": "ita.1",
        "odds_key": "soccer_italy_serie_a",
        "has_fd_csv": True,
        "has_odds_api": True,
    },
    "bundesliga": {
        "name": "Bundesliga",
        "fd_code": "D1",
        "espn_slug": "ger.1",
        "odds_key": "soccer_germany_bundesliga",
        "has_fd_csv": True,
        "has_odds_api": True,
    },
    "ucl": {
        "name": "UEFA Champions League",
        "fd_code": None,
        "espn_slug": "uefa.champions",
        "odds_key": "soccer_uefa_champs_league",
        "has_fd_csv": False,
        "has_odds_api": True,
    },
}

TEAM_NORMALIZER = {
    # Premier League
    "Manchester United": "Man United",
    "Manchester City": "Man City",
    "Nottingham Forest": "Nott'm Forest",
    "Newcastle United": "Newcastle",
    "Tottenham Hotspur": "Tottenham",
    "Wolverhampton Wanderers": "Wolves",
    "Brighton and Hove Albion": "Brighton",
    "Brighton & Hove Albion": "Brighton",
    "West Ham United": "West Ham",
    "Leicester City": "Leicester",
    "Ipswich Town": "Ipswich",
    "AFC Bournemouth": "Bournemouth",
    # EFL Championship / League One / League Two
    "Leeds United": "Leeds",
    "Sheffield United": "Sheffield United",
    "Sheffield Wednesday": "Sheffield Weds",
    "West Bromwich Albion": "West Brom",
    "Blackburn Rovers": "Blackburn",
    "Queens Park Rangers": "QPR",
    "Norwich City": "Norwich",
    "Coventry City": "Coventry",
    "Stoke City": "Stoke",
    "Swansea City": "Swansea",
    "Hull City": "Hull",
    "Cardiff City": "Cardiff",
    "Bristol City": "Bristol City",
    "Preston North End": "Preston",
    "Plymouth Argyle": "Plymouth",
    "Luton Town": "Luton",
    "Derby County": "Derby",
    "Oxford United": "Oxford",
    "Birmingham City": "Birmingham",
    "Huddersfield Town": "Huddersfield",
    "Rotherham United": "Rotherham",
    "Bolton Wanderers": "Bolton",
    "Peterborough United": "Peterborough",
    "Charlton Athletic": "Charlton",
    "Wigan Athletic": "Wigan",
    "Reading FC": "Reading",
    "Wycombe Wanderers": "Wycombe",
    "Lincoln City": "Lincoln",
    "Barnsley FC": "Barnsley",
    "Blackpool FC": "Blackpool",
    "Bristol Rovers": "Bristol Rvs",
    "Burton Albion": "Burton",
    "Cambridge United": "Cambridge",
    "Exeter City": "Exeter",
    "Leyton Orient": "Leyton Orient",
    "Mansfield Town": "Mansfield",
    "Northampton Town": "Northampton",
    "Shrewsbury Town": "Shrewsbury",
    "Stevenage FC": "Stevenage",
    "Stockport County": "Stockport",
    "Wrexham AFC": "Wrexham",
    "AFC Wimbledon": "AFC Wimbledon",
    "Accrington Stanley": "Accrington",
    "Barrow AFC": "Barrow",
    "Bradford City": "Bradford",
    "Carlisle United": "Carlisle",
    "Cheltenham Town": "Cheltenham",
    "Chesterfield FC": "Chesterfield",
    "Colchester United": "Colchester",
    "Crewe Alexandra": "Crewe",
    "Doncaster Rovers": "Doncaster",
    "Fleetwood Town": "Fleetwood Town",
    "Gillingham FC": "Gillingham",
    "Grimsby Town": "Grimsby",
    "Harrogate Town": "Harrogate",
    "Milton Keynes Dons": "Milton Keynes Dons",
    "Morecambe FC": "Morecambe",
    "Newport County": "Newport County",
    "Notts County": "Notts County",
    "Port Vale": "Port Vale",
    "Salford City": "Salford",
    "Swindon Town": "Swindon",
    "Tranmere Rovers": "Tranmere",
    "Walsall FC": "Walsall",
    # Spain
    "Atletico Madrid": "Ath Madrid",
    "Atlético Madrid": "Ath Madrid",
    "Athletic Bilbao": "Ath Bilbao",
    "Athletic Club": "Ath Bilbao",
    "Real Betis": "Betis",
    "Real Sociedad": "Sociedad",
    "Celta Vigo": "Celta",
    "Rayo Vallecano": "Vallecano",
    "Deportivo Alaves": "Alaves",
    "Alavés": "Alaves",
    "RCD Espanyol": "Espanyol",
    "RCD Mallorca": "Mallorca",
    # Italy
    "Inter Milan": "Inter",
    "Internazionale": "Inter",
    "AC Milan": "Milan",
    "AS Roma": "Roma",
    "Hellas Verona": "Verona",
    "Como 1907": "Como",
    # Germany
    "Bayern Munich": "Bayern Munich",
    "FC Bayern München": "Bayern Munich",
    "Bayer Leverkusen": "Leverkusen",
    "Borussia Dortmund": "Dortmund",
    "Borussia Monchengladbach": "M'gladbach",
    "Borussia Mönchengladbach": "M'gladbach",
    "Eintracht Frankfurt": "Ein Frankfurt",
    "RB Leipzig": "RB Leipzig",
    "VfB Stuttgart": "Stuttgart",
    "SC Freiburg": "Freiburg",
    "1. FSV Mainz 05": "Mainz",
    "FC Augsburg": "Augsburg",
    "1. FC Union Berlin": "Union Berlin",
    "VfL Wolfsburg": "Wolfsburg",
    "Werder Bremen": "Werder Bremen",
    "TSG Hoffenheim": "Hoffenheim",
    "FC St. Pauli": "St Pauli",
    # UCL / Europe
    "Paris Saint Germain": "Paris SG",
    "Paris Saint-Germain": "Paris SG",
    "PSV Eindhoven": "PSV",
    "Sporting Lisbon": "Sporting CP",
    "Club Brugge KV": "Club Brugge",
    "Red Bull Salzburg": "Salzburg",
    "RB Salzburg": "Salzburg",
    "Celtic FC": "Celtic",
    "Feyenoord Rotterdam": "Feyenoord",
    "SL Benfica": "Benfica",
    "FC Porto": "Porto",
    "AS Monaco": "Monaco",
    "Lille OSC": "Lille",
    "Stade Brestois 29": "Brest",
}


def norm_team(name: str) -> str:
    return TEAM_NORMALIZER.get(name, name)


def _parse_date(date_str: str) -> datetime:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except ValueError:
            continue
    return datetime.now()


def _safe_float(val: str | None, default: float = 0.0) -> float:
    if val in (None, ""):
        return default
    try:
        return float(val)
    except ValueError:
        return default


def _load_fd_rows(fd_code: str, season: str = "2627", prior_discount: float = 1.0) -> list[dict]:
    url = f"https://www.football-data.co.uk/mmz4281/{season}/{fd_code}.csv"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()

    reader = csv.DictReader(io.StringIO(resp.text))
    rows = []
    for r in reader:
        if (
            not r.get("HomeTeam")
            or not r.get("AwayTeam")
            or r.get("FTHG") in (None, "")
            or r.get("FTAG") in (None, "")
        ):
            continue
        try:
            hg = float(r["FTHG"])
            ag = float(r["FTAG"])

            # Shot Volume + Shots on Target Hybrid xG Proxy
            hst_val = _safe_float(r.get("HST"), -1.0)
            ast_val = _safe_float(r.get("AST"), -1.0)
            hs_val = _safe_float(r.get("HS"), -1.0)
            as_val = _safe_float(r.get("AS"), -1.0)

            if hst_val >= 0 and hs_val >= 0:
                h_perf = (0.65 * hg) + (0.25 * (hst_val * 0.30)) + (0.10 * (hs_val * 0.10))
            elif hst_val >= 0:
                h_perf = (0.65 * hg) + (0.35 * (hst_val * 0.31))
            else:
                h_perf = hg

            if ast_val >= 0 and as_val >= 0:
                a_perf = (0.65 * ag) + (0.25 * (ast_val * 0.30)) + (0.10 * (as_val * 0.10))
            elif ast_val >= 0:
                a_perf = (0.65 * ag) + (0.35 * (ast_val * 0.31))
            else:
                a_perf = ag

            # Corners & Red Cards
            hc = _safe_float(r.get("HC"), 5.0)
            ac = _safe_float(r.get("AC"), 4.5)
            hr = _safe_float(r.get("HR"), 0.0)
            ar = _safe_float(r.get("AR"), 0.0)
            has_red_card = (hr > 0.0) or (ar > 0.0)

            psh = _safe_float(r.get("PSH"), 0.0)
            psd = _safe_float(r.get("PSD"), 0.0)
            psa = _safe_float(r.get("PSA"), 0.0)

            b365h = _safe_float(r.get("B365H"), psh)
            b365d = _safe_float(r.get("B365D"), psd)
            b365a = _safe_float(r.get("B365A"), psa)

            rows.append({
                "date": _parse_date(r["Date"]),
                "home": norm_team(r["HomeTeam"].strip()),
                "away": norm_team(r["AwayTeam"].strip()),
                "hg": hg,
                "ag": ag,
                "h_perf": h_perf,
                "a_perf": a_perf,
                "hc": hc,
                "ac": ac,
                "has_red_card": has_red_card,
                "prior_discount": prior_discount,
                "psh": psh,
                "psd": psd,
                "psa": psa,
                "b365h": b365h,
                "b365d": b365d,
                "b365a": b365a,
                "source": f"Football-Data.co.uk ({fd_code})",
            })
        except ValueError:
            continue
    return rows


# ==========================================
# 1. MULTI-LEAGUE DATA INGESTION
# ==========================================
def fetch_league_data(league_id: str = "epl") -> list[dict]:
    cfg = LEAGUES.get(league_id, LEAGUES["epl"])
    if cfg["has_fd_csv"] and cfg["fd_code"]:
        try:
            current = _load_fd_rows(cfg["fd_code"], "2627", prior_discount=1.0)
        except Exception:
            current = []

        try:
            discount = 0.35 if current else 1.0
            prior = _load_fd_rows(cfg["fd_code"], "2526", prior_discount=discount)
        except Exception:
            prior = []

        return prior + current

    # UCL Proxy: pool Top-5 domestic leagues
    combined = []
    for code in ["E0", "SP1", "I1", "D1", "F1"]:
        try:
            combined.extend(_load_fd_rows(code, "2627", prior_discount=1.0))
        except Exception:
            try:
                combined.extend(_load_fd_rows(code, "2526", prior_discount=1.0))
            except Exception:
                continue
    for row in combined:
        row["source"] = "Top-5 Hybrid Pool (UCL Proxy)"
    return combined


# ==========================================
# 2. ESPN LIVE SCOREBOARD & AUTO-SETTLEMENT FEED
# ==========================================
def fetch_espn_scoreboard(league_id: str = "epl") -> list[dict]:
    cfg = LEAGUES.get(league_id, LEAGUES["epl"])
    slug = cfg.get("espn_slug")
    if not slug:
        return []

    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return []

    results = []
    for ev in data.get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        competitors = comp.get("competitors", [])
        if len(competitors) < 2:
            continue

        home_obj = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
        away_obj = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])

        home_name = norm_team(home_obj.get("team", {}).get("displayName", ""))
        away_name = norm_team(away_obj.get("team", {}).get("displayName", ""))

        status_type = ev.get("status", {}).get("type", {})
        state = status_type.get("state", "pre")
        detail = status_type.get("shortDetail", "")

        try:
            h_score = int(home_obj.get("score", 0))
            a_score = int(away_obj.get("score", 0))
        except ValueError:
            h_score, a_score = 0, 0

        results.append({
            "league_id": league_id,
            "league_name": cfg["name"],
            "match": f"{home_name} vs {away_name}",
            "home": home_name,
            "away": away_name,
            "state": state,
            "detail": detail,
            "home_score": h_score,
            "away_score": a_score,
        })
    return results


def fetch_all_espn_scores() -> list[dict]:
    events = []
    with ThreadPoolExecutor(max_workers=9) as pool:
        futures = [pool.submit(fetch_espn_scoreboard, lid) for lid in LEAGUES]
        for fut in futures:
            events.extend(fut.result())
    return events


# ==========================================
# 3. 3-PASS OPPONENT-ADJUSTED, RED-CARD DISCOUNTED RATINGS + CORNERS
# ==========================================
def build_team_ratings(rows: list[dict], half_life_days: int = 45) -> dict:
    if not rows:
        return {
            "league_h_avg": 1.5,
            "league_a_avg": 1.2,
            "league_h_corners": 5.2,
            "league_a_corners": 4.5,
            "latest_date": "N/A",
            "match_count": 0,
            "source": "No Data",
            "teams": {},
        }

    latest_date = max(r["date"] for r in rows)
    decay = math.log(2) / max(half_life_days, 1)

    total_w = 0.0
    weighted_h = 0.0
    weighted_a = 0.0
    weighted_hc = 0.0
    weighted_ac = 0.0
    teams_set = set()
    last_played = {}
    weights = []

    for r in rows:
        days_ago = max(0, (latest_date - r["date"]).days)
        w = math.exp(-decay * days_ago) * r.get("prior_discount", 1.0)
        # Discount noisy red-card matches by 50%
        if r.get("has_red_card"):
            w *= 0.50

        weights.append(w)
        total_w += w
        weighted_h += r["h_perf"] * w
        weighted_a += r["a_perf"] * w
        weighted_hc += r.get("hc", 5.0) * w
        weighted_ac += r.get("ac", 4.5) * w

        h_t, a_t, dt = r["home"], r["away"], r["date"]
        teams_set.add(h_t)
        teams_set.add(a_t)
        if h_t not in last_played or dt > last_played[h_t]:
            last_played[h_t] = dt
        if a_t not in last_played or dt > last_played[a_t]:
            last_played[a_t] = dt

    league_h_avg = weighted_h / total_w
    league_a_avg = weighted_a / total_w
    league_h_corners = weighted_hc / total_w
    league_a_corners = weighted_ac / total_w

    teams_sorted = sorted(teams_set)
    prior = 0.85

    # Initialize strength multipliers at 1.0 for 3-pass iterative opponent adjustment
    h_att = {t: 1.0 for t in teams_sorted}
    h_def = {t: 1.0 for t in teams_sorted}
    a_att = {t: 1.0 for t in teams_sorted}
    a_def = {t: 1.0 for t in teams_sorted}

    for _ in range(3):
        next_h_att, next_h_def = {}, {}
        next_a_att, next_a_def = {}, {}

        for team in teams_sorted:
            hw = prior
            aw = prior
            h_att_sum = prior * 1.0
            h_def_sum = prior * 1.0
            a_att_sum = prior * 1.0
            a_def_sum = prior * 1.0

            for r, w in zip(rows, weights):
                if r["home"] == team:
                    opp = r["away"]
                    opp_a_def = max(a_def.get(opp, 1.0), 0.35)
                    opp_a_att = max(a_att.get(opp, 1.0), 0.35)
                    hw += w
                    h_att_sum += (r["h_perf"] / (league_h_avg * opp_a_def)) * w
                    h_def_sum += (r["a_perf"] / (league_a_avg * opp_a_att)) * w
                elif r["away"] == team:
                    opp = r["home"]
                    opp_h_def = max(h_def.get(opp, 1.0), 0.35)
                    opp_h_att = max(h_att.get(opp, 1.0), 0.35)
                    aw += w
                    a_att_sum += (r["a_perf"] / (league_a_avg * opp_h_def)) * w
                    a_def_sum += (r["h_perf"] / (league_h_avg * opp_h_att)) * w

            next_h_att[team] = h_att_sum / hw
            next_h_def[team] = h_def_sum / hw
            next_a_att[team] = a_att_sum / aw
            next_a_def[team] = a_def_sum / aw

        h_att, h_def, a_att, a_def = next_h_att, next_h_def, next_a_att, next_a_def

    # Compute corner strength multipliers
    ratings = {}
    for team in teams_sorted:
        cw = prior
        cf_sum = prior * 1.0
        ca_sum = prior * 1.0
        for r, w in zip(rows, weights):
            if r["home"] == team:
                cw += w
                cf_sum += (r.get("hc", league_h_corners) / max(league_h_corners, 1.0)) * w
                ca_sum += (r.get("ac", league_a_corners) / max(league_a_corners, 1.0)) * w
            elif r["away"] == team:
                cw += w
                cf_sum += (r.get("ac", league_a_corners) / max(league_a_corners, 1.0)) * w
                ca_sum += (r.get("hc", league_h_corners) / max(league_h_corners, 1.0)) * w

        ratings[team] = {
            "home_attack": round(h_att[team], 3),
            "home_defense": round(h_def[team], 3),
            "away_attack": round(a_att[team], 3),
            "away_defense": round(a_def[team], 3),
            "corn_for": round(cf_sum / cw, 3),
            "corn_against": round(ca_sum / cw, 3),
            "last_played": last_played.get(team),
        }

    current_season_count = sum(1 for r in rows if r.get("prior_discount", 1.0) == 1.0)
    return {
        "league_h_avg": league_h_avg,
        "league_a_avg": league_a_avg,
        "league_h_corners": league_h_corners,
        "league_a_corners": league_a_corners,
        "latest_date": str(latest_date.date()),
        "match_count": current_season_count,
        "source": rows[-1]["source"],
        "teams": ratings,
    }


# ==========================================
# 4. KELLY STAKING + DIXON-COLES POISSON + CORNERS
# ==========================================
def calculate_kelly_stake(
    prob: float,
    decimal_odds: float,
    bankroll: float,
    kelly_fraction: float = 0.25,
    max_cap_pct: float = 0.025,
) -> float:
    if decimal_odds <= 1.0 or prob <= 0.0 or bankroll <= 0.0:
        return 0.0
    b = decimal_odds - 1.0
    q = 1.0 - prob
    full_kelly = (b * prob - q) / b
    if full_kelly <= 0:
        return 0.0
    fraction = min(full_kelly * kelly_fraction, max_cap_pct)
    return round(bankroll * fraction, 2)


def _dc_tau(hg: int, ag: int, lh: float, la: float, rho: float = -0.05) -> float:
    if hg == 0 and ag == 0:
        return 1.0 - (lh * la * rho)
    if hg == 1 and ag == 0:
        return 1.0 + (la * rho)
    if hg == 0 and ag == 1:
        return 1.0 + (lh * rho)
    if hg == 1 and ag == 1:
        return 1.0 - rho
    return 1.0


def _poisson(k: int, lam: float) -> float:
    return (lam**k * math.exp(-lam)) / math.factorial(k)


def predict_fixture(
    model: dict, home: str, away: str, kickoff_dt: datetime | None = None
) -> dict | None:
    teams = model["teams"]
    if home not in teams or away not in teams:
        return None

    lh = teams[home]["home_attack"] * teams[away]["away_defense"] * model["league_h_avg"]
    la = teams[away]["away_attack"] * teams[home]["home_defense"] * model["league_a_avg"]

    proj_ch = teams[home]["corn_for"] * teams[away]["corn_against"] * model.get("league_h_corners", 5.2)
    proj_ca = teams[away]["corn_for"] * teams[home]["corn_against"] * model.get("league_a_corners", 4.5)

    fatigue_note = None
    if kickoff_dt and teams[home].get("last_played") and teams[away].get("last_played"):
        h_rest = (kickoff_dt.replace(tzinfo=None) - teams[home]["last_played"]).days
        a_rest = (kickoff_dt.replace(tzinfo=None) - teams[away]["last_played"]).days

        if 1 <= h_rest <= 3 and a_rest >= 6:
            lh *= 0.94
            la *= 1.04
            fatigue_note = f"{home} short rest ({h_rest}d vs {a_rest}d)"
        elif 1 <= a_rest <= 3 and h_rest >= 6:
            la *= 0.94
            lh *= 1.04
            fatigue_note = f"{away} short rest ({a_rest}d vs {h_rest}d)"

    p_h = p_d = p_a = p_o25 = p_u25 = p_btts = 0.0
    scores = []

    for hg in range(9):
        for ag in range(9):
            p = _poisson(hg, lh) * _poisson(ag, la) * _dc_tau(hg, ag, lh, la)
            scores.append((f"{hg}-{ag}", p))
            if hg > ag:
                p_h += p
            elif hg == ag:
                p_d += p
            else:
                p_a += p

            if (hg + ag) > 2.5:
                p_o25 += p
            else:
                p_u25 += p

            if hg > 0 and ag > 0:
                p_btts += p

    tot = p_h + p_d + p_a
    nh, nd, na = p_h / tot, p_d / tot, p_a / tot
    dnb_h = nh / (nh + na) if (nh + na) > 0 else 0.5
    dnb_a = na / (nh + na) if (nh + na) > 0 else 0.5

    scores.sort(key=lambda x: x[1], reverse=True)
    top_3 = [f"{s[0]} ({s[1]/tot*100:.1f}%)" for s in scores[:3]]

    return {
        "home": home,
        "away": away,
        "proj_xg_home": round(lh, 2),
        "proj_xg_away": round(la, 2),
        "proj_corners_home": round(proj_ch, 1),
        "proj_corners_away": round(proj_ca, 1),
        "fatigue_note": fatigue_note,
        "probs": {
            "Home": nh,
            "Draw": nd,
            "Away": na,
            "Over 2.5": p_o25 / tot,
            "Under 2.5": p_u25 / tot,
            "BTTS Yes": p_btts / tot,
            "Home DNB": dnb_h,
            "Away DNB": dnb_a,
        },
        "top_score": top_3[0],
        "top_3_scores": top_3,
    }


# ==========================================
# 5. LIVE SCANNER + PINNACLE GUARDRAIL + QUARTER-KELLY
# ==========================================
def scan_live_market(
    api_key: str,
    model: dict,
    league_id: str = "epl",
    flat_stake: float = 100.0,
    min_ev_pct: float = 3.0,
    bankroll: float = 10000.0,
    sharp_blend_weight: float = 0.35,
) -> dict:
    cfg = LEAGUES.get(league_id, LEAGUES["epl"])
    if not cfg.get("has_odds_api") or not cfg.get("odds_key"):
        return {
            "error": None,
            "info_note": f"{cfg['name']} is not covered on The Odds API live feed—use the Custom Matchup Simulator, ESPN Live Scores, or Backtester.",
            "matches": [],
            "credits": "N/A",
        }

    if not api_key or api_key == "paste_your_free_api_key_here":
        return {"error": "Missing ODDS_API_KEY in .env file.", "matches": [], "credits": "N/A"}

    url = f"https://api.the-odds-api.com/v4/sports/{cfg['odds_key']}/odds/"
    params = {
        "apiKey": api_key,
        "regions": "uk,eu",
        "markets": "h2h,totals",
        "oddsFormat": "decimal",
    }

    resp = requests.get(url, params=params, timeout=15)
    if resp.status_code != 200:
        return {"error": f"Odds API Error {resp.status_code}: {resp.text}", "matches": [], "credits": "0"}

    credits_left = resp.headers.get("x-requests-remaining", "?")
    fixtures = resp.json()
    analyzed = []

    for fx in fixtures:
        h_raw, a_raw = fx["home_team"], fx["away_team"]
        home, away = norm_team(h_raw), norm_team(a_raw)
        kickoff_utc = datetime.fromisoformat(fx["commence_time"].replace("Z", "+00:00"))
        kickoff_eat = kickoff_utc.astimezone(EAT_TZ).strftime("%a, %d %b • %I:%M %p EAT")

        pred = predict_fixture(model, home, away, kickoff_dt=kickoff_utc)
        if not pred:
            continue

        best = {
            "Home": (0.0, "-"),
            "Draw": (0.0, "-"),
            "Away": (0.0, "-"),
            "Over 2.5": (0.0, "-"),
            "Under 2.5": (0.0, "-"),
            "BTTS Yes": (0.0, "-"),
        }
        pinnacle_raw = {}

        for bookie in fx.get("bookmakers", []):
            b_key = bookie["key"]
            b_name = bookie["title"]
            for mkt in bookie.get("markets", []):
                if mkt["key"] == "h2h":
                    for o in mkt["outcomes"]:
                        price = float(o["price"])
                        if o["name"] == h_raw:
                            if price > best["Home"][0]:
                                best["Home"] = (price, b_name)
                            if b_key == "pinnacle":
                                pinnacle_raw["Home"] = price
                        elif o["name"] == a_raw:
                            if price > best["Away"][0]:
                                best["Away"] = (price, b_name)
                            if b_key == "pinnacle":
                                pinnacle_raw["Away"] = price
                        elif o["name"] == "Draw":
                            if price > best["Draw"][0]:
                                best["Draw"] = (price, b_name)
                            if b_key == "pinnacle":
                                pinnacle_raw["Draw"] = price

                elif mkt["key"] == "totals":
                    for o in mkt["outcomes"]:
                        if o.get("point") == 2.5:
                            price = float(o["price"])
                            if o["name"] == "Over":
                                if price > best["Over 2.5"][0]:
                                    best["Over 2.5"] = (price, b_name)
                                if b_key == "pinnacle":
                                    pinnacle_raw["Over 2.5"] = price
                            elif o["name"] == "Under":
                                if price > best["Under 2.5"][0]:
                                    best["Under 2.5"] = (price, b_name)
                                if b_key == "pinnacle":
                                    pinnacle_raw["Under 2.5"] = price

        pin_true = {}
        if all(k in pinnacle_raw for k in ("Home", "Draw", "Away")):
            vig_1x2 = sum(1.0 / pinnacle_raw[k] for k in ("Home", "Draw", "Away"))
            for k in ("Home", "Draw", "Away"):
                pin_true[k] = (1.0 / pinnacle_raw[k]) / vig_1x2

        if "Over 2.5" in pinnacle_raw and "Under 2.5" in pinnacle_raw:
            vig_ou = (1.0 / pinnacle_raw["Over 2.5"]) + (1.0 / pinnacle_raw["Under 2.5"])
            pin_true["Over 2.5"] = (1.0 / pinnacle_raw["Over 2.5"]) / vig_ou
            pin_true["Under 2.5"] = (1.0 / pinnacle_raw["Under 2.5"]) / vig_ou

        arb_pct = 0.0
        if all(best[k][0] > 1.0 for k in ("Home", "Draw", "Away")):
            inv_sum = sum(1.0 / best[k][0] for k in ("Home", "Draw", "Away"))
            if inv_sum < 1.0:
                arb_pct = round((1.0 - inv_sum) * 100, 2)

        markets_eval = []
        for m_name in ["Home", "Draw", "Away", "Over 2.5", "Under 2.5", "BTTS Yes"]:
            price, b_name = best[m_name]
            raw_model_p = pred["probs"][m_name]

            steam_warning = False
            if m_name in pin_true:
                p_sharp = pin_true[m_name]
                final_p = ((1.0 - sharp_blend_weight) * raw_model_p) + (sharp_blend_weight * p_sharp)
                if (raw_model_p - p_sharp) > 0.08:
                    steam_warning = True
            else:
                final_p = raw_model_p

            fair_odds = round(1.0 / final_p, 2)
            ev_pct = round(((final_p * price) - 1.0) * 100, 2) if price > 1.0 else -100.0
            is_val = (min_ev_pct <= ev_pct <= 15.0) and (1.35 <= price <= 4.20) and not steam_warning

            kelly_amt = calculate_kelly_stake(final_p, price, bankroll) if is_val else 0.0
            rec_stake = kelly_amt if kelly_amt >= 20.0 else (round(flat_stake, 2) if is_val else 0.0)

            markets_eval.append({
                "market": m_name,
                "model_prob": round(final_p * 100, 1),
                "fair_odds": fair_odds,
                "pin_odds": round(1.0 / pin_true[m_name], 2) if m_name in pin_true else None,
                "best_odds": price,
                "bookmaker": b_name,
                "ev_pct": ev_pct,
                "is_value": is_val,
                "steam_warning": steam_warning,
                "kelly_stake": kelly_amt,
                "stake": rec_stake,
            })

        analyzed.append({
            "league_id": league_id,
            "league_name": cfg["name"],
            "kickoff": kickoff_eat,
            "home": home,
            "away": away,
            "proj_xg": f"{pred['proj_xg_home']} - {pred['proj_xg_away']}",
            "proj_corners": f"{pred['proj_corners_home']} - {pred['proj_corners_away']}",
            "top_score": pred["top_score"],
            "top_3_scores": ", ".join(pred["top_3_scores"]),
            "fatigue_note": pred["fatigue_note"],
            "arb_pct": arb_pct,
            "markets": markets_eval,
        })

    return {"error": None, "info_note": None, "matches": analyzed, "credits": credits_left}


# ==========================================
# 6. MULTI-LEAGUE & ALL-MATCHES PARLAY BUILDERS
# ==========================================
def build_parlay_ticket(
    picks: list[dict],
    bankroll: float = 10000.0,
    mode: str = "all",
    max_legs: int = 4,
) -> dict:
    """
    Builds a multi-leg +EV parlay ticket:
      - mode='cross_league': max 1 highest-EV pick per distinct league
      - mode='all': top +EV picks across all matches (max 1 pick per match)
      - mode='custom': uses the exact user-selected legs passed in `picks`
    """
    if mode == "custom":
        selected = [p for p in picks if float(p.get("best_odds", 0)) > 1.01]
    else:
        valid = [
            p for p in picks
            if float(p.get("ev_pct", 0)) > 0
            and float(p.get("best_odds", 0)) > 1.01
            and float(p.get("model_prob", 0)) > 0
        ]
        valid.sort(key=lambda x: float(x["ev_pct"]), reverse=True)

        selected = []
        seen_matches = set()
        seen_leagues = set()

        for p in valid:
            m_key = p["match"]
            l_key = p.get("league_name", "Unknown")
            if m_key in seen_matches:
                continue
            if mode == "cross_league" and l_key in seen_leagues:
                continue

            selected.append(p)
            seen_matches.add(m_key)
            seen_leagues.add(l_key)
            if len(selected) >= max_legs:
                break

    if len(selected) < 2:
        return {
            "error": "Need at least 2 qualifying +EV matches to construct a parlay.",
            "mode": mode,
            "legs": selected,
            "leg_count": len(selected),
        }

    combined_odds = 1.0
    joint_prob = 1.0
    short_names = []
    leg_labels = []

    for leg in selected:
        o_val = float(leg["best_odds"])
        p_val = float(leg["model_prob"]) / 100.0
        combined_odds *= o_val
        joint_prob *= p_val
        short_names.append(f"{leg['match']} [{leg['market']}]")
        leg_labels.append(f"{leg['match']} ({leg['market']} @ {o_val:.2f})")

    parlay_ev = ((joint_prob * combined_odds) - 1.0) * 100.0
    # 1/8th Kelly sizing for multi-leg variance protection
    stake = calculate_kelly_stake(joint_prob, combined_odds, bankroll, kelly_fraction=0.125, max_cap_pct=0.015)
    if stake < 20.0 and parlay_ev > 0:
        stake = 50.0

    return {
        "error": None,
        "mode": mode,
        "title": " + ".join(short_names),
        "legs": selected,
        "leg_labels": leg_labels,
        "leg_count": len(selected),
        "combined_odds": round(combined_odds, 2),
        "joint_prob_pct": round(joint_prob * 100, 1),
        "parlay_ev_pct": round(parlay_ev, 1),
        "recommended_stake": round(stake, 2),
        "potential_payout": round(stake * combined_odds, 2),
    }


def build_top_parlays(picks: list[dict], legs: int = 2, max_results: int = 6) -> list[dict]:
    if len(picks) < legs:
        return []

    parlays = []
    for combo in combinations(picks[:14], legs):
        matches = {leg["match"] for leg in combo}
        if len(matches) < legs:
            continue

        combined_prob = 1.0
        combined_odds = 1.0
        leg_labels = []
        short_names = []

        for leg in combo:
            combined_prob *= (leg["model_prob"] / 100.0)
            combined_odds *= leg["best_odds"]
            leg_labels.append(f"{leg['match']} ({leg['market']} @ {leg['best_odds']:.2f})")
            short_names.append(f"{leg['match']} [{leg['market']}]")

        ev_pct = ((combined_prob * combined_odds) - 1.0) * 100.0
        if ev_pct <= 0:
            continue

        parlays.append({
            "legs_count": legs,
            "title": " + ".join(short_names),
            "legs": leg_labels,
            "combined_prob": round(combined_prob * 100, 1),
            "combined_odds": round(combined_odds, 2),
            "ev_pct": round(ev_pct, 1),
            "suggested_stake": 50.0,
        })

    parlays.sort(key=lambda x: x["ev_pct"], reverse=True)
    return parlays[:max_results]


def scan_all_leagues(
    api_key: str,
    league_params_map: dict,
    flat_stake: float = 100.0,
    bankroll: float = 10000.0,
) -> dict:
    if not api_key or api_key == "paste_your_free_api_key_here":
        return {
            "error": "Missing ODDS_API_KEY in .env file.",
            "picks": [],
            "parlays_2leg": [],
            "cross_league_parlay": None,
            "all_matches_parlay": None,
            "credits": "N/A",
            "leagues_scanned": 0,
        }

    target_leagues = [lid for lid, cfg in LEAGUES.items() if cfg.get("has_odds_api")]

    def _scan_one(lid: str) -> dict:
        hl, min_ev = league_params_map.get(lid, (45, 3.0))
        rows = fetch_league_data(league_id=lid)
        model = build_team_ratings(rows, half_life_days=hl)
        res = scan_live_market(
            api_key=api_key,
            model=model,
            league_id=lid,
            flat_stake=flat_stake,
            min_ev_pct=min_ev,
            bankroll=bankroll,
        )
        return {"league_id": lid, "league_name": LEAGUES[lid]["name"], "res": res}

    all_picks = []
    errors = []
    min_credits = None

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_scan_one, lid) for lid in target_leagues]
        for fut in futures:
            item = fut.result()
            res = item["res"]
            if res.get("error"):
                errors.append(f"{item['league_name']}: {res['error']}")
                continue

            c_val = res.get("credits")
            if isinstance(c_val, str) and c_val.isdigit():
                c_int = int(c_val)
                min_credits = c_int if min_credits is None else min(min_credits, c_int)

            for m in res.get("matches", []):
                for mkt in m.get("markets", []):
                    if mkt["is_value"]:
                        all_picks.append({
                            "league_id": item["league_id"],
                            "league_name": item["league_name"],
                            "kickoff": m["kickoff"],
                            "match": f"{m['home']} vs {m['away']}",
                            "proj_xg": m["proj_xg"],
                            "proj_corners": m["proj_corners"],
                            "fatigue_note": m["fatigue_note"],
                            "market": mkt["market"],
                            "model_prob": mkt["model_prob"],
                            "fair_odds": mkt["fair_odds"],
                            "pin_odds": mkt["pin_odds"],
                            "best_odds": mkt["best_odds"],
                            "bookmaker": mkt["bookmaker"],
                            "ev_pct": mkt["ev_pct"],
                            "stake": mkt["stake"],
                        })

    all_picks.sort(key=lambda x: x["ev_pct"], reverse=True)
    parlays_2leg = build_top_parlays(all_picks, legs=2, max_results=6)
    cross_league_ticket = build_parlay_ticket(all_picks, bankroll=bankroll, mode="cross_league", max_legs=4)
    all_matches_ticket = build_parlay_ticket(all_picks, bankroll=bankroll, mode="all", max_legs=4)

    return {
        "error": errors[0] if (errors and not all_picks) else None,
        "picks": all_picks,
        "parlays_2leg": parlays_2leg,
        "cross_league_parlay": cross_league_ticket,
        "all_matches_parlay": all_matches_ticket,
        "credits": str(min_credits) if min_credits is not None else "?",
        "leagues_scanned": len(target_leagues),
    }


# ==========================================
# 7. CALIBRATED WALK-FORWARD BACKTESTER
# ==========================================
def run_pinnacle_backtest(
    league_id: str = "epl",
    seasons: list[str] = ["2425", "2526", "2627"],
    half_life_days: int = 45,
    min_ev_pct: float = 3.0,
) -> dict:
    cfg = LEAGUES.get(league_id, LEAGUES["epl"])
    if not cfg["has_fd_csv"] or not cfg["fd_code"]:
        return {"error": f"Historical closing CSVs are only available for domestic leagues (not {cfg['name']})."}

    hist = []
    for s in seasons:
        try:
            rows = _load_fd_rows(cfg["fd_code"], s, prior_discount=1.0)
            hist.extend([r for r in rows if r["psh"] > 1.0 and r["psd"] > 1.0 and r["psa"] > 1.0])
        except Exception:
            continue

    if not hist:
        return {"error": f"Could not load historical CSVs for {cfg['name']}."}

    hist.sort(key=lambda x: x["date"])
    bets = 0
    wins = 0
    profit = 0.0
    clv_list = []
    min_ev_dec = min_ev_pct / 100.0

    for i in range(250, len(hist)):
        row = hist[i]
        past = [r for r in hist[:i] if r["date"] < row["date"]]
        if len(past) < 150:
            continue

        model = build_team_ratings(past, half_life_days=half_life_days)
        pred = predict_fixture(model, row["home"], row["away"], kickoff_dt=row["date"])
        if not pred:
            continue

        actual = "Home" if row["hg"] > row["ag"] else ("Draw" if row["hg"] == row["ag"] else "Away")
        pin = {"Home": row["psh"], "Draw": row["psd"], "Away": row["psa"]}
        soft = {"Home": row["b365h"], "Draw": row["b365d"], "Away": row["b365a"]}

        vig = sum(1.0 / v for v in pin.values())
        pin_no_vig_odds = {k: vig * pin[k] for k in ("Home", "Draw", "Away")}

        for side in ["Home", "Draw", "Away"]:
            p = pred["probs"][side]
            book_o = soft[side]
            ev = (p * book_o) - 1.0

            if min_ev_dec <= ev <= 0.15 and 1.35 <= book_o <= 4.20:
                bets += 1
                if actual == side:
                    wins += 1
                    profit += (book_o - 1.0) * 100.0
                else:
                    profit -= 100.0
                clv_list.append((book_o / pin_no_vig_odds[side]) - 1.0)

    total_staked = bets * 100.0
    roi = round((profit / total_staked) * 100, 2) if bets else 0.0
    win_rate = round((wins / bets) * 100, 1) if bets else 0.0
    avg_clv = round((sum(clv_list) / len(clv_list)) * 100, 2) if clv_list else 0.0

    return {
        "league_name": cfg["name"],
        "half_life_days": half_life_days,
        "min_ev_pct": min_ev_pct,
        "total_bets": bets,
        "win_rate": win_rate,
        "net_kes": round(profit, 2),
        "roi_pct": roi,
        "avg_clv_pct": avg_clv,
    }


# ==========================================
# 8. SINGLE-LEAGUE GRID-SEARCH OPTIMIZER
# ==========================================
def optimize_single_league(league_id: str) -> dict:
    cfg = LEAGUES.get(league_id, LEAGUES["epl"])
    if not cfg.get("has_fd_csv") or not cfg.get("fd_code"):
        return {"error": f"{cfg['name']} uses European pool ratings and has no standalone domestic CSV to optimize."}

    hist = []
    for s in ["2425", "2526", "2627"]:
        try:
            rows = _load_fd_rows(cfg["fd_code"], s, prior_discount=1.0)
            hist.extend([r for r in rows if r["psh"] > 1.0 and r["psd"] > 1.0 and r["psa"] > 1.0])
        except Exception:
            continue

    hist.sort(key=lambda x: x["date"])
    if len(hist) < 320:
        return {"error": f"Not enough historical matches ({len(hist)}) found for {cfg['name']}."}

    half_life_grid = [30, 45, 60, 90]
    min_ev_grid = [0.02, 0.03, 0.04, 0.05]
    results_table = []

    for half_life in half_life_grid:
        cached_preds = []
        for i in range(250, len(hist)):
            row = hist[i]
            past = [r for r in hist[:i] if r["date"] < row["date"]]
            if len(past) < 150:
                continue

            model = build_team_ratings(past, half_life_days=half_life)
            pred = predict_fixture(model, row["home"], row["away"], kickoff_dt=row["date"])
            if not pred:
                continue

            actual = "Home" if row["hg"] > row["ag"] else ("Draw" if row["hg"] == row["ag"] else "Away")
            pin = {"Home": row["psh"], "Draw": row["psd"], "Away": row["psa"]}
            soft = {"Home": row["b365h"], "Draw": row["b365d"], "Away": row["b365a"]}
            vig = sum(1.0 / v for v in pin.values())
            pin_no_vig = {k: vig * pin[k] for k in ("Home", "Draw", "Away")}
            cached_preds.append((pred["probs"], soft, pin_no_vig, actual))

        for min_ev in min_ev_grid:
            bets = 0
            wins = 0
            profit_kes = 0.0
            clv_sum = 0.0

            for probs, soft, pin_no_vig, actual in cached_preds:
                for side in ("Home", "Draw", "Away"):
                    p = probs[side]
                    book_o = soft[side]
                    ev = (p * book_o) - 1.0

                    if min_ev <= ev <= 0.15 and 1.35 <= book_o <= 4.20:
                        bets += 1
                        if actual == side:
                            wins += 1
                            profit_kes += (book_o - 1.0) * 100.0
                        else:
                            profit_kes -= 100.0
                        clv_sum += (book_o / pin_no_vig[side]) - 1.0

            if bets < 35:
                continue

            roi = (profit_kes / (bets * 100.0)) * 100.0
            avg_clv = (clv_sum / bets) * 100.0
            win_rate = (wins / bets) * 100.0
            score = (0.6 * roi) + (2.0 * avg_clv)

            results_table.append({
                "half_life_days": half_life,
                "min_ev_pct": round(min_ev * 100, 1),
                "bets": bets,
                "win_rate": round(win_rate, 1),
                "net_kes": round(profit_kes, 2),
                "roi_pct": round(roi, 2),
                "avg_clv_pct": round(avg_clv, 2),
                "score": round(score, 2),
            })

    if not results_table:
        return {"error": f"No parameter pairs met the 35-bet minimum sample for {cfg['name']}."}

    results_table.sort(key=lambda x: x["score"], reverse=True)
    best = results_table[0]

    return {
        "error": None,
        "league_id": league_id,
        "league_name": cfg["name"],
        "best": {
            "half_life_days": best["half_life_days"],
            "min_ev_pct": best["min_ev_pct"],
            "backtest_roi_pct": best["roi_pct"],
            "backtest_clv_pct": best["avg_clv_pct"],
            "sample_bets": best["bets"],
        },
        "top_5": results_table[:5],
    }


# ==========================================
# 9. GEMINI AI ANALYST WITH AUTOMATIC FALLBACK CHAIN
# ==========================================
def call_gemini_with_fallback(prompt: str, gemini_api_key: str, timeout: int = 18) -> str:
    if not gemini_api_key:
        return "Add GEMINI_API_KEY to your .env file to enable AI Match Briefings & Audits."

    last_err = ""
    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    for model_id in GEMINI_FALLBACK_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={gemini_api_key}"
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
            if resp.status_code == 404:
                last_err = f"{model_id} returned 404"
                continue
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    return parts[0].get("text", "").strip()
        except Exception as e:
            last_err = str(e)
            continue

    return f"AI Briefing unavailable: All fallback models failed ({last_err})"


def explain_edge_with_ai(
    gemini_api_key: str,
    league_name: str,
    match_name: str,
    proj_xg: str,
    proj_corners: str,
    fatigue_note: str | None,
    market: str,
    model_prob: float,
    fair_odds: float,
    pin_odds: float | None,
    best_odds: float,
    bookmaker: str,
    ev_pct: float,
    kelly_stake: float,
) -> str:
    prompt = f"""You are a sharp quantitative football betting analyst assisting a disciplined +EV bettor.
Explain this mathematical edge clearly in 3 concise bullet points (under 95 words total):
- League: {league_name}
- Match: {match_name}
- Model Projected xG: {proj_xg} | Projected Corners: {proj_corners}
- Fatigue / Schedule Factor: {fatigue_note or "Normal rest for both teams"}
- Recommended Market: {market}
- Model Win Probability: {model_prob}% (Fair Odds: {fair_odds})
- Pinnacle No-Vig Sharp Price: {pin_odds or "N/A"}
- Best Available Bookmaker: {bookmaker} @ {best_odds}
- Calculated Edge: +{ev_pct}% EV | Quarter-Kelly Stake: KES {kelly_stake}

Cover: (1) Why the opponent-adjusted model sees value here, (2) How the price compares to Pinnacle, and (3) One pre-kickoff team news risk to verify before placing the stake."""
    return call_gemini_with_fallback(prompt, gemini_api_key)