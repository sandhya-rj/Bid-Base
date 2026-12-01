"""100% exact decimal.Decimal costing, rollup, margin, and FAR 52.219-14 workshare engine."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from pydantic import BaseModel, Field, field_validator

PENNY = Decimal("0.01")
HUNDRED = Decimal("100.00")


def _to_decimal(value: Any, field_name: str = "value") -> Decimal:
    """Convert numeric input to Decimal, strictly forbidding Python float."""
    if isinstance(value, float):
        raise TypeError(
            f"float is forbidden in financial calculations ({field_name}={value!r}); use Decimal or str."
        )
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _money(val: Decimal) -> Decimal:
    return val.quantize(PENNY, rounding=ROUND_HALF_UP)


class LaborLineInput(BaseModel):
    """Single WBS staffing / labor line item."""

    role: str
    hours: Decimal
    hourly_rate_usd: Decimal
    is_subcontractor: bool = False

    @field_validator("hours", "hourly_rate_usd", mode="before")
    @classmethod
    def _reject_float(cls, v: Any, info: Any) -> Decimal:
        return _to_decimal(v, info.field_name)


class DirectCostInput(BaseModel):
    """Non-labor direct cost line (licensing, infrastructure, travel, ODC)."""

    category: str  # licensing | infrastructure | subcontractor | odc
    description: str
    amount_usd: Decimal

    @field_validator("amount_usd", mode="before")
    @classmethod
    def _reject_float(cls, v: Any, info: Any) -> Decimal:
        return _to_decimal(v, info.field_name)


class CostModelInput(BaseModel):
    """Full Solution Prep costing model inputs."""

    labor_lines: list[LaborLineInput] = Field(default_factory=list)
    direct_costs: list[DirectCostInput] = Field(default_factory=list)
    fringe_rate_pct: Decimal = Decimal("28.00")
    overhead_rate_pct: Decimal = Decimal("15.00")
    ga_rate_pct: Decimal = Decimal("10.00")
    contingency_pct: Decimal = Decimal("5.00")
    target_margin_pct: Decimal = Decimal("12.00")
    min_margin_floor_pct: Decimal = Decimal("8.00")
    is_set_aside_services: bool = True

    @field_validator(
        "fringe_rate_pct",
        "overhead_rate_pct",
        "ga_rate_pct",
        "contingency_pct",
        "target_margin_pct",
        "min_margin_floor_pct",
        mode="before",
    )
    @classmethod
    def _reject_float(cls, v: Any, info: Any) -> Decimal:
        return _to_decimal(v, info.field_name)


class CostBreakdownResult(BaseModel):
    """Exact penny-accurate cost rollup and compliance checks."""

    prime_labor_base_usd: Decimal
    subcontractor_labor_usd: Decimal
    fringe_usd: Decimal
    overhead_usd: Decimal
    burdened_labor_usd: Decimal
    licensing_usd: Decimal
    infrastructure_usd: Decimal
    subcontractor_direct_usd: Decimal
    other_direct_usd: Decimal
    direct_subtotal_usd: Decimal
    ga_usd: Decimal
    contingency_usd: Decimal
    total_cost_usd: Decimal
    target_price_usd: Decimal
    gross_profit_usd: Decimal
    actual_margin_pct: Decimal
    margin_floor_passed: bool
    subcontractor_total_usd: Decimal
    subcontract_workshare_pct: Decimal
    far_52_219_14_compliant: bool


def calculate_cost_model(inp: CostModelInput) -> CostBreakdownResult:
    """Compute exact Decimal cost rollup, margin check, and FAR 52.219-14 compliance."""
    prime_labor = Decimal("0.00")
    sub_labor = Decimal("0.00")
    for line in inp.labor_lines:
        ext = _money(line.hours * line.hourly_rate_usd)
        if line.is_subcontractor:
            sub_labor += ext
        else:
            prime_labor += ext

    prime_labor = _money(prime_labor)
    sub_labor = _money(sub_labor)
    fringe = _money(prime_labor * (inp.fringe_rate_pct / HUNDRED))
    overhead = _money((prime_labor + fringe) * (inp.overhead_rate_pct / HUNDRED))
    burdened_labor = _money(prime_labor + fringe + overhead + sub_labor)

    licensing = Decimal("0.00")
    infrastructure = Decimal("0.00")
    sub_direct = Decimal("0.00")
    odc = Decimal("0.00")
    for dc in inp.direct_costs:
        amt = _money(dc.amount_usd)
        cat = dc.category.strip().lower()
        if cat == "licensing":
            licensing += amt
        elif cat == "infrastructure":
            infrastructure += amt
        elif cat == "subcontractor":
            sub_direct += amt
        else:
            odc += amt

    licensing = _money(licensing)
    infrastructure = _money(infrastructure)
    sub_direct = _money(sub_direct)
    odc = _money(odc)

    direct_subtotal = _money(
        burdened_labor + licensing + infrastructure + sub_direct + odc
    )
    ga = _money(direct_subtotal * (inp.ga_rate_pct / HUNDRED))
    contingency = _money((direct_subtotal + ga) * (inp.contingency_pct / HUNDRED))
    total_cost = _money(direct_subtotal + ga + contingency)

    margin_factor = Decimal("1.00") - (inp.target_margin_pct / HUNDRED)
    if margin_factor <= Decimal("0"):
        raise ValueError("target_margin_pct must be strictly less than 100")

    target_price = _money(total_cost / margin_factor)
    gross_profit = _money(target_price - total_cost)
    actual_margin_pct = (
        _money((gross_profit / target_price) * HUNDRED)
        if target_price > Decimal("0")
        else Decimal("0.00")
    )
    margin_floor_passed = actual_margin_pct >= inp.min_margin_floor_pct

    subcontractor_total = _money(sub_labor + sub_direct)
    subcontract_workshare_pct = (
        _money((subcontractor_total / target_price) * HUNDRED)
        if target_price > Decimal("0")
        else Decimal("0.00")
    )
    far_compliant = (
        subcontract_workshare_pct <= Decimal("50.00")
        if inp.is_set_aside_services
        else True
    )

    return CostBreakdownResult(
        prime_labor_base_usd=prime_labor,
        subcontractor_labor_usd=sub_labor,
        fringe_usd=fringe,
        overhead_usd=overhead,
        burdened_labor_usd=burdened_labor,
        licensing_usd=licensing,
        infrastructure_usd=infrastructure,
        subcontractor_direct_usd=sub_direct,
        other_direct_usd=odc,
        direct_subtotal_usd=direct_subtotal,
        ga_usd=ga,
        contingency_usd=contingency,
        total_cost_usd=total_cost,
        target_price_usd=target_price,
        gross_profit_usd=gross_profit,
        actual_margin_pct=actual_margin_pct,
        margin_floor_passed=margin_floor_passed,
        subcontractor_total_usd=subcontractor_total,
        subcontract_workshare_pct=subcontract_workshare_pct,
        far_52_219_14_compliant=far_compliant,
    )
