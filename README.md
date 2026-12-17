# ⚽ SharpEdge Pro — Quantitative Football xG & +EV Terminal

**SharpEdge Pro** is a lightweight, zero-bloat Python + FastAPI quantitative sports modeling dashboard designed to uncover positive expected value (`+EV`) betting edges across the English football pyramid and European top flights. Built with pure Python (`math`, `csv`, `requests`) to run effortlessly on Windows without heavy C-extension dependencies like `numpy` or `pandas`.

---

## ✨ Key Features

### 1. Quantitative Pricing Engine (`engine.py`)
* **Hybrid xG Proxy & Red-Card Filter:** Blends actual goals (`65%`), shots on target (`25%`), and total shots (`10%`) from *Football-Data.co.uk*, while discounting noisy matches featuring a red card (`HR`/`AR > 0`) by `50%` so 10-man collapses do not skew team ratings.
* **3-Pass Iterative Opponent Adjustment:** Normalizes every team's attack and defense multipliers across 3 iterative passes against the exact strength of opponents faced, weighted by an exponential time-decay half-life (`45d` default or custom grid-searched optimum).
* **Dixon-Coles Bivariate Poisson + Fatigue:** Projects expected goals (`xG`) and expected corners (`HC`/`AC`), applies rest-day fatigue adjustments (`1–3d` vs `6d+`), and corrects low-score (`0-0`, `1-0`, `0-1`, `1-1`) probabilities across `1X2`, `Over/Under 2.5`, `BTTS`, and `DNB`.
* **Pinnacle No-Vig Sharp Blend & Steam Guardrail:** Blends the model's raw probability (`65%`) with Pinnacle's de-vigged sharp probability (`35%`), automatically flagging **⚠️ Steam** warnings when Pinnacle disagrees by more than `8%`.

### 2. Multi-League Scanner & Parlay Engine
* **Parallel Multi-League Scan:** Scans 8 major leagues concurrently via The Odds API (`Premier League`, `EFL Championship`, `League One`, `League Two`, `La Liga`, `Serie A`, `Bundesliga`, and `UEFA Champions League`).
* **Cross-League Parlay Builder:** Automatically picks the highest `+EV` edge per distinct league (max 1 leg per league) to minimize correlated league variance.
* **All-Matches & Custom Parlay Slip:** Builds top `+EV` multi-leg accumulators across all active fixtures or lets you click **+Parlay** on individual match cards to assemble a custom ticket with joint win probability and combined decimal odds.

### 3. Bankroll Management & Live Tracking
* **Fractional Kelly Sizing:** Dynamically computes **Quarter-Kelly** stakes in `KES` (capped at `2.5%` of live bankroll) for singles and **1/8th Kelly** (`1.5%` cap) for parlays.
* **Live Ledger & Risk Metrics (`bets_log.csv`):** Tracks net P&L, ROI %, Win Rate, **Live Closing Line Value (CLV %)**, and **Peak-to-Trough Max Drawdown (`KES` & `%`)**.
* **ESPN Live Scoreboard & Auto-Settlement:** Pulls real-time match states and automatically settles `PENDING` bets in `bets_log.csv` using full-time ESPN scores.

### 4. Built-in Research & AI Analyst
* **Walk-Forward Backtester & Grid-Search Optimizer:** Tests `half_life_days` and `min_ev_pct` combinations against historical Pinnacle closing lines and saves optimal league parameters to `league_config.json`.
* **Gemini AI Briefing & Portfolio Audit:** Explains individual match edges and audits your `bets_log.csv` ledger using an automatic fallback chain (`gemini-3.5-flash-lite` → `gemini-3.8-flash` → `gemini-4-neon`).

---

## 📁 Project Structure

```text
sharp-edge-model/
├── .env                  # API keys & bankroll config (git-ignored)
├── .gitignore
├── requirements.txt
├── engine.py             # Ratings, Poisson pricing, parlays, backtester & Gemini AI
├── app.py                # FastAPI backend, caching, ESPN auto-settle & CSV ledger
├── templates/
│   └── index.html        # Dark-mode Tailwind UI with slide-over AI & Parlay drawers
├── bets_log.csv          # Auto-generated bet ledger (git-ignored)
└── league_config.json    # Auto-generated optimizer parameters (git-ignored)
```

---

## 🚀 Setup & Installation (Windows)

### 1. Clone the repository
```powershell
git clone https://github.com/kingmuli/sharp-edge-model.git
cd sharp-edge-model
```

### 2. Install dependencies
```powershell
pip install -r requirements.txt
```

### 3. Configure `.env`
Create a `.env` file in the root folder with your API keys and bankroll settings:
```env
ODDS_API_KEY=your_the_odds_api_key_here
GEMINI_API_KEY=your_google_ai_studio_key_here
BANKROLL=10000
FLAT_STAKE=100
MIN_EV_PCT=3.0
```
* **Odds API Key:** Free tier available at [the-odds-api.com](https://the-odds-api.com/).
* **Gemini API Key:** Free tier available at [aistudio.google.com](https://aistudio.google.com/). *(Required only for AI Match Briefings & Portfolio Audits.)*

### 4. Run the Server
```powershell
py -m uvicorn app:app --reload
```
Open **`http://127.0.0.1:8000`** in your browser.

---

## 📱 Accessing on Your Phone (Same Wi-Fi)

1. Start Uvicorn bound to all network interfaces:
   ```powershell
   py -m uvicorn app:app --host 0.0.0.0 --port 8000 --reload
   ```
2. Find your PC's local IPv4 address using `ipconfig` (e.g., `192.168.0.104`).
3. If blocked by Windows Firewall, allow port `8000` once in an **Administrator** PowerShell window:
   ```powershell
   New-NetFirewallRule -DisplayName "SharpEdge Pro 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
   ```
4. On your phone (connected to the same Wi-Fi), open Chrome or Safari and navigate to **`http://YOUR_PC_IP:8000`** (explicitly use `http://`, not `https://`).

---

## ⚠️ Disclaimer
This project is built for quantitative research, statistical modeling, and educational purposes. Sports betting involves financial risk—always verify team news before kickoff and practice disciplined bankroll management.