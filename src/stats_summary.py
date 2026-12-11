from decimal import Decimal

from models import OrderHandleResult, Stats


class StatsSummary:
    def __init__(self):
        self._stats = Stats()

    def digest(self, result: OrderHandleResult) -> None:
        self._stats.messages_processed += 1
        if result.rejected:
            count = self._stats.messages_not_applied.get(result.rejected, 0)
            self._stats.messages_not_applied[result.rejected] = count + 1
            return
        if result.trade_qty > 0 and result.trade_price is not None:
            self._stats.total_executed_volume += result.trade_qty
            self._stats.vwap_numerator += result.trade_price * result.trade_qty
            self._stats.total_trade_qty += result.trade_qty

    def record_parse_error(self) -> None:
        self._stats.messages_processed += 1
        count = self._stats.messages_not_applied.get("parse_error", 0)
        self._stats.messages_not_applied["parse_error"] = count + 1

    def set_live_orders(self, count: int) -> None:
        self._stats.live_orders = count

    def set_wall_clock(self, seconds: float) -> None:
        self._stats.wall_clock_seconds = seconds

    def get_stats(self) -> Stats:
        return self._stats
