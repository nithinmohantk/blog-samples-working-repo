import pytest

from cost import break_even_used_gb, gp3_month, gp3a_month


def test_pricing_page_example_14_monthly_rates():
    # 1,000 GB written, 10,000 IOPS, 500 MB/s: (0.08*500 + 0.06*500) + 0.005*10000 + 0.06*500
    assert gp3a_month(1000, 10000, 500) == pytest.approx(70 + 50 + 30)


def test_gp3_includes_its_baseline():
    assert gp3_month(1000) == pytest.approx(80.0)
    assert gp3_month(1000, 6000, 250) == pytest.approx(80 + 15 + 7.5)


def test_gp3a_bills_the_baseline():
    assert gp3a_month(0) == pytest.approx(22.5)
    assert gp3a_month(0, 1000, 125) == pytest.approx(12.5)


def test_small_volume_never_wins():
    assert break_even_used_gb(100) is None
    assert break_even_used_gb(250) is None


def test_break_even_needs_281_gb_unused_below_the_tier():
    assert 500 - break_even_used_gb(500) == pytest.approx(281.25)


def test_full_volume_wins_above_1625_gb():
    assert gp3a_month(1625) == pytest.approx(gp3_month(1625))
    assert gp3a_month(2000) < gp3_month(2000)
    assert gp3a_month(1500) > gp3_month(1500)


def test_extra_performance_costs_the_same_on_both():
    assert gp3_month(1000, 9000, 400) - gp3_month(1000) == pytest.approx(gp3a_month(400, 9000, 400) - gp3a_month(400))


def test_gp3a_minimums_are_enforced():
    with pytest.raises(ValueError):
        gp3a_month(100, 500, 125)
