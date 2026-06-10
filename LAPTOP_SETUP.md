# Setting up on a new computer (laptop guide)

Step-by-step to get the news trading bot running on a fresh Windows machine.
Follow it top to bottom. Commands are PowerShell.

> **Important:** your secrets (`.env`) are **not** in GitHub on purpose. You'll
> recreate that file in step 4 with your keys. Nothing else needs copying — the
> code comes from GitHub, the Python packages reinstall from `requirements.txt`.

---

## 1. Install Python 3.12

Download from <https://www.python.org/downloads/release/python-3128/> →
"Windows installer (64-bit)". During install, **check "Add python.exe to PATH"**.

Verify (open a new PowerShell window after installing):
```powershell
python --version
```
You should see `Python 3.12.x`. If it says "Python was not found", the PATH
checkbox was missed — re-run the installer and tick it.

---

## 2. Get the code from GitHub

```powershell
cd $HOME\projects        # or wherever you keep projects; create it if needed
git clone https://github.com/Theodorphus/Tradingbot.git
cd Tradingbot
```

(If you don't have git: install from <https://git-scm.com/download/win>, or
download the repo as a ZIP from GitHub and unzip it.)

---

## 3. Create the virtual environment + install packages

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

This installs everything (pandas, yfinance, anthropic, flask, …). Takes a couple
of minutes.

---

## 4. Recreate your `.env` (secrets)

Create a file named `.env` in the project root with your keys. **These are the
same keys you already have** — copy them from your old machine's `.env`, or
regenerate them:

```
ANTHROPIC_API_KEY=sk-ant-...your key...
TELEGRAM_BOT_TOKEN=...your bot token...
TELEGRAM_CHAT_ID=...your chat id...
```

- **Anthropic key:** <https://console.anthropic.com/settings/keys>
- **Telegram token/chat id:** already created — copy from old `.env`. If lost,
  re-run the bot setup in `STOCK_NEWS.md` (the `get_telegram_chat_id.py` step).

> `.env` is gitignored, so it never goes to GitHub. Keep it only on your machine.

---

## 5. Test it works

```powershell
# Free test — fetch + score TSLA news (needs ANTHROPIC_API_KEY):
.\.venv\Scripts\python.exe run_stock_news.py --ticker TSLA

# Telegram test — should ping your phone:
.\.venv\Scripts\python.exe run_stock_alerts.py --test
```

If both work, you're set up.

---

## 6. Run it for real (two terminals)

**Terminal 1 — the alerter** (scans news, sends alerts, paper-trades):
```powershell
.\.venv\Scripts\python.exe run_stock_alerts.py
```

**Terminal 2 — the dashboard** (watch the paper results):
```powershell
.\.venv\Scripts\python.exe run_stock_dashboard.py
```
Open <http://127.0.0.1:5001> in your browser.

---

## 7. Keep the laptop awake while it runs

The programs pause if the laptop sleeps. Keep it **plugged in** and set sleep to
"Never" while testing:

- Settings → System → Power & battery → Screen and sleep →
  "When plugged in, put my device to sleep after" → **Never**.
- (Screen turning off is fine — that doesn't pause the programs. Closing the lid
  usually does, unless you change the lid setting.)

You only need it running on **weekdays during market hours** (Swedish time):
- Nordic stocks: 09:00–17:30
- US stocks: 15:30–22:00
- Nothing trades on weekends.

---

## Daily use, after setup

You don't repeat steps 1–4 again. Each session is just:
```powershell
cd $HOME\projects\Tradingbot
.\.venv\Scripts\python.exe run_stock_alerts.py        # terminal 1
.\.venv\Scripts\python.exe run_stock_dashboard.py     # terminal 2
```

To pull the latest code if it changes:
```powershell
git pull
.\.venv\Scripts\python.exe -m pip install -r requirements.txt   # in case deps changed
```

---

## Where things are

| File | What it does |
|---|---|
| `run_stock_alerts.py` | Main bot: scan news → Claude scores → Telegram alert → paper-trade |
| `run_stock_dashboard.py` | localhost dashboard (equity curve, positions, alerts) |
| `run_stock_news.py` | One-off: score a ticker's news in the terminal |
| `report_outcomes.py` | Did the alerts predict the moves? (run with `--resolve`) |
| `config.py` | Watchlist, sizing, thresholds, market hours — all the knobs |
| `STOCK_NEWS.md` | Full feature docs |

See `STOCK_NEWS.md` for everything in detail.
