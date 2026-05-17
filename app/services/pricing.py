"""Pricing, allocation models, and the GBM walk used by the generator.

The symbol universe spans ~30 instruments across asset classes. Each
allocation model defines target asset-class percentages and an annualized
expected return ``mu`` paired with a fixed volatility ``sigma``. The GBM
walk produces a 3-year daily series ending at a target value — the
generator uses this to anchor account histories to known final balances.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

AllocationName = Literal["Aggressive", "Balanced", "Conservative"]
AssetClass = Literal["Equity", "FixedIncome", "Cash", "Alternative"]

TRADING_DAYS_PER_YEAR = 252


@dataclass(frozen=True)
class Symbol:
    symbol: str
    cusip: str
    description: str
    asset_class: AssetClass
    price: float


SYMBOL_UNIVERSE: list[Symbol] = [
    # Equity — individual large caps
    Symbol("AAPL", "037833100", "APPLE INC", "Equity", 189.34),
    Symbol("MSFT", "594918104", "MICROSOFT CORP", "Equity", 412.75),
    Symbol("GOOGL", "02079K305", "ALPHABET INC CLASS A", "Equity", 156.12),
    Symbol("AMZN", "023135106", "AMAZON.COM INC", "Equity", 178.49),
    Symbol("NVDA", "67066G104", "NVIDIA CORP", "Equity", 132.18),
    Symbol("META", "30303M102", "META PLATFORMS INC CLASS A", "Equity", 482.11),
    Symbol("BRK.B", "084670702", "BERKSHIRE HATHAWAY INC CLASS B", "Equity", 418.30),
    Symbol("JPM", "46625H100", "JPMORGAN CHASE & CO", "Equity", 198.65),
    Symbol("JNJ", "478160104", "JOHNSON & JOHNSON", "Equity", 158.92),
    Symbol("V", "92826C839", "VISA INC CLASS A", "Equity", 268.41),
    Symbol("PG", "742718109", "PROCTER & GAMBLE CO", "Equity", 164.27),
    Symbol("HD", "437076102", "HOME DEPOT INC", "Equity", 354.08),
    # Equity — broad / sector ETFs
    Symbol("VTI", "922908769", "VANGUARD TOTAL STOCK MKT ETF", "Equity", 265.42),
    Symbol("VOO", "922908363", "VANGUARD S&P 500 ETF", "Equity", 478.10),
    Symbol("SPY", "78462F103", "SPDR S&P 500 ETF TRUST", "Equity", 521.84),
    Symbol("IWM", "464287655", "ISHARES RUSSELL 2000 ETF", "Equity", 218.50),
    Symbol("VEA", "921943858", "VANGUARD DEVELOPED MKTS ETF", "Equity", 50.31),
    Symbol("VWO", "922042858", "VANGUARD EMERGING MKTS ETF", "Equity", 45.66),
    # Fixed Income ETFs
    Symbol("BND", "921937835", "VANGUARD TOTAL BOND MKT ETF", "FixedIncome", 73.45),
    Symbol("AGG", "464287226", "ISHARES CORE US AGG BOND ETF", "FixedIncome", 99.10),
    Symbol("TLT", "464287432", "ISHARES 20+ YR TREASURY ETF", "FixedIncome", 92.50),
    Symbol("LQD", "464287242", "ISHARES INVESTMENT GRADE CORP ETF", "FixedIncome", 109.22),
    Symbol("MUB", "464288513", "ISHARES NATL MUNI BOND ETF", "FixedIncome", 108.05),
    Symbol("VCIT", "92206C771", "VANGUARD INTERMEDIATE-TERM CORP BOND ETF", "FixedIncome", 81.41),
    Symbol("VGIT", "92206C870", "VANGUARD INTERMEDIATE-TERM TREASURY ETF", "FixedIncome", 59.20),
    # Cash equivalents (money market)
    Symbol("SPRXX", "31607A208", "FIDELITY MONEY MARKET FUND", "Cash", 1.00),
    Symbol("VMFXX", "922906300", "VANGUARD FEDERAL MONEY MKT FUND", "Cash", 1.00),
    Symbol("FZDXX", "316175504", "FIDELITY MONEY MARKET FUND PREMIUM", "Cash", 1.00),
    # Alternatives
    Symbol("GLD", "78463V107", "SPDR GOLD SHARES", "Alternative", 215.30),
    Symbol("VNQ", "922908553", "VANGUARD REAL ESTATE ETF", "Alternative", 92.18),
]


@dataclass(frozen=True)
class AllocationModel:
    name: AllocationName
    equity_pct: float
    fixed_income_pct: float
    cash_pct: float
    expected_return_annual: float  # mu
    volatility_annual: float = 0.12  # sigma — fixed per spec "σ ≈ 12% annualized"


ALLOCATION_MODELS: dict[AllocationName, AllocationModel] = {
    "Aggressive": AllocationModel(
        name="Aggressive",
        equity_pct=0.85,
        fixed_income_pct=0.10,
        cash_pct=0.05,
        expected_return_annual=0.085,
    ),
    "Balanced": AllocationModel(
        name="Balanced",
        equity_pct=0.60,
        fixed_income_pct=0.35,
        cash_pct=0.05,
        expected_return_annual=0.060,
    ),
    "Conservative": AllocationModel(
        name="Conservative",
        equity_pct=0.30,
        fixed_income_pct=0.60,
        cash_pct=0.10,
        expected_return_annual=0.040,
    ),
}


def symbols_by_asset_class(asset_class: AssetClass) -> list[Symbol]:
    return [s for s in SYMBOL_UNIVERSE if s.asset_class == asset_class]


def gbm_walk_backwards(
    end_value: float,
    days: int,
    mu_annual: float,
    sigma_annual: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Generate ``days`` values ending at ``end_value`` via reverse GBM.

    Returns a numpy array in chronological order (oldest first, ``end_value`` last).
    """
    if days <= 1:
        return np.array([end_value], dtype=float)
    dt = 1.0 / TRADING_DAYS_PER_YEAR
    drift = (mu_annual - 0.5 * sigma_annual**2) * dt
    vol = sigma_annual * np.sqrt(dt)
    z = rng.standard_normal(days - 1)
    log_returns = drift + vol * z  # forward direction
    # Backward cumulative log-returns from end_value.
    cum_back = np.cumsum(log_returns[::-1])
    values = np.empty(days, dtype=float)
    values[-1] = end_value
    values[:-1] = end_value / np.exp(cum_back[::-1])
    return values
