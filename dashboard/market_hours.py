"""Market-hours gating — only alert when you can actually trade the stock.

You trade on Avanza from Sweden. US stocks are tradeable 15:30-22:00 Swedish
time; Stockholm stocks 09:00-17:30. There's no point getting pinged at 03:00
about US-stock news you can't act on until the afternoon, so the alert loop
gates on whether the ticker's market is currently open (optionally including a
pre-market window, since news right before the open is the most tradeable).

Times are computed in each market's *local* timezone via the stdlib zoneinfo
database, so this stays correct across daylight-saving changes in both Sweden
and the US without any manual adjustment.

Caveats (kept intentionally simple):
  * Regular-session hours only; we don't model every exchange holiday. A US
    market holiday will look "open" here — worst case you get an alert you can't
    immediately trade. Add holidays later if it matters.
  * Pre-market window is a convenience flag, not real extended-hours trading
    (Avanza's after/pre-market access is limited).
"""

from dataclasses import dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Market:
    name: str
    tz: str          # IANA timezone, e.g. "America/New_York"
    open: time       # regular session open, local time
    close: time      # regular session close, local time

    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.tz)


# Regular cash-session hours in each market's own local time.
MARKETS: dict[str, Market] = {
    "US": Market("US", "America/New_York", time(9, 30), time(16, 0)),
    "Nordic": Market("Nordic", "Europe/Stockholm", time(9, 0), time(17, 30)),
}


def is_market_open(
    market: str,
    now: datetime | None = None,
    premarket_minutes: int = 0,
) -> bool:
    """Is ``market`` open right now (optionally including a pre-market window)?

    ``premarket_minutes`` widens the open by that many minutes earlier, so news
    just before the bell still alerts. Weekends are always closed.
    """
    m = MARKETS.get(market)
    if m is None:
        return True  # unknown market — don't suppress, fail open

    local_now = (now or datetime.now(tz=m.zone())).astimezone(m.zone())

    # Monday=0 .. Sunday=6
    if local_now.weekday() >= 5:
        return False

    # Effective open, pulled earlier by the pre-market window.
    open_minutes = m.open.hour * 60 + m.open.minute - premarket_minutes
    close_minutes = m.close.hour * 60 + m.close.minute
    now_minutes = local_now.hour * 60 + local_now.minute

    return open_minutes <= now_minutes < close_minutes


def market_status(market: str, now: datetime | None = None) -> str:
    """Human-readable 'open'/'closed' with local time, for logging."""
    m = MARKETS.get(market)
    if m is None:
        return f"{market}: unknown (treated as open)"
    local_now = (now or datetime.now(tz=m.zone())).astimezone(m.zone())
    state = "OPEN" if is_market_open(market, now) else "closed"
    return f"{market} {state} (local {local_now:%H:%M %a})"
