"""Costs by year: price year, discounting, perspective, uncertainty (docs/SPEC_PHASE2.md, 10.3)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from polisight.core.economics import EconomicsSpec
from polisight.core.policy import CostItem, Costs
from polisight.methods.context import MethodError

Array = NDArray[np.float64]


def constant_prices(item: CostItem, year: int, costs: Costs, economics: EconomicsSpec) -> float:
    """What an item cost in a year, in the money of the price year."""
    amount = item.by_year.get(year, 0.0)
    if item.prices == "constant" or amount == 0:
        return amount
    if economics.deflator is None:
        raise MethodError(
            f"cost item `{item.id}` is in the money of each year, and the pack declares no price index"
        )
    index = economics.deflator.by_year
    missing = sorted({year, costs.price_year} - set(index))
    if missing:
        raise MethodError(f"the price index has no figure for {missing}")
    return amount * index[costs.price_year] / index[year]


def discount_factors(years: list[int], base: int, rate: float) -> Array:
    return np.asarray([(1 + rate) ** -(year - base) for year in years], dtype=float)


@dataclass(frozen=True)
class CostTable:
    items: list[CostItem]
    years: list[int]
    stated: Array  # items x years, as declared
    constant: Array  # items x years, in the money of the price year
    factor: Array  # by year, discounting

    @property
    def discounted(self) -> Array:
        """By item, over the horizon."""
        return np.asarray(self.constant @ self.factor)

    def draw(self, rng: np.random.Generator, size: int) -> Array:
        """Discounted total, each uncertain item multiplied by its own drawn factor."""
        total = np.zeros(size)
        for item, amount in zip(self.items, self.discounted, strict=True):
            total += amount * (item.factor.draw(rng, size) if item.factor is not None else 1.0)
        return total


def cost_table(
    costs: Costs, economics: EconomicsSpec, years: list[int], base: int, rate: float, perspective: str
) -> CostTable:
    """The public budget counts what the budget pays; society counts compliance and lost
    opportunities as well."""
    items = [item for item in costs.items if perspective == "society" or item.kind == "budget"]
    if not items:
        raise MethodError(f"no cost item belongs to the perspective `{perspective}`")
    stated = np.array([[item.by_year.get(year, 0.0) for year in years] for item in items], dtype=float)
    constant = np.array([[constant_prices(item, year, costs, economics) for year in years] for item in items])
    return CostTable(items, years, stated, constant, discount_factors(years, base, rate))
