from __future__ import annotations

from app.db import Database


def test_position_buy_and_sell_tracks_realized_pnl(tmp_path) -> None:
    db = Database(tmp_path / "bot.sqlite3")
    db.init()

    db.apply_buy("KRW-BTC", volume=1.0, gross_krw=100.0, fee=0.0)
    realized = db.apply_sell("KRW-BTC", volume=1.0, gross_krw=110.0, fee=1.0)
    position = db.get_position("KRW-BTC")

    assert realized == 9
    assert position["volume"] == 0
    assert position["realized_pnl_krw"] == 9

