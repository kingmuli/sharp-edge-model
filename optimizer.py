import json
from pathlib import Path
from engine import (
    LEAGUES,
    _load_fd_rows,
    build_team_ratings,
    predict_fixture,
)

BASE_DIR = Path(__file__).resolve().parent
CONFIG_OUT_FILE = BASE_DIR / "league_config.json"

HALF_LIFE_GRID = [30, 45, 60, 90]
MIN_EV_GRID = [0.02, 0.03, 0.04, 0.05]  # 2%, 3%, 4%, 5%
SEASONS = ["2425", "2526", "2627"]


def load_historical_matches(fd_code: str) -> list[dict]:
    hist = []
    for s in SEASONS:
        try:
            rows = _load_fd_rows(fd_code, s, prior_discount=1.0)
            hist.extend([r for r in rows if r["psh"] > 1.0 and r["psd"] > 1.0 and r["psa"] > 1.0])
        except Exception:
            continue

    hist.sort(key=lambda x: x["date"])
    return hist


def optimize_league(league_id: str, cfg: dict) -> dict | None:
    if not cfg.get("has_fd_csv") or not cfg.get("fd_code"):
        return None

    print(f"\n=== Optimizing {cfg['name']} ({cfg['fd_code']}) ===")
    hist = load_historical_matches(cfg["fd_code"])
    if len(hist) < 350:
        print(f"Not enough historical matches ({len(hist)}) for {cfg['name']}.")
        return None

    results_table = []

    # 1. Outer loop: half-life decay (computes predictions once per half-life)
    for half_life in HALF_LIFE_GRID:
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

            actual = (
                "Home" if row["hg"] > row["ag"]
                else ("Draw" if row["hg"] == row["ag"] else "Away")
            )
            pin = {"Home": row["psh"], "Draw": row["psd"], "Away": row["psa"]}
            soft = {"Home": row["b365h"], "Draw": row["b365d"], "Away": row["b365a"]}
            vig = sum(1.0 / v for v in pin.values())
            pin_no_vig = {k: vig * pin[k] for k in ("Home", "Draw", "Away")}

            cached_preds.append((pred["probs"], soft, pin_no_vig, actual))

        # 2. Inner loop: test EV thresholds on cached predictions
        for min_ev in MIN_EV_GRID:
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

            if bets < 40:
                continue

            roi = (profit_kes / (bets * 100.0)) * 100.0
            avg_clv = (clv_sum / bets) * 100.0
            win_rate = (wins / bets) * 100.0
            # Composite score balances realized ROI with Closing Line Value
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
        print("No configurations met the 40-bet minimum sample size.")
        return None

    results_table.sort(key=lambda x: x["score"], reverse=True)

    print(f"{'Half-Life':<10} | {'Min EV':<7} | {'Bets':<5} | {'Win%':<6} | {'Net KES':<10} | {'ROI%':<7} | {'CLV%':<6}")
    print("-" * 68)
    for r in results_table[:5]:
        print(
            f"{r['half_life_days']:<10} | {r['min_ev_pct']:>5.1f}% | {r['bets']:<5} | "
            f"{r['win_rate']:>5.1f}% | {r['net_kes']:>+9.2f} | {r['roi_pct']:>+6.2f}% | {r['avg_clv_pct']:>+5.2f}%"
        )

    best = results_table[0]
    return {
        "half_life_days": best["half_life_days"],
        "min_ev_pct": best["min_ev_pct"],
        "backtest_roi_pct": best["roi_pct"],
        "backtest_clv_pct": best["avg_clv_pct"],
        "sample_bets": best["bets"],
    }


def run_all():
    optimal_configs = {}
    for league_id, cfg in LEAGUES.items():
        best = optimize_league(league_id, cfg)
        if best:
            optimal_configs[league_id] = best

    if optimal_configs:
        avg_hl = round(sum(v["half_life_days"] for v in optimal_configs.values()) / len(optimal_configs))
        avg_ev = round(sum(v["min_ev_pct"] for v in optimal_configs.values()) / len(optimal_configs), 1)
        optimal_configs["ucl"] = {
            "half_life_days": avg_hl,
            "min_ev_pct": avg_ev,
            "backtest_roi_pct": 0.0,
            "backtest_clv_pct": 0.0,
            "sample_bets": 0,
        }

    with open(CONFIG_OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(optimal_configs, f, indent=2)

    print(f"\nSaved optimal per-league parameters to {CONFIG_OUT_FILE}")


if __name__ == "__main__":
    run_all()