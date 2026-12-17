import os
import csv
import json
import time
import uuid
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv, dotenv_values
from fastapi import FastAPI, Request, Form, Query, Body
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from engine import (
    LEAGUES,
    fetch_league_data,
    fetch_espn_scoreboard,
    fetch_all_espn_scores,
    build_team_ratings,
    predict_fixture,
    scan_live_market,
    scan_all_leagues,
    build_parlay_ticket,
    run_pinnacle_backtest,
    optimize_single_league,
    call_gemini_with_fallback,
    explain_edge_with_ai,
)

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
LEAGUE_CFG_PATH = BASE_DIR / "league_config.json"
load_dotenv(dotenv_path=ENV_PATH, override=True)

app = FastAPI(title="SharpEdge Pro xG Terminal")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

CSV_LOG_FILE = BASE_DIR / "bets_log.csv"
CSV_HEADERS = [
    "ID", "Timestamp", "League", "Match", "Pick", "Bookmaker",
    "Odds", "Closing_Odds", "Model_Prob", "EV_Pct", "Stake", "Result", "Profit"
]

# ==========================================
# FAST IN-MEMORY TTL CACHE
# ==========================================
_CACHE: dict[str, tuple[float, object]] = {}


def cache_get(key: str, ttl_seconds: int):
    entry = _CACHE.get(key)
    if entry and (time.time() - entry[0]) < ttl_seconds:
        return entry[1]
    return None


def cache_set(key: str, value: object):
    _CACHE[key] = (time.time(), value)


def get_config() -> dict:
    load_dotenv(dotenv_path=ENV_PATH, override=True)
    file_vals = dotenv_values(ENV_PATH) if ENV_PATH.exists() else {}
    return {
        "api_key": (file_vals.get("ODDS_API_KEY") or os.getenv("ODDS_API_KEY", "")).strip(),
        "gemini_key": (file_vals.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY", "")).strip(),
        "bankroll": float(file_vals.get("BANKROLL") or os.getenv("BANKROLL", "10000")),
        "flat_stake": float(file_vals.get("FLAT_STAKE") or os.getenv("FLAT_STAKE", "100")),
        "min_ev": float(file_vals.get("MIN_EV_PCT") or os.getenv("MIN_EV_PCT", "3.0")),
    }


def get_league_params(league_id: str, default_ev: float) -> tuple[int, float, bool]:
    if LEAGUE_CFG_PATH.exists():
        try:
            data = json.loads(LEAGUE_CFG_PATH.read_text(encoding="utf-8"))
            if league_id in data:
                return (
                    int(data[league_id]["half_life_days"]),
                    float(data[league_id]["min_ev_pct"]),
                    True,
                )
        except Exception:
            pass
    return 45, default_ev, False


def get_cached_model(league_id: str, half_life: int) -> dict:
    c_key = f"model:{league_id}:{half_life}"
    cached = cache_get(c_key, ttl_seconds=900)
    if cached is not None:
        return cached
    rows = fetch_league_data(league_id=league_id)
    model = build_team_ratings(rows, half_life_days=half_life)
    cache_set(c_key, model)
    return model


def get_cached_scan(
    api_key: str,
    model: dict,
    league_id: str,
    flat_stake: float,
    min_ev: float,
    bankroll: float,
    force: bool = False,
) -> dict:
    c_key = f"scan:{league_id}:{min_ev}:{flat_stake}:{bankroll}"
    if not force:
        cached = cache_get(c_key, ttl_seconds=120)
        if cached is not None:
            return cached
    res = scan_live_market(
        api_key=api_key,
        model=model,
        league_id=league_id,
        flat_stake=flat_stake,
        min_ev_pct=min_ev,
        bankroll=bankroll,
    )
    if not res.get("error"):
        cache_set(c_key, res)
    return res


def get_cached_espn(league_id: str) -> list[dict]:
    c_key = f"espn:{league_id}"
    cached = cache_get(c_key, ttl_seconds=60)
    if cached is not None:
        return cached
    scores = fetch_espn_scoreboard(league_id=league_id)
    cache_set(c_key, scores)
    return scores


def ensure_csv_exists():
    if not CSV_LOG_FILE.exists():
        with open(CSV_LOG_FILE, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_HEADERS)


def _clean_num(val: str | None) -> float:
    return float(str(val or "0").replace("KES", "").replace("$", "").strip() or 0.0)


def read_logged_bets_and_stats(starting_bankroll: float = 10000.0) -> tuple[list[dict], dict]:
    ensure_csv_exists()
    with open(CSV_LOG_FILE, mode="r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    total_staked = 0.0
    net_profit = 0.0
    wins = 0
    settled_count = 0
    pending_count = 0

    equity = starting_bankroll
    peak_equity = starting_bankroll
    max_dd_kes = 0.0
    max_dd_pct = 0.0
    clv_samples = []

    for r in rows:
        res = r.get("Result", "PENDING")
        stake_val = _clean_num(r.get("Stake", "0"))
        profit_val = _clean_num(r.get("Profit", "0"))
        taken_odds = _clean_num(r.get("Odds", "0"))
        close_odds = _clean_num(r.get("Closing_Odds", "0"))

        if taken_odds > 1.0 and close_odds > 1.0:
            clv_samples.append(((taken_odds / close_odds) - 1.0) * 100.0)

        if res in ("WON", "LOST"):
            settled_count += 1
            total_staked += stake_val
            net_profit += profit_val
            equity += profit_val
            if equity > peak_equity:
                peak_equity = equity
            dd = peak_equity - equity
            if dd > max_dd_kes:
                max_dd_kes = dd
                max_dd_pct = (dd / peak_equity * 100.0) if peak_equity > 0 else 0.0
            if res == "WON":
                wins += 1
        elif res == "PENDING":
            pending_count += 1

    roi = round((net_profit / total_staked) * 100, 1) if total_staked > 0 else 0.0
    win_rate = round((wins / settled_count) * 100, 1) if settled_count > 0 else 0.0
    avg_clv = round(sum(clv_samples) / len(clv_samples), 2) if clv_samples else 0.0

    stats = {
        "net_profit": round(net_profit, 2),
        "total_staked": round(total_staked, 2),
        "roi": roi,
        "win_rate": win_rate,
        "settled_count": settled_count,
        "pending_count": pending_count,
        "avg_clv": avg_clv,
        "max_dd_kes": round(max_dd_kes, 2),
        "max_dd_pct": round(max_dd_pct, 1),
    }
    return rows[::-1], stats


def _evaluate_pick(pick: str, h_goals: int, a_goals: int) -> str | None:
    if pick == "Home":
        return "WON" if h_goals > a_goals else "LOST"
    if pick == "Away":
        return "WON" if a_goals > h_goals else "LOST"
    if pick == "Draw":
        return "WON" if h_goals == a_goals else "LOST"
    if pick == "Over 2.5":
        return "WON" if (h_goals + a_goals) > 2 else "LOST"
    if pick == "Under 2.5":
        return "WON" if (h_goals + a_goals) <= 2 else "LOST"
    if pick == "BTTS Yes":
        return "WON" if (h_goals > 0 and a_goals > 0) else "LOST"
    return None


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, league: str = Query(default="epl"), refresh: int = Query(default=0)):
    if league not in LEAGUES:
        league = "epl"

    cfg = get_config()
    half_life, active_min_ev, is_optimized = get_league_params(league, cfg["min_ev"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_model = pool.submit(get_cached_model, league, half_life)
        f_espn = pool.submit(get_cached_espn, league)
        model = f_model.result()
        espn_scores = f_espn.result()

    logged_bets, tracker_stats = read_logged_bets_and_stats(starting_bankroll=cfg["bankroll"])
    live_bankroll = max(100.0, cfg["bankroll"] + tracker_stats["net_profit"])

    market_scan = get_cached_scan(
        api_key=cfg["api_key"],
        model=model,
        league_id=league,
        flat_stake=cfg["flat_stake"],
        min_ev=active_min_ev,
        bankroll=live_bankroll,
        force=bool(refresh),
    )

    team_list = sorted(model["teams"].keys())
    value_count = sum(
        1 for m in market_scan.get("matches", [])
        if any(mkt["is_value"] for mkt in m.get("markets", []))
    )

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "leagues": LEAGUES,
            "active_league": league,
            "active_league_name": LEAGUES[league]["name"],
            "model": model,
            "team_list": team_list,
            "scan": market_scan,
            "value_count": value_count,
            "espn_scores": espn_scores,
            "bankroll": cfg["bankroll"],
            "flat_stake": cfg["flat_stake"],
            "min_ev": active_min_ev,
            "half_life": half_life,
            "is_optimized": is_optimized,
            "has_gemini": bool(cfg["gemini_key"]),
            "logged_bets": logged_bets,
            "tracker_stats": tracker_stats,
        },
    )


@app.get("/api/scan-all")
def api_scan_all():
    cfg = get_config()
    _, tracker_stats = read_logged_bets_and_stats(starting_bankroll=cfg["bankroll"])
    live_bankroll = max(100.0, cfg["bankroll"] + tracker_stats["net_profit"])

    params_map = {}
    for lid in LEAGUES:
        hl, ev, _ = get_league_params(lid, cfg["min_ev"])
        params_map[lid] = (hl, ev)

    result = scan_all_leagues(
        api_key=cfg["api_key"],
        league_params_map=params_map,
        flat_stake=cfg["flat_stake"],
        bankroll=live_bankroll,
    )
    cache_set("latest_all_picks", result.get("picks", []))
    return JSONResponse(result)


@app.post("/api/parlay")
def api_build_parlay(payload: dict = Body(...)):
    """Builds a Cross-League, All-Matches, or Custom multi-leg +EV parlay ticket."""
    cfg = get_config()
    _, tracker_stats = read_logged_bets_and_stats(starting_bankroll=cfg["bankroll"])
    live_bankroll = max(100.0, cfg["bankroll"] + tracker_stats["net_profit"])

    mode = payload.get("mode", "all")
    legs = payload.get("legs", [])

    # If user triggers Cross-League or All-Matches parlay without passing legs, scan all leagues first
    if mode in ("cross_league", "all") and not legs:
        cached_picks = cache_get("latest_all_picks", ttl_seconds=120)
        if cached_picks is not None:
            legs = cached_picks
        else:
            params_map = {lid: get_league_params(lid, cfg["min_ev"])[:2] for lid in LEAGUES}
            scan_res = scan_all_leagues(
                api_key=cfg["api_key"],
                league_params_map=params_map,
                flat_stake=cfg["flat_stake"],
                bankroll=live_bankroll,
            )
            if scan_res.get("error"):
                return JSONResponse({"error": scan_res["error"]})
            legs = scan_res.get("picks", [])
            cache_set("latest_all_picks", legs)

    ticket = build_parlay_ticket(
        picks=legs,
        bankroll=live_bankroll,
        mode=mode,
        max_legs=int(payload.get("max_legs", 4)),
    )
    return JSONResponse(ticket)


@app.post("/api/ai-brief")
def api_ai_brief(
    league: str = Form(...),
    match: str = Form(...),
    proj_xg: str = Form(...),
    proj_corners: str = Form(default="N/A"),
    fatigue_note: str = Form(default=""),
    market: str = Form(...),
    model_prob: float = Form(...),
    fair_odds: float = Form(...),
    pin_odds: str = Form(default=""),
    best_odds: float = Form(...),
    bookmaker: str = Form(...),
    ev_pct: float = Form(...),
    kelly_stake: float = Form(default=100.0),
):
    cfg = get_config()
    pin_val = float(pin_odds) if pin_odds and pin_odds != "None" else None
    summary = explain_edge_with_ai(
        gemini_api_key=cfg["gemini_key"],
        league_name=league,
        match_name=match,
        proj_xg=proj_xg,
        proj_corners=proj_corners,
        fatigue_note=fatigue_note or None,
        market=market,
        model_prob=model_prob,
        fair_odds=fair_odds,
        pin_odds=pin_val,
        best_odds=best_odds,
        bookmaker=bookmaker,
        ev_pct=ev_pct,
        kelly_stake=kelly_stake,
    )
    return JSONResponse({"brief": summary})


@app.get("/api/ai-audit")
def api_ai_audit():
    cfg = get_config()
    bets, stats = read_logged_bets_and_stats(starting_bankroll=cfg["bankroll"])
    settled = [b for b in bets if b.get("Result") in ("WON", "LOST")]
    if len(settled) < 3:
        return JSONResponse({
            "audit": f"You currently have {len(settled)} settled bet(s). Log and settle at least 3 bets so Gemini can spot league, odds-range, and market trends."
        })

    sample_lines = "\n".join(
        f"- {b['League']} | {b['Match']} | {b['Pick']} @ {b['Odds']} (EV {b['EV_Pct']}) -> {b['Result']} (KES {b['Profit']})"
        for b in settled[:40]
    )

    prompt = f"""You are a quantitative sports betting risk auditor reviewing a bettor's KES ledger.
Overall Stats: Net Profit = KES {stats['net_profit']}, ROI = {stats['roi']}%, Win Rate = {stats['win_rate']}% ({stats['settled_count']} settled bets), Max Drawdown = KES {stats['max_dd_kes']} ({stats['max_dd_pct']}%).

Recent Settled Bets:
{sample_lines}

Provide a sharp, actionable 4-bullet portfolio review (under 130 words):
1. Best performing league or market so far.
2. Any odds range or league dragging down ROI.
3. Drawdown & variance check relative to the 100-bet statistical benchmark.
4. One concrete adjustment for next week."""

    audit_text = call_gemini_with_fallback(prompt, cfg["gemini_key"])
    return JSONResponse({"audit": audit_text})


@app.post("/api/auto-settle")
def api_auto_settle():
    cfg = get_config()
    ensure_csv_exists()
    with open(CSV_LOG_FILE, mode="r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    pending_rows = [r for r in rows if r.get("Result") == "PENDING"]
    if not pending_rows:
        return JSONResponse({"settled": 0, "message": "No pending bets to check."})

    all_events = fetch_all_espn_scores()
    finished = {ev["match"]: ev for ev in all_events if ev["state"] == "post"}

    settled_count = 0
    for r in rows:
        if r.get("Result") != "PENDING":
            continue
        ev = finished.get(r.get("Match", ""))
        if not ev:
            continue

        outcome = _evaluate_pick(r.get("Pick", ""), ev["home_score"], ev["away_score"])
        if outcome in ("WON", "LOST"):
            stake = _clean_num(r["Stake"])
            odds = float(r["Odds"])
            r["Result"] = outcome
            r["Profit"] = f"{stake * (odds - 1.0):.2f}" if outcome == "WON" else f"{-stake:.2f}"
            settled_count += 1

    if settled_count > 0:
        with open(CSV_LOG_FILE, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
            writer.writeheader()
            writer.writerows(rows)

    _, updated_stats = read_logged_bets_and_stats(starting_bankroll=cfg["bankroll"])
    return JSONResponse({
        "settled": settled_count,
        "message": f"Auto-settled {settled_count} bet(s) from ESPN full-time scores.",
        "stats": updated_stats,
    })


@app.get("/api/simulate")
def simulate_match(
    league: str = Query(default="epl"),
    home: str = Query(...),
    away: str = Query(...),
):
    if home == away:
        return JSONResponse({"error": "Select two different teams."})
    cfg = get_config()
    half_life, _, _ = get_league_params(league, cfg["min_ev"])
    model = get_cached_model(league, half_life)
    pred = predict_fixture(model, home, away, kickoff_dt=datetime.now())
    if not pred:
        return JSONResponse({"error": "Team data unavailable."})

    return JSONResponse({
        "home": home,
        "away": away,
        "proj_xg": f"{pred['proj_xg_home']} - {pred['proj_xg_away']}",
        "proj_corners": f"{pred['proj_corners_home']} - {pred['proj_corners_away']}",
        "fatigue_note": pred["fatigue_note"],
        "top_3_scores": pred["top_3_scores"],
        "markets": {
            k: {"prob": round(v * 100, 1), "fair": round(1.0 / v, 2)}
            for k, v in pred["probs"].items()
        },
    })


@app.post("/log-bet")
def log_bet(
    league: str = Form(...),
    match: str = Form(...),
    pick: str = Form(...),
    bookmaker: str = Form(...),
    odds: float = Form(...),
    closing_odds: str = Form(default=""),
    model_prob: float = Form(...),
    ev_pct: float = Form(...),
    stake: float = Form(...),
):
    cfg = get_config()
    ensure_csv_exists()
    bet_id = uuid.uuid4().hex[:8]
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    c_odds_str = f"{float(closing_odds):.2f}" if closing_odds and closing_odds != "None" else ""

    with open(CSV_LOG_FILE, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            bet_id, ts, league, match, pick, bookmaker,
            f"{odds:.2f}", c_odds_str, f"{model_prob}%", f"{ev_pct}%",
            f"{stake:.2f}", "PENDING", "0.00",
        ])
    _, stats = read_logged_bets_and_stats(starting_bankroll=cfg["bankroll"])
    return JSONResponse({
        "status": "logged",
        "bet": {
            "ID": bet_id,
            "Timestamp": ts,
            "League": league,
            "Match": match,
            "Pick": pick,
            "Bookmaker": bookmaker,
            "Odds": f"{odds:.2f}",
            "Closing_Odds": c_odds_str,
            "EV_Pct": f"{ev_pct}%",
            "Stake": f"{stake:.2f}",
            "Result": "PENDING",
            "Profit": "0.00",
        },
        "stats": stats,
    })


@app.post("/settle-bet")
def settle_bet(bet_id: str = Form(...), outcome: str = Form(...)):
    cfg = get_config()
    ensure_csv_exists()
    with open(CSV_LOG_FILE, mode="r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    updated_row = None
    for r in rows:
        if r.get("ID") == bet_id:
            stake = _clean_num(r["Stake"])
            odds = float(r["Odds"])
            if outcome == "WON":
                r["Result"] = "WON"
                r["Profit"] = f"{stake * (odds - 1.0):.2f}"
            elif outcome == "LOST":
                r["Result"] = "LOST"
                r["Profit"] = f"{-stake:.2f}"
            elif outcome == "VOID":
                r["Result"] = "VOID"
                r["Profit"] = "0.00"
            updated_row = r
            break

    if updated_row:
        with open(CSV_LOG_FILE, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
            writer.writeheader()
            writer.writerows(rows)

    _, stats = read_logged_bets_and_stats(starting_bankroll=cfg["bankroll"])
    return JSONResponse({
        "status": "updated" if updated_row else "not_found",
        "bet": updated_row,
        "stats": stats,
    })


@app.get("/api/backtest")
def api_backtest(league: str = Query(default="epl")):
    if league not in LEAGUES:
        league = "epl"
    cfg = get_config()
    half_life, active_min_ev, _ = get_league_params(league, cfg["min_ev"])
    results = run_pinnacle_backtest(
        league_id=league,
        seasons=["2425", "2526", "2627"],
        half_life_days=half_life,
        min_ev_pct=active_min_ev,
    )
    return JSONResponse(results)


@app.post("/api/optimize")
def api_optimize(league: str = Query(default="epl")):
    if league not in LEAGUES:
        league = "epl"
    res = optimize_single_league(league)
    if res.get("error"):
        return JSONResponse(res)

    existing = {}
    if LEAGUE_CFG_PATH.exists():
        try:
            existing = json.loads(LEAGUE_CFG_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    existing[league] = res["best"]
    LEAGUE_CFG_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    for k in [k for k in _CACHE if k.startswith(f"model:{league}:") or k.startswith(f"scan:{league}:")]:
        _CACHE.pop(k, None)
    return JSONResponse(res)