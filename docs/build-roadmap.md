# ArbiPilot backend: build roadmap

The step-by-step path from an empty repo to a backend that runs in production with paper money, fully tested, ready for the frontend. Agreed with the owner on 2026-11-23.

This file says **what is built in which order, why, and how each step is proven**. The detail of each topic stays in `docs/project-brief.md`; the endpoint table stays in `docs/api.md`.

## 1. The rule of the gate

Every stage below ends at a gate. **The next stage does not start until the gate is passed.**

A gate is passed when all of these are true:

| # | Check | Who | Why |
|---|---|---|---|
| 1 | Automated checks are green: `/preflight` (format, lint, unit tests) and the integration tests on `arbipilot_test` | Claude Code | Because a later stage built on a broken one hides the cause of every new failure |
| 2 | The reviewers found no blocking issue (`security-reviewer`, `trading-reviewer`) | Claude Code | Because login and money code get a second look that is not anchored on the author's view |
| 3 | Every endpoint of the stage has a Postman request, and **the owner ran them against development and they pass** | Owner | Because the owner must see each piece working with his own hands, not take it on trust |
| 4 | Where the stage writes data, the owner has seen it in pgAdmin | Owner | Because the records are what the scoreboard is built from |
| 5 | The owner says "approved", and the date is written in the status table (section 3) | Owner | Because moving on is his decision |

**Example:** the login stage is not finished when the code is written. It is finished when the tests pass, the owner has registered and logged in from Postman, has seen his user row in pgAdmin, and has said "approved".

If a stage runs long, the stage is split; tests are never cut to keep a schedule.

## 2. The main objectives, and where each is proven

From `docs/project-brief.md` §2. Each objective has a stage where it is built and a stage where it is proven for real.

| # | Objective | Why | Example | Built in | Proven in |
|---|---|---|---|---|---|
| 1 | Prove positive expectancy per trade with paper money before any real money | Because the target is profit per trade after fees, not dollars per day | Promote only after at least 100 paper trades whose results are reliably above zero | Stages 7, 10 | Stage 13 |
| 2 | Protect capital first | Because the account is small and a few bad trades would end the experiment | A position is capped at 8% of equity; trading pauses after a 2% daily loss | Stage 6 | Stages 8, 13 |
| 3 | Trade live on a small base, then scale to $300 | Because a live bot is the goal and paper trading is the test stage | Start small, grow once it holds up | Stage 15 | Stage 15 |
| 4 | Run 24/7 without supervision | Because the owner is asleep or working for most of the bot's hours | An alert arrives if the app goes quiet for 10 minutes | Stages 5, 12 | Stage 13 |
| 5 | Keep the owner in control from a phone | Because he must be able to stop it at once from anywhere | `/kill` in Telegram pauses trading | Stage 8 | Stages 12, 13 |
| 6 | Stay cheap and simple | Because complexity waits until there is money to protect | One server, one database machine, no extra services during the paper period | Every stage | Every stage |
| 7 | Be honest in measurement | Because an optimistic simulator would promote a losing strategy | A paper buy at 100.00 counts as filled only after a real trade prints below 100.00 | Stage 7 | Stages 10, 13 |

## 3. Status

| Stage | Name | Endpoints | Status |
|---|---|---|---|
| 1 | Foundation and connections | 2 | **Passed 2026-11-23.** Owner started the app, ran both requests in Postman (200), approved. Commit `215c7b8` on `feature/foundation` |
| 2 | Tables and migrations | 0 | **Passed 2026-11-24.** Migrations `0001` and `0002` on `arbipilot_dev` and `arbipilot_test`; owner checked the tables in pgAdmin and approved |
| 3 | Login and users | 9 | **Passed 2026-11-26.** Owner ran all nine endpoints from his own Postman collection, checked the `users` row in pgAdmin and approved. Commit `7a3ab99`, merged to `main` by pull request #1 (`8bf4847`) |
| 4 | Connection checks | 7 | **Passed 2026-11-27.** Owner built the seven requests in his own Postman collection, ran them against development and approved. Branch `feature/connection-checks`. Still to prove at stage 12 with the mainnet keys: withdrawals off, IP lock, Spot only |
| 5 | Market data | 3 | **Passed 2026-11-27.** Owner built the three requests in his own Postman collection, ran them against development and approved. One-hour stream run with a forced drop at minute 30: reconnected in 2 seconds, 712,817 messages, 0 unusable. Branch `feature/market-data`. Watched pairs are a placeholder (`MARKET_SYMBOLS`) until `OBJECTIVES.md` names them |
| 6 | Risk limits and the risk engine | 1 | **Passed 2026-11-27.** Owner read the limits in Postman, confirmed they are his, and approved. Branch `feature/risk-engine`. The owner gave the limits himself in the session (the three documents of action 0 are not on the laptop): 8% per trade, 2% daily loss, 3 trades open, 1 per pair, 8 orders a minute, 300 USDT paper capital |
| 7 | Strategy and honest paper fills | 1 | **A strategy passed its test on 2026-12-03** (stage 7c: the trend rule on ten coins). Dropped before it: buy the dip (7a) and the trend rule on three coins (7b). Shared parts built and approved 2026-11-27. Still to build: the strategy loop, honest paper fills for it, `GET /signals` |
| 8 | Order path and the kill switch | 5 | Not started |
| 9 | AI judge and its budget | 3 | Not started |
| 10 | Records and the scoreboard | 7 | Not started |
| 11 | Testnet run | 2 | Not started |
| 12 | Production, tested end to end | all 40 | Not started |
| 13 | Paper-money period in production | — | Not started |
| 14 | Frontend (separate repo) | — | Starts after stage 12 |
| 15 | Real money | — | Only on the owner's word |

Claude Code updates this table when a gate is passed, with the date.

## 4. The stages

### Stage 1: Foundation and connections

- **Goal:** `python server.py` starts, checks its connections, and says truthfully what works.
- **Why:** Because every later stage needs a database, Binance, the AI and Telegram, and a failure must be visible in the first second, not hours later.
- **Example:** with a wrong database password the app prints `✖ Database connection failed: the password was refused` and stops, instead of starting and failing on the first trade.
- **Built:** settings and guard rails (`config/`), the startup lines, the database on Lightsail with `arbipilot_dev`, `arbipilot_test`, `arbipilot_prod`, the error shape, log lines with secrets hidden.
- **Endpoints:** `GET /health`, `GET /health/ready`.
- **Gate:** the owner starts the app himself and sees four ✔ lines, `Environment: DEVELOPMENT`, `Mode: SHADOW`; both requests pass in Postman.
- **Open before the gate:** owner action 2b (empty the production-only keys on the laptop), import the Postman collection, first commit of this work.

### Stage 2: Tables and migrations

- **Goal:** tables are created and changed only by versioned scripts (migrations), the same way in all three databases.
- **Why:** Because a table changed by hand in one database and not another is the classic cause of "works on my laptop, breaks in production".
- **Example:** adding a `last_login_at` column is one migration file. It runs on `arbipilot_dev` today and on `arbipilot_prod` at the next deploy, giving identical tables.
- **Built:** Alembic setup, the first tables (users, refresh tokens, reset codes), the integration-test setup that refuses any database whose name does not end in `_test`. The database itself enforces: one owner row only, emails in lowercase, one unused reset code per user. Migrations refuse an unknown option, check the name of the database they reached, and refuse a downgrade in production.
- **Gate:** `alembic upgrade head` succeeds on `arbipilot_dev`; the owner sees the tables in pgAdmin; integration tests pass on `arbipilot_test`. Also proves from the app's side that the development user is refused by `arbipilot_prod`. (The read-only user can only enter `arbipilot_prod`, so its rights are proven at stage 12, when production has tables.)

### Stage 3: Login and users

- **Goal:** only the owner can use the API.
- **Why:** Because later endpoints pause trading and show balances, so nothing except health may answer a stranger.
- **Example:** `GET /users/me` without a token answers 401; after `POST /auth/login` the same request answers with the owner's profile.
- **Built (tests written first):** one owner account, passwords hashed with Argon2, a 30-minute access token and a 7-day refresh token, a reset code sent by Telegram (10 minutes, usable once), a lock after five wrong passwords.
- **Endpoints:** `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/password/forgot`, `/auth/password/reset`, `/auth/password/change`, `GET /users/me`, `PATCH /users/me`.
- **Gate:** the owner registers, logs in, receives a reset code in Telegram and sets a new password, all from Postman; a second registration is refused; a request without a token is refused.
- **Carried over from the stage 2 security review (must be handled here):**
  - Never log or return the database's own error text: a "duplicate" error contains the email or token hash.
  - Hash the reset code with Argon2 or a keyed hash; a plain hash of six digits can be reversed in under a second.
  - Count wrong passwords and wrong codes inside one SQL statement (`SET x = x + 1`), so parallel guesses cannot beat the limit.
  - Cancel the old reset code before issuing a new one, and limit how often a code can be requested.
  - A token issued in the same second as a password change must still work: compare times at whole-second precision.
  - A lock after five wrong passwords lets a stranger who knows the email keep the owner out. Prefer growing delays, and keep the Telegram reset working during a lock.

### Stage 4: Connection checks

- **Goal:** one request per outside service that says ok, or exactly what is wrong.
- **Why:** Because when something fails at 3 a.m. the first question is "which connection?", and the answer must take one click.
- **Example:** `GET /integrations/binance` reports reachable, clock difference 60 ms, key valid, trading allowed, withdrawals disabled.
- **Endpoints:** `GET /integrations/binance`, `/integrations/binance/balances`, `/integrations/database`, `/integrations/claude`, `/integrations/server`, `POST /integrations/telegram/test`, `/integrations/healthchecks/test`.
- **Gate:** the owner runs all seven in Postman; the Telegram test message arrives; the Binance check confirms withdrawals are disabled on the key.
- **Note (2026-11-26):** Binance's testnet has no withdrawals and no key settings, so on the laptop those fields are `null`. The check for the real keys (withdrawals off, locked to an IP address, Spot only) is built and tested with pretend answers, and is proven for real at stage 12 on the server.

### Stage 5: Market data

- **Goal:** the app knows the pairs, their trading rules and their live prices, and records the price stream.
- **Why:** Because every decision starts from prices, and recorded streams become test data, so trading tests never need the network.
- **Example:** `GET /market/ticker/BTCUSDT` returns the latest price; one recorded night of prices replays in a test in seconds.
- **Built:** the Binance client, each pair's minimum order value and step sizes read at startup, the live stream with automatic reconnect, the recorder.
- **Endpoints:** `GET /market/symbols`, `/market/ticker/{symbol}`, `/market/stream/status`.
- **Carry-over from the stage 4 reviews (Binance client):**
  - One long-lived shared HTTP client instead of a new one per call; it must never follow redirects (a redirect would carry the key header to another host).
  - Read Binance's `Retry-After` and used-weight headers and slow down before a limit is hit; a ban on the server's address also stops trading.
  - Parse prices and amounts as `Decimal` from the start (`parse_float=Decimal`), never through a float.
- **Gate:** the three requests pass in Postman; the stream stays connected for one hour and reconnects by itself after a forced drop; a recorded file exists and replays in a test.

### Stage 6: Risk limits and the risk engine

- **Goal:** one gatekeeper that every order must pass, with limits written in one file.
- **Why:** Because protecting capital comes first, and no signal, not even the AI's, may go around the limits.
- **Example:** a $40 order on $300 of equity is cut to $24 (the 8% cap); after a 2% loss in one UTC day every new entry is refused.
- **Built (tests written first):** `decisions.yaml` and its loader, position cap, daily-loss pause, order-rate limit, minimum-order check. Money is `Decimal` throughout.
- **Endpoint:** `GET /trading/risk`.
- **Needs first:** owner action 0, because the limit values come from `docs/day0-recap.md` and the decisions file and must not be guessed.
- **Gate:** the owner reads the limits in Postman and confirms they are his; the tests show each limit refusing or shrinking an order.
- **Carried over from the stage 5 reviews (must be handled here or at stage 8):**
  - The risk engine refuses an entry when `ticker().stale` is true, when the pair's rules are `stale`, or when the pair's `trading` is false.
  - The owner decides whether "a price older than 10 seconds is stale" (`QUOTE_STALE_SECONDS` in `exchange/config.py`) stays a technical value or moves into `decisions.yaml`.
  - Stream down for longer than a set time pauses new entries and sends a Telegram alert (today it is only a log line).
  - Measure the delay between Binance's trade time and our clock, and treat a large delay as stale.
  - At `/deploy`: decide where `recordings/` lives on the server (a volume, not inside the container) before `MARKET_RECORDING=true` is used there.

### Stage 7: Strategy and honest paper fills

- **Goal:** the app finds setups and simulates orders the way the real exchange would treat them.
- **Why:** Because the paper results decide whether real money is ever used, so the simulator must not flatter the strategy.
- **Example:** a paper buy at 100.00 fills only after a real trade prints below 100.00, 150 ms after the order was placed. Touching 100.00 is not enough.
- **Built (tests written first):** the strategy from `OBJECTIVES.md`, the paper-fill simulator, fee maths at 0.075% per side.
- **Endpoint:** `GET /signals`.
- **Needs first:** owner action 0 (`OBJECTIVES.md` defines the strategy).
- **Gate:** replaying a recorded stream produces the same signals and fills every time; the owner sees signals listed in Postman and the fee on a sample trade matches a hand calculation (a $24 trade pays $0.018 per side).
- **Carried over from stage 6 (must be handled here):**
  - DONE 2026-11-27: the day's starting equity and both pauses are stored in the `risk_state` table and given back to the engine after a restart.
  - DONE 2026-11-27 (cash and positions; waiting orders do not exist yet): `GET /trading/risk` reads the real paper account, kept in the database (`paper_account`, `paper_positions`, `paper_fills`, migration 0003).
  - The strategy and the watched pairs still need the owner's word: `OBJECTIVES.md`, or his answers in the session.
  - Build a new account snapshot for every order, with entry orders still waiting in `pending_entries` and exit orders still waiting in `Position.reserved`. The engine does not remember what it approved.
  - Call the engine on every change of the account's value, not only on orders, so the daily loss is always seen.
  - Alert when an exit is refused because the pair's rules are not loaded; consider keeping the last known rules across a restart.
  - Stage 8: the kill switch calls `RiskEngine.pause()` and `resume()`, and its state is stored so a restart stays paused. Consider a generous, alerting limit on sell orders per minute.
- **Shared parts built 2026-11-27 (no strategy yet):** fee maths (`trading/fees.py`, rate `fees.taker_pct` in `decisions.yaml`, 0.1% until the owner confirms his rate), at-once paper fills (`trading/paper.py`), the paper account service (`services/paper_service.py`), and `GET /trading/positions`, `GET /trading/fills`, `POST /trading/orders/test` (development only).
- **Shared parts approved by the owner on 2026-11-27:** he ran positions, fills, the test order (buy, second buy refused, sell) and the restart test in Postman against development; all matched. This is not the stage 7 gate: the strategy and `GET /signals` are still open.
- **Left open by the reviews of the shared parts (must be handled where named):**
  - Stage 7, with the strategy: the trade-through rule and the delay for waiting orders are not modelled; today's fills are at-once only, so they must not be read as honest shadow results.
  - Stage 8: the kill switch must write its pause to `risk_state` in the same step (today a pause is written at the next piece of work), and the saved risk state must be restored at startup, before the trading loop, not at the first `/trading` request.
  - Order router: the caller supplies `client_order_id` so a retry cannot repeat an order (paper orders make their own); read the real `commission` and `commissionAsset` (Binance takes a buy's fee from the coin received unless fees are paid in BNB, so the real holding is slightly smaller than the paper one).
  - Real account: the single risk engine is fed the paper account's value; it must not also be fed a real account.
  - Next migration: cheap checks `cash >= 0`, `notional >= 0`, `cash_after >= 0`, `day_start_equity >= 0`. Migration 0003's downgrade deletes the paper record: owner's approval needed, even in development.
  - One app process only: the paper account's lock is per process.

#### Stage 7a: the backtest, and its rules fixed before any result (owner decision 2026-11-27)

The owner does not have `OBJECTIVES.md`. In the session of 2026-11-27 he chose the strategy "buy the dip, with Claude as the judge" and decided that it must pass a backtest before anything else of stage 7 is built. Everything below was written and committed **before** the backtest was run. Nothing in this section may be changed after a result has been seen.

**The strategy tested (plain rules only; Claude cannot be backtested honestly, because it may know past prices).**

- Pairs: BTCUSDT, ETHUSDT, BNBUSDT. One-minute candles. Long only.
- *Dip:* at the close of a minute, the close is at least `K` standard deviations below the average of the last 60 closes (that minute included; standard deviation of those same 60 closes).
- *Dip distance* `d` = (average − close) ÷ average.
- *Entry:* a waiting buy order at that close price, placed in the next minute, alive for 2 minutes. It fills only if a minute's low is **below** the price. Otherwise it is cancelled.
- *Target:* entry × (1 + `T` × `d`), a waiting sell. It fills only if a minute's high is **above** it, and never in the minute the buy filled.
- *Stop:* entry × (1 − `S` × `d`), an immediate sell when a minute's low touches it, also in the minute the buy filled. When a minute hits both the stop and the target, the stop counts. If the minute opens below the stop, the sale is at the open.
- *Time limit:* 120 minutes after the buy filled, an immediate sell at that minute's close.
- *Costs:* a fee on each side, and every immediate sell is assumed to fill 0.05% worse than its price.
- *Target floor:* no trade when `T` × `d` is under 0.45% (three times the round-trip fee).
- *One bet:* one trade per pair. When the other two pairs are, at that same minute, at least 2 standard deviations below their own averages, at most one trade or waiting order may exist over all pairs.
- *Pause:* after any trade that ends with a loss, no new order on any pair for 30 minutes.
- *No peeking:* every decision uses only minutes that had closed. A test changes the future and checks that no earlier decision changes.
- Not modelled: the account's size changing, and the daily-loss pause. The result is the average profit per trade as a share of the trade's size.

**Small print, also fixed before the first run** (points the code review asked to have written down):

- "A loss", for the 30-minute pause, means the trade lost money after fees at the 0.075% fee.
- A missing minute in the archive restarts the 60-minute average: no dip is seen until 60 unbroken minutes exist again, and such a pair counts as "not dipping" for the one-bet rule. A missing minute fills no order and ends no trade.
- When two pairs dip in the same minute, they are handled in the order BTCUSDT, ETHUSDT, BNBUSDT.
- A trade still open when the data ends is not counted. The tuning run does not read any minute of the hidden period.
- If two combinations tie exactly in the tuning period, the one listed first (smaller `K`, then smaller `T`, then smaller `S`) is kept.
- The result of the hidden run is written to `docs/backtest-hidden-result.txt` and committed. The run refuses to start when that file exists.

**The dials: 12 combinations, no more.**

| Dial | Values |
|---|---|
| `K`, dip size in standard deviations | 2, 3, 4 |
| `T`, target as a share of the dip distance | 0.5 (half back), 1 (fully back) |
| `S`, stop as a multiple of the dip distance | 1, 2 |

**The data.** Three years of one-minute candles from Binance's public archive (`data.binance.vision`, personal backtesting only under its terms): November 2023 to October 2026.

- *Tuning period:* November 2023 to October 2025. The 12 combinations are compared here only.
- *Hidden period:* November 2025 to October 2026. Run **once**, with one combination.

**The procedure.**

1. Run the 12 combinations on the tuning period. Keep the one with the highest average profit per trade at the 0.075% fee, among those with at least 200 trades.
2. If no combination has at least 200 trades and a positive average there, the strategy has failed. The hidden period is not run.
3. Otherwise run that one combination on the hidden period, once.

**The pass mark, on the hidden period. All three must hold.**

- At least 100 trades.
- Average profit per trade of at least +0.05% of the trade's size, after fees and slippage, at the 0.075% fee.
- Average profit per trade not negative at the 0.1% fee.

The win rate is reported and decides nothing.

**After the result.** A fail means this strategy is not built and not traded, and it is not retuned on these three years. A new idea needs a new hidden period. A pass means the rest of stage 7 is built for the chosen combination, and it must still prove itself in paper trading: one-minute candles cannot show what happens inside a minute.

**Result (2026-11-27, run after commit `b8f7ca4`): FAILED at step 2.** On the tuning period (November 2023 to October 2025; BTC +216%, ETH +112%, BNB +381%; no minute missing) every one of the 12 combinations lost money per trade after fees. The hidden period was not run and stays unseen.

| Combination | Trades | Average per trade at 0.075% | at 0.1% | Wins |
|---|---|---|---|---|
| K=2 half, stop 1x | 2443 | −0.148% | −0.198% | 65.1% |
| K=2 half, stop 2x | 2498 | −0.130% | −0.180% | 72.1% |
| K=2 full, stop 1x | 6969 | −0.196% | −0.246% | 45.8% |
| K=2 full, stop 2x | 6921 | −0.179% | −0.229% | 55.8% |
| K=3 half, stop 1x | 1190 | −0.162% | −0.212% | 63.8% |
| K=3 half, stop 2x | 1170 | −0.138% | −0.188% | 70.4% |
| K=3 full, stop 1x | 3016 | −0.189% | −0.239% | 45.5% |
| K=3 full, stop 2x | 2922 | −0.181% | −0.231% | 53.5% |
| K=4 half, stop 1x | 371 | −0.145% | −0.195% | 61.5% |
| K=4 half, stop 2x | 368 | −0.083% | −0.133% | 69.3% |
| K=4 full, stop 1x | 770 | −0.149% | −0.199% | 46.6% |
| K=4 full, stop 2x | 757 | −0.117% | −0.167% | 53.8% |

By the rule above, this strategy is not built and not traded, and it is not retuned on these years. Reproduce with `python scripts/backtest_download.py` then `python scripts/backtest_run.py tuning`.

#### Stage 7b: the trend test, and its rules fixed before any result (owner decision 2026-11-27)

After the dip strategy failed, the owner chose to test "following the trend" as plain rules, with no Claude judge. Everything below was written and committed **before** the test was run, and nothing in it may be changed after a result has been seen. This is idea 1 of at most 3 that may be checked against this hidden period; after three, a fresh hidden period is needed.

**The rules, the same for every combination.**

- Pairs: BTCUSDT, ETHUSDT, BNBUSDT. Daily candles; a day runs from 00:00 to 24:00 UTC. Long only. One trade per pair at a time; the pairs do not affect each other.
- *Buy signal:* at the close of day D, the pair has no trade, and D's close is **above** the highest close of the `N` days before D (D itself not included).
- *Sell signal:* at the close of day D, the pair has a trade, and D's close is **below** the lowest close of the `M` days before D (D itself not included).
- *Orders:* a signal at the close of day D becomes an immediate order at the **opening price of day D+1**. Nothing is ever bought or sold at the price that made the signal.
- *Size:* 24 USDT per trade (8% of 300 USDT), the same for every trade. Profits are not re-invested.
- *Costs:* every order fills 0.05% worse than the opening price, and pays a fee of 0.1%. The result is also reported at a 0.075% fee, which decides nothing.
- *End of a period:* a trade still open on the last day is sold at that day's close, with the same costs. Each period starts with no trade open.
- *No peeking:* a decision at the close of day D uses only closes up to D. A test changes later days and checks that no earlier decision changes.
- *Missing days:* a signal needs every one of its `N` (or `M`) earlier days to exist. (The downloaded data has no missing day.)
- Not modelled: the daily-loss pause, and Claude.

**The four combinations, each written out in full.**

1. `N`=20, `M`=10: buy at the next day's open after a close above the highest close of the previous 20 days; sell at the next day's open after a close below the lowest close of the previous 10 days.
2. `N`=20, `M`=20: buy at the next day's open after a close above the highest close of the previous 20 days; sell at the next day's open after a close below the lowest close of the previous 20 days.
3. `N`=55, `M`=10: buy at the next day's open after a close above the highest close of the previous 55 days; sell at the next day's open after a close below the lowest close of the previous 10 days.
4. `N`=55, `M`=20: buy at the next day's open after a close above the highest close of the previous 55 days; sell at the next day's open after a close below the lowest close of the previous 20 days.

**The data.** Daily candles from Binance's public archive, from November 2017 (BNBUSDT's first day is 6 November 2017).

- *Choosing period:* 1 January 2018 to 31 October 2022. It starts on 1 January 2018 and not in November 2017 because BNBUSDT needs 55 earlier days before its first signal. November and December 2017 are used only as those earlier days.
- *Hidden period:* 1 November 2022 to 31 October 2026. Earlier days are used only as the `N` and `M` days before a signal.

**Buy-and-hold, the thing to beat: same money, same dates, same costs.** On the first day of the period, 24 USDT of each pair is bought at that day's opening price, 0.05% worse, with the 0.1% fee. On the last day it is sold at that day's close, 0.05% worse, with the 0.1% fee. Its profit is what comes back minus the 72 USDT.

**Worst drop, measured the same way for both.** Each has 72 USDT on the first day. Every day at the close its money is counted: for buy-and-hold, the value of the three holdings; for the bot, 72 USDT plus the profit of finished trades plus the gain or loss of open ones at that close. The worst drop is the largest fall from an earlier high, as a share of that high.

**The procedure.**

1. Run the four combinations on the choosing period. Keep the one with the highest total profit in USDT at the 0.1% fee, among those with at least 20 trades and a profit above zero. On an exact tie, the one listed first.
2. If none has at least 20 trades and a profit above zero, the idea has failed. The hidden period is not run.
3. Otherwise run that one combination on the hidden period, **once**. The result is written to `docs/trend-hidden-result.txt` and committed; the run refuses to start when that file exists.

**The pass mark, on the hidden period, at the 0.1% fee. All four must hold.**

- (a) At least 20 trades.
- (b) The bot's total profit is above zero.
- (c) One of these two:
  - the bot's profit is at least buy-and-hold's profit; or
  - the bot's profit is at least 50% of buy-and-hold's profit **and** the bot's worst drop is at most 50% of buy-and-hold's worst drop.
- (d) The bot's total profit with its single best trade taken away is still above zero.

**Checked before the run (the owner's condition): the hidden period contains a real fall.** Measured on 2026-11-27 from the downloaded prices, with no strategy run. These numbers were looked at **after** the pass mark above was proposed, and the pass mark was not changed.

| Buy-and-hold | Choosing period | Hidden period |
|---|---|---|
| BTCUSDT | +49%, worst drop 81% | +279%, worst drop 53% (6 Oct 2025 to 30 Jun 2026) |
| ETHUSDT | +115%, worst drop 94% | +43%, worst drop 68% (22 Aug 2025 to 25 Jun 2026) |
| BNBUSDT | +3710%, worst drop 80% | +116%, worst drop 58% (8 Oct 2025 to 30 Jun 2026) |
| The three together | +1291%, worst drop 84% | +146%, worst drop 57% (8 Oct 2025 to 30 Jun 2026) |

(These are before costs and from the first day's open; the test computes buy-and-hold exactly, with costs.) So in the hidden period the bot must earn at least as much as buy-and-hold, or at least half of it with a worst drop of at most half of buy-and-hold's.

**After the result.** A fail means this idea is not built and not traded, and it is not retuned on these years. A pass means it is built on plain rules and must then run on paper for some weeks, which proves the machinery (orders, saving, restarts) and not the profit. No real money before both.

**Result of step 1, the choosing period (2026-11-27, run after commit `aa05be6`).** 72 USDT, 1 January 2018 to 31 October 2022, at the 0.1% fee. No day is missing from the data.

| | Trades | Wins | Profit | Worst drop | Profit without the best trade |
|---|---|---|---|---|---|
| Buy-and-hold | 3 | 3 | +926.83 USDT | 84.0% | — |
| 1. `N`=20, `M`=10 | 102 | 53 | +355.21 USDT | 48.9% | +200.63 USDT |
| 2. `N`=20, `M`=20 | 69 | 36 | +617.24 USDT | 57.2% | +273.32 USDT |
| 3. `N`=55, `M`=10 | 67 | 32 | +284.10 USDT | 38.6% | +134.76 USDT |
| 4. `N`=55, `M`=20 | 44 | 26 | +515.23 USDT | 44.1% | +182.08 USDT |

**Chosen for the hidden period: combination 2 (`N`=20, `M`=20).** Noted before the hidden run: on the choosing period itself this combination would not have met condition (c), because it earned less than buy-and-hold and its worst drop (57.2%) is more than half of buy-and-hold's (84.0%). The hidden period is still unseen.

**Result of step 3, the hidden period (2026-11-27, run once, after commit `7deb2db`): FAILED on condition (c).** 72 USDT, 1 November 2022 to 31 October 2026, at the 0.1% fee. The full output is in `docs/trend-hidden-result.txt`.

| | Trades | Wins | Profit | Worst drop | Profit without the best trade |
|---|---|---|---|---|---|
| Buy-and-hold | 3 | 3 | +104.62 USDT | 57.1% | — |
| Combination 2 (`N`=20, `M`=20) | 72 | 29 | +62.53 USDT | 31.3% | +46.23 USDT |

By pair: BTCUSDT 25 trades, +28.96 USDT; ETHUSDT 24 trades, +17.56 USDT; BNBUSDT 23 trades, +16.01 USDT.

- (a) at least 20 trades: yes (72).
- (b) profit above zero: yes.
- (c) at least buy-and-hold's profit, or half of it with half the drop: **no**. The profit (62.53) is more than half of buy-and-hold's (52.31 needed), but the worst drop (31.3%) is more than half of buy-and-hold's (28.6% allowed).
- (d) profit above zero without the best trade: yes.

By the rule above, this idea is not built and not traded, and it is not retuned on these years. The hidden period has now been used for 1 of at most 3 ideas.

#### Stage 7c: the trend rule on ten coins, and its rules fixed before any data is opened (owner decision 2026-11-27)

The owner's next idea: the same trend rule, on ten coins instead of three. Everything below is written and committed **before** the seven new coins are named and before any of their prices is downloaded. Nothing in it may be changed afterwards. The number ten is final. This is idea 2 of at most 3 on the hidden period. Nothing in the live bot changes: this is a replay of past prices only.

Said plainly: the rule already failed on three coins in these same years. Trying it on more coins is a second look at the same years, which the "three ideas" budget allows and counts. That is why the verdict below must also hold on the seven coins nobody has opened.

**What is already fixed and cannot be chosen any more.** One rule only, the one chosen in stage 7b: buy at the next day's open after a close above the highest close of the previous 20 days; sell at the next day's open after a close below the lowest close of the previous 20 days. There is no choosing period and nothing to tune.

**The period.** 1 November 2022 to 31 October 2026 (the hidden period of stage 7b). October 2022 is used only as the 20 earlier days.

**The ten coins.** BTCUSDT, ETHUSDT, BNBUSDT, plus seven more, picked by size at the start of the period and not from today's list:

1. Source: CoinMarketCap's historical snapshot dated **30 October 2022** (the last weekly snapshot before the period), in its order of market value, largest first. If the page cannot be read by Claude Code, the owner opens it in his browser and reads the names in order; no other source is used without the owner's word.
2. Going down that list, a coin is skipped when: it is BTC, ETH or BNB; it is a stablecoin (its price is tied to a currency, such as USDT, USDC, BUSD, DAI); it is a wrapped or staked copy of another coin (such as WBTC or stETH); or Binance's archive has no daily candle for its `<COIN>USDT` pair on every day of October 2022.
3. The first seven coins that are not skipped are the seven. Their order in the snapshot is their rank; BTC, ETH and BNB rank above them, in that order.
4. Nothing about what happened to a coin after 30 October 2022 may be used. A coin that later crashed or was removed from Binance stays in the ten.
5. The seven names, and every coin skipped with its reason, are written here and committed **before** any candle of theirs is downloaded.

**The seven, found on 2026-11-27 after the rules above were committed (commit `4f16d79`), and before any candle of the test period was downloaded.** Read from `coinmarketcap.com/historical/20221030/` ("Historical Snapshot - 30 October 2022"); the first 20 rows were enough.

| Rank on the list | Coin | Decision |
|---|---|---|
| 1 | Bitcoin (BTC) | skipped: already one of the ten |
| 2 | Ethereum (ETH) | skipped: already one of the ten |
| 3 | Tether (USDT) | skipped: stablecoin |
| 4 | BNB | skipped: already one of the ten |
| 5 | USD Coin (USDC) | skipped: stablecoin |
| 6 | XRP | **taken (1)** |
| 7 | Binance USD (BUSD) | skipped: stablecoin |
| 8 | Dogecoin (DOGE) | **taken (2)** |
| 9 | Cardano (ADA) | **taken (3)** |
| 10 | Solana (SOL) | **taken (4)** |
| 11 | Polygon (MATIC) | **taken (5)** |
| 12 | Polkadot (DOT) | **taken (6)** |
| 13 | Shiba Inu (SHIB) | **taken (7)** |

Not needed, because seven were found: Dai (14), TRON (15) and everything below.

The ten, in rank order: BTCUSDT, ETHUSDT, BNBUSDT, XRPUSDT, DOGEUSDT, ADAUSDT, SOLUSDT, MATICUSDT, DOTUSDT, SHIBUSDT.

How "a candle on every day of October 2022" was checked without looking at a price: for each of the seven, Binance's monthly file for October 2022 was downloaded, its checksum verified, the number of different days in it counted (31 for each), and the file deleted. Only the count was displayed. October 2022 is before the test period.

**The rules of the replay.** As in stage 7b (daily candles, UTC days, long only, a signal at the close of day D becomes an order at the open of day D+1, no peeking), with these additions:

- *Size and limits, the same as the live bot's today:* 24 USDT per trade, one trade per coin, and **at most 3 trades open at once** (`max_open_positions`). The bot starts with 72 USDT. Profits are not re-invested.
- *When there are more buy signals than free places:* sales of that morning happen first and free their places; then the buy signals are served in rank order, largest coin first. A signal that finds no free place is dropped; the coin needs a new signal on a later day.
- *Costs on every order, for the bot and for buy-and-hold alike:* the 0.1% fee, the 0.05% worse fill, **and half of that coin's measured spread** (below). Also reported at the 0.075% fee and with double the spread; neither decides anything.
- *A coin removed from Binance during the period:* on the last day it has a candle, an open trade and buy-and-hold's holding of it are sold at that day's close, with the costs. It gives no signal afterwards.
- *A missing day inside a coin's data:* a signal needs every one of its 20 earlier days; the money count uses the last close seen.
- Not modelled: the daily-loss pause, and Claude.

**Each coin's real spread.** Binance's public archive for spot holds candles and trades only, no past order books (checked 2026-11-27: the folders are `klines`, `trades`, `aggTrades`). So a coin's spread on a past day cannot be known. What is used instead: the spread measured **now**, from Binance's public best bid and ask, once a minute for 7 full days, for each of the ten pairs. A coin's spread is the average over those samples of (ask − bid) ÷ the middle price. The ten numbers are written here and committed before any candle of the seven is downloaded. Weakness, stated before the result: today's spread is not the spread of 2023; it may have been wider then.

**How the spread is measured: details fixed on 2026-11-27, before the first sample (added after the rules above; they fill gaps and change nothing already written).**

- *Where and how:* a small script, `scripts/spread_measure.py`, on the server (it runs day and night; the laptop sleeps). Once a minute it asks Binance's public `GET /api/v3/ticker/bookTicker` for the ten pairs, with `symbolStatus=TRADING`, and writes down each pair's best bid and best ask. No key, no database.
- *What counts:* a sample counts when the pair was trading and has a bid above zero and an ask not below the bid. One sample's spread is (ask − bid) ÷ ((ask + bid) ÷ 2).
- *Holes:* the measuring lasts 7 days (10,080 minutes) from its start. A coin's spread is the average of the samples that were actually collected in that time. The number of samples of each coin is written here with the result. Minutes lost to a restart or a network problem are not made up.
- *A pair that does not trade on Binance any more* (no sample at all): it gets the **largest** average spread measured among the other pairs. This is the cautious choice: it can only make the bot's costs higher. Known before the first sample, from Binance's own pair list on 2026-11-27: MATICUSDT is not trading (status `BREAK`); the other nine are. Nothing else about any coin was looked at.

- *Started:* 2026-11-28 at 05:56:14 UTC, on the server, in `~/spread_measure` (script as committed in `87b7f6c`, checksum verified). It ends by itself on 2026-12-05 at 05:56 UTC. The owner allowed this as a one-time exception to "production only through `/deploy`", for this script only; the folder is removed afterwards. Just before, with his approval, the server got its 20 waiting updates and a restart, so no restart is pending during the week.
- *Ended early: a change to the rule above, decided by the owner on 2026-12-03 and written here before any spread number was read and before any candle of the seven coins was downloaded.* The rule said 7 full days (10,080 minutes). The owner decided to stop the measuring on 2026-12-03, after about five and a half days, so that the test does not wait until 2026-12-05. What this changes: each coin's spread is the average of the samples collected up to the stop, about 7,900 minutes instead of 10,080; the measured days are Saturday 28 November to Thursday 3 December, so one full weekend and four working days are covered, and Friday is not. What it does not change: the ten coins, the rule, the costs, the pass mark, and that the run happens once. Why it is still honest: the length was changed without knowing any number it will produce, so it cannot have been chosen to help the result. Weakness, stated before the result: fewer samples, and no Friday. The exact stop time and each coin's number of samples are written with the result, as the rule already requires.

**The ten measured spreads (read on 2026-12-03, written here and committed before any candle of the seven coins is downloaded and before the test is run).** The script was stopped by the owner on the server on 2026-12-03 at 18:12 UTC; its last sample is from 18:12:14 UTC. It ran 5 days, 12 hours and 16 minutes from 2026-11-28 05:56:14 UTC: 7,937 questions asked, 7,937 answered, no minute missed. `samples.csv` holds 71,433 lines (9 trading coins × 7,937). The numbers are exactly as `spread_measure.py summary` printed them:

| Pair | Samples | Average spread |
|---|---|---|
| BTCUSDT | 7,937 | 0.00002% |
| ETHUSDT | 7,937 | 0.00061% |
| BNBUSDT | 7,937 | 0.00183% |
| XRPUSDT | 7,937 | 0.01070% |
| DOGEUSDT | 7,937 | 0.01733% |
| ADAUSDT | 7,937 | 0.06871% |
| SOLUSDT | 7,937 | 0.01405% |
| MATICUSDT | 0 | 0.27652% (not trading: the largest of the others, by the rule) |
| DOTUSDT | 7,937 | 0.15389% |
| SHIBUSDT | 7,937 | 0.27652% |

Every order of a coin pays half of its number, on top of the 0.1% fee and the 0.05% worse fill. They are filled into `SPREAD_PERCENT` in `scripts/trend_ten_run.py`.

**Buy-and-hold, the thing to beat: the same ten coins, the same money, the same dates, the same costs.** On 1 November 2022, 7.20 USDT of each of the ten coins (72 USDT in all) is bought at that day's opening price; on 31 October 2026 it is sold at that day's close (a removed coin as above). Worst drop is measured for both as in stage 7b, each starting with 72 USDT.

**The second, unseen-only run.** The same replay with the seven new coins only: 72 USDT, at most 3 trades open, rank order among the seven; buy-and-hold with 72 USDT split equally over the seven.

**The procedure.** The run happens **once**. Its full output is written to `docs/trend-ten-result.txt` and committed; the run refuses to start when that file exists. The candles of the seven coins are downloaded by the run itself and are not looked at before it.

**Details of the replay, fixed on 2026-11-28 when the code was written, before any spread was known and before any candle of the seven was downloaded.** They fill gaps in the rules above and change nothing already written. The code is `trading/trend_ten.py` and `scripts/trend_ten_run.py`.

- *How the costs add up:* a buy fills at the price × (1 + 0.05% + half the spread); a sale at the price × (1 − 0.05% − half the spread); then the fee is taken from each order.
- *The spread numbers used:* exactly as `spread_measure.py summary` prints them, in percent with 5 decimals.
- *Every trade is 24 USDT,* also after losses, as in stage 7b.
- *A removed coin* is one whose last candle is before 31 October 2026. Its last day gives no signal (there is no next day for the order).
- *An order on a day without a candle:* a buy is dropped; a sale waits for the open of the coin's next candle.
- *A buy signal for the last day of the period* is ignored, as in stage 7b.
- *A month that Binance's archive does not have* is accepted only for MATICUSDT (the one coin known, from Binance's pair list, to be removed) and only at the end of its history. For the nine coins that still trade, data that stops early is a broken download, not a removal. Every file, also one already on the laptop, is checked against the checksum Binance publishes. A hole anywhere else, a failed download or a wrong checksum stops the run **before** anything is calculated; that does not count as the one run, and it may be started again. The one run counts from the moment the calculation starts.
- *Checked before the run, on the three coins already opened only:* with the spread set to zero, the new code gives exactly stage 7b's known result on them (72 trades, bot +62.53 USDT with a 31.3% worst drop, buy-and-hold +104.62 USDT with 57.1%). So the new code plays the same rule.

**The pass mark, at the 0.1% fee. All five must hold.**

- (a) At least 20 trades, in the ten-coin run and in the seven-coin run.
- (b) The bot's total profit is above zero in the ten-coin run.
- (c) In the ten-coin run, one of these two (the same wording as stage 7b, not loosened): the bot's profit is at least buy-and-hold's profit; or the bot's profit is at least 50% of buy-and-hold's profit **and** the bot's worst drop is at most 50% of buy-and-hold's worst drop.
- (d) In the ten-coin run, the bot's total profit with its single best trade taken away is still above zero.
- (e) Condition (c) also holds in the seven-coin run, against buy-and-hold of the same seven.

**What is unseen, and what is not.**

- *Already opened:* BTCUSDT, ETHUSDT and BNBUSDT in this period, and this rule's result on them (bot +62.53 USDT, buy-and-hold +104.62 USDT). That known part is against the bot, so it cannot flatter the result.
- *Unseen:* every candle of the seven new coins. They are chosen by a rule that does not look at them, with nothing left to tune, and condition (e) makes them carry the verdict alone.
- *A limit that cannot be removed:* Claude Code and the owner both know roughly how the crypto market moved in these years. That is why the coins are picked by a fixed list and not by judgement.
- *Truly unseen for everyone:* the future. A pass here must still run on paper for months before any real money.

**Result (2026-12-03, run once, after commit `51abaef`): PASSED, all five conditions.** 72 USDT, 1 November 2022 to 31 October 2026, at the 0.1% fee, with each coin's measured spread. The full output is in `docs/trend-ten-result.txt`. MATICUSDT was removed from Binance during the period (last candle 10 September 2024).

| | Trades | Wins | Profit | Worst drop | Profit without the best trade |
|---|---|---|---|---|---|
| Ten coins: buy-and-hold | 10 | 5 | +35.82 USDT | 65.1% | +15.84 USDT |
| Ten coins: trend rule | 87 | 30 | +82.55 USDT | 38.2% | +7.69 USDT |
| Seven new coins: buy-and-hold | 7 | 2 | +6.34 USDT | 74.6% | −13.46 USDT |
| Seven new coins: trend rule | 82 | 31 | +80.49 USDT | 43.6% | +5.63 USDT |

- (a) at least 20 trades in both runs: yes (87 and 82).
- (b) ten coins, profit above zero: yes.
- (c) ten coins, at least buy-and-hold's profit: yes (82.55 against 35.82), and its worst drop was smaller.
- (d) ten coins, profit above zero without the best trade: yes, by 7.69 USDT.
- (e) seven new coins alone, the same as (c): yes (80.49 against 6.34).

By coin in the ten-coin run (trend rule, then buy-and-hold): BTC +34.52 / +19.98; ETH +6.95 / +3.10; BNB +13.50 / +8.31; XRP −13.56 / +12.17; DOGE +2.07 / −2.92; ADA −30.25 / −3.79; SOL +92.84 / +13.85; MATIC −2.27 / −4.19; DOT −17.84 / −6.17; SHIB −3.41 / −4.51.

**What this pass does and does not show, written the same day:**

- *One trade carries it.* The best single trade earned about 74.86 USDT of the 82.55. Without it the rule made +7.69 USDT in four years on 72 USDT. Condition (d) exists for exactly this and it held, but narrowly. Most of the profit is one coin, SOL (+92.84); six of the ten coins lost money under the rule.
- *Wins are rare.* 30 of 87 trades won (34%). The rule loses small and often, and depends on catching a few large moves. Long losing stretches are normal for it.
- *The limit of three open trades decided a lot.* 808 buy signals found no free place and were dropped. Which coins got the places follows the fixed rank order, largest first.
- *The spread numbers hardly matter.* With double the spread the profit is +81.69 USDT.
- *What was already known.* BTC, ETH and BNB in this period had been seen in stage 7b. The seven new coins had not, and condition (e) rests on them alone.
- *The measuring was cut from 7 days to about 5.5,* decided before any number was read (above).
- The hidden period has now been used for **2 of at most 3** ideas.

**What follows (the rule written before the result):** the idea is built on plain rules, with no Claude judge, and must then prove itself on paper. Paper trading proves the machinery; with a few trades a month it cannot prove the profit for a long time. No real money before both.

**After the result.** A fail means this idea is not built and not traded, and it is not retuned. A pass means it is built on plain rules and must then prove itself on paper, as above. Either way the hidden period has then been used for 2 of at most 3 ideas.

### Stage 8: Order path and the kill switch

- **Goal:** one path for every order (signal → risk engine → router → fill → record) and a stop button that works from the phone.
- **Why:** Because the same path must be used in paper, testnet and live mode, so that what was tested is what trades; and the owner must be able to stop it at once.
- **Example:** `POST /trading/kill` pauses trading and cancels open orders; after a restart the app is still paused until `POST /trading/resume`.
- **Endpoints:** `GET /trading/status`, `POST /trading/kill`, `/trading/resume`, `/trading/orders/test` (development only), `GET /orders`.
- **Carry-over from the stage 4 reviews (must be done before any order is signed):**
  - Sign with the local clock corrected by a recently measured offset per host, or refuse a clock more than 500 ms ahead. Today's 1000 ms tolerance leaves no margin on the "ahead" side, where Binance refuses at 1000 ms.
  - An error type for orders that carries Binance's code, the HTTP status and `Retry-After` as fields. The read-only one carries a sentence only.
  - A timeout on an order means "outcome unknown": look the order up by its client order ID, never send it again. The read-only handler must not be reused for orders.
  - One function that picks the order key: none in shadow, the testnet key in testnet, the trade key only in live. The router never picks from the list of configured keys itself.
  - Compare the fee Binance charged on each fill with the configured fee.
- **Gate:** the owner sends a test order from Postman in paper mode and follows it into pgAdmin; an oversized test order comes out shrunk; kill, restart, still paused, resume. `/kill` from Telegram is proven here if the development bot exists, otherwise at stage 12.
- **Split by the owner on 2026-11-27 into two parts:**
  - **Part A (built 2026-11-27, on `feature/order-path`):** the stop button (`POST /trading/kill`, `/trading/resume`, saved in the same step, restored at startup), `GET /trading/status`, the order diary (`orders` table, migration 0004, `GET /orders`), ticket numbers (`client_order_id`, unique in the database), the router (`trading/router.py`: only `shadow` has a road), and the money checks from the stage 7 reviews. With the owner's three additions, each proven by a test: resume does not clear the daily-loss pause; a sale can only close or shrink a position; the ticket is unique in the database.
  - **Part B (NOT built; waits until a strategy passes its test, owner's decision 2026-11-27):** signed orders to Binance testnet, with everything in the stage 4 carry-over list above, and cancelling waiting orders on kill.
  - **Part A approved by the owner on 2026-11-27 (commit `4f16d79`):** with the app started by himself (shown by `app_started_at`), he saw in Postman: the same ticket buying once; kill; a buy refused while stopped; a sale working while stopped; a sale of "1" BTC selling only the 0.00039 held; the stop still on after a restart; resume; and the diary listing all of it. This is not the stage 8 gate: part B is not built.
  - **`/kill` from Telegram:** not built in part A (it needs a listener for incoming Telegram messages); proven at stage 12, or earlier with the Telegram chat of stage 10.
- **Left open by the reviews of part A (must be handled where named):**
  - Before live: the stop button needs the database twice (the login check and the save). With the database down, kill answers 503 and pauses nothing. Harmless while every order also needs the database; before any path can trade without it, kill must pause in memory on a valid token alone, or the owner needs a second stop path. Also consider an alert on every kill and resume, and asking for the password again on resume.
  - With the strategy loop: it must always send its own ticket number (an order without one is not retry-safe).
  - Part B: the order is engine first, then router (today a `mode_not_built` order is written to the diary without the engine seeing it, which is fine while nothing is sent); `orders.fill_id` points at `paper_fills`, so testnet and live fills need a new migration.
  - An unreadable saved risk state pauses trading, and resume then starts from a clean state: a daily pause that was in the unreadable row is lost. Rare; consider a third lock that resume cannot open.
  - Read-only routes (`/trading/status`, `/orders`, `/trading/risk`) wait behind an order in progress and may write (they create the wallet, save the risk state).

### Stage 9: AI judge and its budget

- **Goal:** Claude evaluates each setup and answers in a fixed format, inside a daily budget.
- **Why:** Because the AI adds judgement on top of fixed rules, but it is a judge and never a safety system: when it fails, the bot takes no new entries and keeps managing open positions by rules.
- **Example:** the AI answers `{"decision": "skip", "reason": "..."}`; at 100% of the day's budget it is not called again until the next UTC day.
- **Endpoints:** `GET /ai/usage`, `/ai/decisions`, `POST /ai/evaluate` (development only, costs tokens).
- **Gate:** the owner sends a sample setup from Postman and reads the verdict; with a deliberately wrong key the app keeps running with new entries off and one Telegram alert; the budget stop is shown by a test.

### Stage 10: Records and the scoreboard

- **Goal:** every trade is stored in full and scored honestly against doing nothing.
- **Why:** Because the decision to use real money rests on these numbers.
- **Example:** `GET /performance/summary` shows profit per trade after fees, win rate and drawdown, next to "just held USDT" and "just held BTC".
- **Endpoints:** `GET /trades`, `/trades/{id}`, `/positions`, `/performance/summary`, `/performance/daily`, `/system/config`, `/system/events`.
- **Gate:** the owner picks one trade in Postman and checks its entry, exit, fees, AI verdict and risk decision against pgAdmin; the summary matches a hand calculation on a small set of trades.
- **Added by the owner on 2026-11-27 (built here, because both need the scoreboard's numbers and stage 9's AI budget):**
  - **Daily report on Telegram, in simple words.** Once a day: the day's trades, the day's profit or loss after fees, what the account is worth, the result since the start next to "just held", whether anything is paused, and whether the machine is healthy. The numbers come from the scoreboard, never from the AI's memory; the AI only words them. When the AI is unavailable or over budget, a plain fixed-format report is sent instead.
  - **Chat with the bot on Telegram.** The owner asks a question and Claude answers from the real records, through a few read-only tools given to it directly (wallet, positions, fills and trades, daily results, risk state, events). No MCP server for now: the bot is our own program, so direct tools do the same with fewer parts; MCP can be added later if the owner wants to ask from the Claude app.
  - **Safety rules for both:** only the owner's Telegram account is answered, everyone else is ignored; the chat is read-only and has no tool that places, cancels or changes an order, changes a limit, or changes the trading mode; no secret is ever sent; every call counts against the AI daily budget, with its own cap so chatting can never use up the judge's budget; text coming from Telegram is treated as a question, never as an instruction to the app. It explains what happened; it does not predict prices.
  - **Added by the owner on 2026-12-03:**
    - **Trade alerts on Telegram.** One message when the bot buys, one when it sells (coin, price, size, and on a sale the profit or loss after fees), and one when trading is paused by the daily-loss limit. Fixed wording from the records, no AI needed, so they cost nothing and work when the AI is down. Built with the strategy loop, so they exist from the first day of paper trading.
    - **Price questions in the chat.** Two more read-only tools: the current price of a pair, and its daily closes over the last days (for "what is the price of Bitcoin, and its average over the past 6 days?"). Averages are calculated by the tool, never by the AI.
    - **What the AI is here:** an analyst that words the daily report and answers questions from the real records. It is not the stage 9 judge that approves or refuses each trade; the trend rule is plain rules. It reports results next to "just held" and says when the numbers are too few to conclude anything; it does not decide to change the strategy. That stays the owner's decision, by the pre-registered tests.
    - **Order of building (owner's priority: production paper trading as soon as possible):** strategy loop with trade alerts, then the first deploy in shadow mode, then the scoreboard numbers, the daily report and the chat, deployed when ready. Trades are recorded from the first day, so nothing is lost by building the report after the deploy.
  - **Gate for these:** the owner receives a daily report and checks two of its numbers against `GET /performance/daily`; he asks one question about a real trade and checks the answer against Postman; a message from another Telegram account gets no answer; a test shows the chat has no tool that changes anything.

### Stage 11: Testnet run

- **Goal:** prove the plumbing with real orders on Binance's fake exchange.
- **Why:** Because paper mode never talks to Binance's order system. Signing, order types and fill messages are only proven by sending real requests. Testnet fees are zero, so this proves plumbing, never profit.
- **Example:** a `LIMIT_MAKER` order is accepted by the testnet, its fill arrives, and our records match the testnet balances within $0.05.
- **Endpoints:** `GET /reconciliation/latest`, `/system/logs`. The stage 4 connection checks are run again in testnet mode.
- **Gate:** a full round trip (buy, sell) on testnet recorded correctly; reconciliation shows no difference; a retried order does not create a duplicate.

### Stage 12: Production, tested end to end

- **Goal:** the backend runs on the server with paper money, and every endpoint is tested there.
- **Why:** Because production differs from the laptop (Docker, another `.env`, real Binance keys, the production database), and a difference is found by testing, not by assuming.
- **Example:** the same Postman collection, switched to the Production environment, runs through the SSH tunnel and every request passes.
- **Built:** the Docker setup, the first `/deploy`, migrations on `arbipilot_prod`, the production `.env`, the Healthchecks ping, `/deploy-check`.
- **Gate:** all 40 endpoints pass from Postman against production (the two development-only ones must answer 404 there); the startup lines show `Environment: PRODUCTION`, `Mode: SHADOW`; `/kill` works from the phone; stopping the app on purpose produces an alert within 10 minutes; the read-only pgAdmin connection can read and cannot change.
- **Before this stage's deploy (from the stage 3 security review):**
  - `POST /auth/register` is open to whoever calls it first. On the server, create the owner account with a command (`scripts/create_owner.py`) or require a one-time setup value, so nobody else can become the owner.
  - A stranger who knows the owner's email can still slow the owner down: keep login at the 15-minute wait, use up the three reset codes an hour. A limit per caller address in front of `/auth` fixes this and must exist before the API is reachable from the internet (pre-live bundle, with HTTPS).
- **Start-up back-off, built 2026-12-03 on `feature/startup-backoff` (brief §6), proven by tests only until this stage:** in production a failed start (port, database or Binance) no longer stops the app. It waits 5 s, 10 s, 20 s ... up to 5 minutes and tries again, with one Telegram message when the outage begins and one when it ends; the rules of `config/environment.py` are checked again before every new try, so a live start that waited past its confirmed date is refused. Development is unchanged: it stops at once. To prove here for real: stop the database user's access or block Binance on purpose, see one message, restore, see the second.
  - Left open by its security review, to handle with the Docker setup: (1) Python as the container's first process ignores Docker's stop signal while it waits, so `docker stop` during an outage takes the 10-second grace period: use `init: true` in the compose file or install a handler; (2) the "running again" message is tried once, so one Telegram hiccup loses it; (3) an unplanned error during a try still ends the process, and Docker's restart then sends a new outage message per restart; (4) the outage message describes the first failed try only.
- **Secrets removed where a log line is made, built 2026-12-03 (`config/logging.py`):** every destination of the logs gets a cleaned line, not only the terminal. Before a second destination is added (a log file here, `GET /system/logs` at stage 11): if logs become structured (JSON with separate fields), each field must be cleaned too; today only the text, the error details and the stack are.
- **After the first two or three deploys by hand (owner decision 2026-11-28): a deploy robot started by a release tag.** A GitHub Actions workflow that runs when the owner pushes a tag `release-YYYYMMDD-N` (or presses "Run" on GitHub): it runs the checks, gets that tag on the server, applies the migrations, restarts `app` and runs the deploy checks, then reports pass or fail. Never started by a merge into `main`: most merges are documents and tests, and a restart with open trades is the owner's decision. It needs its own deploy-only server key stored as a GitHub secret, a stop before a migration that drops or changes a column, and a new wording of hard rule 8 ("production only through `/deploy`"). To check first: whether GitHub's "approve before it runs" is included in the owner's plan for a private repository.
- **This gate is the end of the backend build.** After it, the frontend may start.

### Stage 13: Paper-money period in production

- **Goal:** let the bot trade with paper money on live market data, around the clock, and study the result.
- **Why:** Because this is the only evidence for or against using real money: the strategy, the AI's judgement and the risk limits working together on real prices.
- **Example:** after 100 paper trades the scoreboard shows whether profit per trade after fees is reliably above zero, and whether the AI's "skip" decisions avoided losers or winners.
- **What is studied:** profit per trade after fees, drawdown, the two baselines, how often the AI agreed and whether it helped, how often the risk engine shrank or refused orders, uptime and reconnects, AI cost per day.
- **Gate:** the promotion criteria in `decisions.yaml` are met (at least 100 paper trades and the other values from `docs/day0-recap.md`). If they are not met, the strategy is changed in development and the period starts again. No real money.

### Stage 14: Frontend (separate repo)

- Starts after stage 12 and can run alongside stage 13. It talks to this backend only through the API described in `docs/api.md`. It is part of the pre-live bundle (dashboard with two-factor login, HTTPS and the other deferred items).

### Stage 15: Real money

- **Only** after stage 13's gate is passed, the pre-live bundle is done, and the owner tells Claude Code in his own words to go live. It starts on a small base and scales toward $300 while the results hold.

## 5. Endpoint count

2 (health) + 9 (login and users) + 7 (connection checks) + 3 (market) + 5 (trading control) + 8 (data) + 3 (AI) + 3 (system) = 40. Stage 12 runs all of them against production.

## 6. What this file does not decide

- Strategy details and limit values: `OBJECTIVES.md`, the decisions file and `docs/day0-recap.md` (owner action 0; not yet in the repo).
- The examples for stages 6 to 13 come from `docs/project-brief.md`. They are corrected here once those three files are in the repo.
