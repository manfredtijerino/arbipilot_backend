# Session 3 recap (2026-11-27 to 2026-11-28)

Written on 2026-12-01, at the start of session 4, from `docs/build-roadmap.md`, the commits and `docs/api.md`, because session 3 ended without a recap. It was written on a new Mac (see section 6), where the checks could not be run.

Stages 4 to 6, the shared parts of stage 7, stage 8 part A, and three strategy tests on past prices. Everything up to stage 8 part A is in `main` (pull requests #2 to #6, `main` = `20eb44a`). The ten-coin test code is on `feature/trend-ten` (`c9c7879`), pushed and not merged.

## 1. What was built

- Stage 4 (commit `a49cb38`): `api/routes/integrations.py`, `api/schemas/integrations.py`, `services/integration_service.py`, `monitoring/healthchecks.py`, `monitoring/server_info.py`.
- Stage 5 (commit `8e3b603`): `exchange/rest_client.py` (one shared client, no redirects, rate-limit headers, `Decimal` parsing), `exchange/market_stream.py`, `exchange/filters.py`, `exchange/recorder.py`, `exchange/numbers.py`, `services/market_service.py`, `api/routes/market.py`, `api/schemas/market.py`.
- Stage 6 (commit `e3e301b`): `decisions.yaml`, `config/decisions.py`, `trading/risk.py`, `trading/account.py`, `GET /trading/risk`.
- Stage 7, shared parts (commit `c5ca68c`): `trading/fees.py`, `trading/paper.py`, `services/paper_service.py`, `database/models/paper.py`, `database/repositories/paper_repository.py`, migration `0003` (`paper_account`, `paper_positions`, `paper_fills`, `risk_state`).
- Stage 7a, dip backtest (commits `b8f7ca4`, `fa905c1`): `trading/backtest.py`, `trading/strategy.py`, `exchange/history.py`, `scripts/backtest_download.py`, `scripts/backtest_run.py`.
- Stage 7b, trend test on three coins (commits `aa05be6`, `7deb2db`, `076882b`): `trading/trend.py`, `scripts/trend_run.py`, `docs/trend-hidden-result.txt`.
- Stage 8 part A (commit `4f16d79`): `api/routes/trading.py`, `api/routes/orders.py`, `api/schemas/trading.py`, `trading/router.py`, `database/models/order.py`, `database/repositories/order_repository.py`, migration `0004` (`orders` table and money checks).
- Stage 7c, trend test on ten coins (branch `feature/trend-ten`): `scripts/spread_measure.py`, `trading/trend_ten.py`, `scripts/trend_ten_run.py`, their tests, and the rules in `docs/build-roadmap.md`.
- `README.md`: the owner's guide for manual work, production and `.env` (on `feature/trend-ten`).
- `CLAUDE.md`: the lesson of 2026-11-27 about stopping the app by its process number.

## 2. Endpoints

`docs/api.md` now lists 29 built and 13 planned. Added in this session, each with tests and a Postman request, each run by the owner against development:

| Endpoint | Stage |
|---|---|
| `GET /integrations/binance`, `/integrations/binance/balances`, `/integrations/database`, `/integrations/claude`, `/integrations/server` | 4 |
| `POST /integrations/telegram/test`, `/integrations/healthchecks/test` | 4 |
| `GET /market/symbols`, `/market/ticker/{symbol}`, `/market/stream/status` | 5 |
| `GET /trading/risk` | 6 |
| `GET /trading/positions`, `/trading/fills`, `POST /trading/orders/test` (development only) | 7, shared parts |
| `GET /trading/status`, `POST /trading/kill`, `/trading/resume`, `GET /orders` | 8 part A |

## 3. Decisions made

| Decision | Who | Why |
|---|---|---|
| The limits: 8% per trade, 2% daily loss, 3 trades open, 1 per pair, 8 orders a minute, 300 USDT paper capital | Owner, 2026-11-27 | The three documents of owner action 0 are not on the laptop, so he gave the values himself |
| A strategy must pass a test on past prices, with rules and pass mark committed before any result, before it is built | Owner, 2026-11-27 | So a result cannot be flattered by tuning after the fact |
| "Buy the dip, with Claude as the judge" is dropped | The pre-registered rule | All 12 combinations lost money per trade on the tuning period; the hidden period was not opened |
| "Follow the trend" on BTC, ETH and BNB is dropped | The pre-registered rule | It failed condition (c): profit +62.53 USDT against +104.62 for holding, worst drop 31.3% where 28.6% was allowed |
| At most 3 ideas may be checked against the hidden period (1 November 2022 to 31 October 2026) | Owner and Claude Code, 2026-11-27 | Every extra look makes a lucky pass more likely. Used so far: 1 |
| Idea 2: the same trend rule on ten coins, seven of them picked by size on 30 October 2022 | Owner, 2026-11-27 | His next idea; the seven unseen coins must carry the verdict alone (condition (e)) |
| Each coin's spread is measured now, for 7 days, on the server | Claude Code, accepted by the owner | Binance publishes no past order books |
| One-time exception to "production only through `/deploy`" for `scripts/spread_measure.py` | Owner, 2026-11-28 | The laptop sleeps; the script needs no key, no `.env` and no database. The folder `~/spread_measure` is removed afterwards |
| Stage 8 split: part A (stop button, order diary, tickets) now; part B (signed testnet orders) only after a strategy passes | Owner, 2026-11-27 | No reason to build the order road before there is something to send |
| Daily Telegram report and a read-only Telegram chat, at stage 10 | Owner, 2026-11-27 | He wants to follow the bot from his phone in plain words |
| A deploy robot started by a release tag, after the first two or three deploys by hand | Owner, 2026-11-28 | Fewer manual steps; never started by a merge |

## 4. Open questions

Waiting on the owner:

- **Hard rule 12 wording.** `docs/api.md` already names the five `/auth` endpoints that cannot require login; `CLAUDE.md` and `.claude/rules/api.md` still say "except the health endpoints". May Claude Code update them? Open since session 2.
- **The fee.** `fees.taker_pct` in `decisions.yaml` is 0.1% until he confirms his rate.
- **Is "a price older than 10 seconds is stale" a technical value or a limit in `decisions.yaml`?** (`QUOTE_STALE_SECONDS` in `exchange/config.py`.)
- **The watched pairs** are a placeholder (`MARKET_SYMBOLS`) until a strategy names them.
- Still open from session 1: clock tolerance 1000 ms, how much the health endpoints say, `verify-full` TLS, and brief §17 questions 1, 4, 5, 6, 7, 8.

## 5. Test status

2026-12-01, on `feature/trend-ten` (`c9c7879`), on the new Mac after the owner built `.venv` with Python 3.13.18: `ruff format --check` clean (204 files), `ruff check` clean, `pytest` 1135 passed. `pytest -m integration` 18 passed on 2026-12-02, after `.env` was filled.

## 6. Environments

- **Development, new Mac (first seen 2026-12-01):** the project folder is a fresh copy from GitHub made on 2026-11-30. The laptop was fully reset. `.venv` (Python 3.13.18) was rebuilt by the owner and `.env` recreated on 2026-12-01 with its secret values still to fill. Still missing: the downloaded price files, and the SSH setup for the server (the name `arbipilot` is unknown and the server's address is not trusted yet). Nothing can run here until these exist.
- **Development database `arbipilot_dev`:** as left on 2026-11-28: migrations `0001` to `0004`, the owner's account, the paper account and the order diary from his Postman tests.
- **Production:** nothing deployed. `arbipilot_prod` has no tables. The server got its updates and a restart on 2026-11-28.
- **On the server, outside the app:** `~/spread_measure`, started 2026-11-28 at 05:56:14 UTC, ends by itself on 2026-12-05 at 05:56 UTC. Checked by the owner on 2026-12-03 at about 15:50 UTC (counts only, no price looked at): the script is running, the log shows `asked 7740, answered 7740` at 14:55 UTC (no minute missed in 5 days 9 hours), and `samples.csv` has 70,182 lines (9 coins that trade × 7,798 minutes).
- **Git:** `main` = `20eb44a`. `feature/trend-ten` = `c9c7879`, pushed, not merged. The new Mac's copy uses GitHub over HTTPS.

## 7. Known problems

- `server.py`: still no back-off and no "one Telegram alert per outage". Must be fixed before the first `/deploy`. Planned for session 4; needs the checks to run first.
- `config/logging.py`: secret scrubbing is attached to the terminal handler only.
- `services/auth_service.py`: the waits for unknown emails live in memory and are forgotten on restart.
- `trading/paper.py`: fills are at-once only; the trade-through rule and the delay are not modelled, so they are not honest shadow results yet.
- `api/routes/trading.py`: the stop button needs the database twice; with the database down, kill answers 503 and pauses nothing. To fix before live.
- Read-only routes (`/trading/status`, `/orders`, `/trading/risk`) wait behind an order in progress and may write.
- One app process only: the paper account's lock is per process.
- Before the API is reachable from the internet: no limit per caller address on `/auth`; `POST /auth/register` is open to whoever calls first on a fresh production database.
- The full lists are in `docs/build-roadmap.md` under stages 7, 8 and 12.

## 8. Next session

1. Make the new Mac able to work: Python 3.13 and `.venv`, `.env`, SSH to the server (owner actions 14 to 16); then run `/preflight` and the integration tests.
2. Check the spread measurement on the server. After 2026-12-05 05:56 UTC: write the ten spread numbers into the roadmap, commit them, remove `~/spread_measure`, then run the ten-coin test once.
3. `server.py` back-off and one Telegram alert per outage, on its own branch from `main`.

## 9. Owner actions

Pending, from `docs/owner-actions.md`:

| # | Action | When |
|---|---|---|
| 0 | The strategy (when to buy and sell) and the pairs to watch, from `OBJECTIVES.md` or his answers. The limits were given on 2026-11-27 | Being settled by the strategy tests of stage 7 |
| 2c | Replace the development Telegram bot token | Owner decided 2026-11-20 to keep it; can be revoked at any time |
| 3 | Confirm the bot token in the laptop's `.env` belongs to a development bot, not the production one | Pending confirmation |
| 4 | Add the two permanent pgAdmin connections | Pending |
| 6 | Copy generated secrets from `.env` into the password manager. Waiting: `JWT_SECRET` | Recurring |
| 8 | Run his Postman requests against development and say whether they pass | Before every deploy |
| 9 | Fill the production-only keys into the server's `.env` | First deploy |
| 10 | Add the server's deploy key to GitHub, if Claude Code cannot | First deploy |
| 11 | Open the SSH tunnel when Postman should reach production | After the first deploy |
| 12 | Confirm about $300 USDT and $10 BNB are in the Binance Spot wallet | Before going live |
| 13 | Tell Claude Code to go live | After the promotion criteria are met |
| 14 | New Mac: allow Claude Code to install Python 3.13 and build `.venv` | Now |
| 15 | New Mac: fill the laptop's `.env` from the password manager or the old laptop | Now |
