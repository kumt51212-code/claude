"""Tests for the kerosene consumption prediction engine."""

import pytest
from app.prediction import estimate_daily_consumption


class TestEstimateDailyConsumption:
    def test_no_consumption_above_20(self):
        assert estimate_daily_consumption(20.0) == 0.0
        assert estimate_daily_consumption(25.0) == 0.0
        assert estimate_daily_consumption(35.0) == 0.0

    def test_minimal_consumption_15_to_20(self):
        result = estimate_daily_consumption(15.0)
        assert result == pytest.approx(1.0)
        result = estimate_daily_consumption(17.5)
        assert result == pytest.approx(0.5)

    def test_low_consumption_10_to_15(self):
        result = estimate_daily_consumption(10.0)
        assert result == pytest.approx(2.5)
        result = estimate_daily_consumption(12.5)
        assert result == pytest.approx(1.75)

    def test_moderate_consumption_5_to_10(self):
        result = estimate_daily_consumption(5.0)
        assert result == pytest.approx(4.5)
        result = estimate_daily_consumption(7.5)
        assert result == pytest.approx(3.5)

    def test_high_consumption_0_to_5(self):
        result = estimate_daily_consumption(0.0)
        assert result == pytest.approx(6.5)
        result = estimate_daily_consumption(2.5)
        assert result == pytest.approx(5.5)

    def test_very_high_consumption_negative_5_to_0(self):
        result = estimate_daily_consumption(-5.0)
        assert result == pytest.approx(8.5)
        result = estimate_daily_consumption(-2.5)
        assert result == pytest.approx(7.5)

    def test_extreme_cold_below_negative_5(self):
        result = estimate_daily_consumption(-10.0)
        assert result == pytest.approx(10.0)
        result = estimate_daily_consumption(-15.0)
        assert result == pytest.approx(11.5)

    def test_consumption_increases_as_temp_decreases(self):
        temps = [25, 20, 15, 10, 5, 0, -5, -10]
        consumptions = [estimate_daily_consumption(t) for t in temps]
        for i in range(len(consumptions) - 1):
            assert consumptions[i] <= consumptions[i + 1], (
                f"Consumption should increase as temperature drops: "
                f"{temps[i]}°C={consumptions[i]} vs {temps[i+1]}°C={consumptions[i+1]}"
            )

    def test_consumption_is_non_negative(self):
        for t in range(-20, 40):
            assert estimate_daily_consumption(float(t)) >= 0.0

    def test_typical_koriyama_winter(self):
        """Koriyama January average is ~0.9°C, expect 4-7 L/day."""
        result = estimate_daily_consumption(0.9)
        assert 4.0 <= result <= 7.0

    def test_typical_koriyama_spring(self):
        """Koriyama April average is ~10.8°C, expect 1-3 L/day."""
        result = estimate_daily_consumption(10.8)
        assert 1.0 <= result <= 3.0
