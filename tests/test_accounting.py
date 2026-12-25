from decimal import Decimal as D

import pytest

from app.core.accounting import Holding, apply_buy, apply_sell


def test_worked_example():
    holding = apply_buy(Holding(), D(100), D(10), D(5))
    assert holding == Holding(D(10), D("100.5"))
    holding = apply_buy(holding, D(120), D(5), D(3))
    assert holding == Holding(D(15), D("107.2"))
    holding, first = apply_sell(holding, D(130), D(6), D(4))
    assert holding == Holding(D(9), D("107.2"))
    holding, second = apply_sell(holding, D(110), D(9), D(2))
    assert holding == Holding()
    assert (first, second) == (D("132.8"), D("23.2"))


def test_cannot_oversell():
    with pytest.raises(ValueError):
        apply_sell(Holding(D(1), D(10)), D(10), D(2), D(0))
