"""Generate SYNTHETIC API responses for tests and the offline demo.

The numbers are plausible-looking but invented (seeded random), shaped exactly
like the real Ember v1 and EIA v2 responses. Do not use them for analysis.
One real data point is included on purpose: WTI settled at -36.98 $/bbl on
2020-04-20, which is a great test that range checks don't reject valid data.

    python scripts/make_fixtures.py   # rewrites tests/fixtures/*.json
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
rng = random.Random(42)

NAMES = {"IDN": "Indonesia", "SGP": "Singapore", "MYS": "Malaysia",
         "THA": "Thailand", "VNM": "Viet Nam", "PHL": "Philippines"}
BASE_TWH_2019 = {"IDN": 300, "SGP": 53, "MYS": 175, "THA": 190, "VNM": 230, "PHL": 105}
MIX = {  # share of generation, sums to 100
    "IDN": {"Coal": 61, "Gas": 17, "Other fossil": 3, "Hydro": 8, "Other renewables": 6,
            "Bioenergy": 4, "Solar": 0.6, "Wind": 0.4},
    "SGP": {"Gas": 94, "Other fossil": 1.5, "Solar": 2.5, "Bioenergy": 2},
    "MYS": {"Coal": 43, "Gas": 39, "Hydro": 15, "Solar": 2, "Bioenergy": 1},
    "THA": {"Gas": 61, "Coal": 17, "Hydro": 3, "Bioenergy": 11, "Solar": 5, "Wind": 2, "Other fossil": 1},
    "VNM": {"Coal": 46, "Hydro": 30, "Gas": 8, "Solar": 11, "Wind": 4, "Bioenergy": 0.5, "Other fossil": 0.5},
    "PHL": {"Coal": 61, "Gas": 15, "Hydro": 8, "Other renewables": 9, "Solar": 3, "Wind": 1,
            "Bioenergy": 1, "Other fossil": 2},
}
FOSSIL = {"Coal", "Gas", "Other fossil"}
EF = {"Coal": 1000, "Gas": 450, "Other fossil": 750, "Bioenergy": 230}  # gCO2/kWh, others ~20
MONTHLY_COUNTRIES = ["SGP", "THA", "PHL"]  # Ember has no monthly series for some markets (e.g. IDN)


def stats(n: int) -> dict:
    return {"timestamp": "2026-11-30T00:00:00Z", "response_time_in_seconds": 0.1,
            "rate_limit": "n/a", "number_of_records": n, "query_parameters_used": {},
            "available_metrics": [], "query_value_range": "", "query_all_dates_value_range": ""}


def drift_mix(mix: dict[str, float], t: int) -> dict[str, float]:
    """Each year: solar/wind grow a little, coal/gas give way. Renormalised to 100."""
    m = {k: v * (1 + (0.25 if k in {"Solar", "Wind"} else -0.01 if k in {"Coal"} else 0.0)) ** t
         * rng.uniform(0.97, 1.03) for k, v in mix.items()}
    total = sum(m.values())
    return {k: v * 100 / total for k, v in m.items()}


def gen_rows(code: str, date_str: str, total_twh: float, mix: dict[str, float]) -> list[dict]:
    rows, fossil, clean = [], 0.0, 0.0
    for series, share in mix.items():
        twh = total_twh * share / 100
        fossil += twh if series in FOSSIL else 0
        clean += twh if series not in FOSSIL else 0
        rows.append({"entity": NAMES[code], "entity_code": code, "is_aggregate_entity": False,
                     "date": date_str, "series": series, "is_aggregate_series": False,
                     "generation_twh": round(twh, 3), "share_of_generation_pct": round(share, 2)})
    for series, twh in [("Fossil", fossil), ("Clean", clean), ("Total generation", total_twh)]:
        rows.append({"entity": NAMES[code], "entity_code": code, "is_aggregate_entity": False,
                     "date": date_str, "series": series, "is_aggregate_series": True,
                     "generation_twh": round(twh, 3),
                     "share_of_generation_pct": round(100 * twh / total_twh, 2)})
    # like the real API: Net imports (negative for exporters, flagged non-aggregate) and Demand (> 100 %)
    net = total_twh * rng.uniform(-0.03, 0.08)
    for series, twh, agg in [("Net imports", net, False), ("Demand", total_twh + net, True)]:
        rows.append({"entity": NAMES[code], "entity_code": code, "is_aggregate_entity": False,
                     "date": date_str, "series": series, "is_aggregate_series": agg,
                     "generation_twh": round(twh, 3),
                     "share_of_generation_pct": round(100 * twh / total_twh, 2)})
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    yearly, carbon, monthly = [], [], []
    for code in NAMES:
        total = BASE_TWH_2019[code]
        for t, year in enumerate(range(2019, 2026)):
            growth = 0.97 if year == 2020 else rng.uniform(1.02, 1.06)
            total = total * growth
            mix = drift_mix(MIX[code], t)
            yearly += gen_rows(code, str(year), total, mix)
            intensity = sum(share * EF.get(s, 20) for s, share in mix.items()) / 100
            carbon.append({"entity": NAMES[code], "entity_code": code, "is_aggregate_entity": False,
                           "date": str(year), "emissions_intensity_gco2_per_kwh": round(intensity, 1)})
            if code in MONTHLY_COUNTRIES and year >= 2024:
                for month in range(1, 13 if year == 2024 else 11):
                    season = 1 + 0.06 * (1 if month in (4, 5, 6) else -0.5)
                    monthly += gen_rows(code, f"{year}-{month:02d}-01", total / 12 * season, mix)

    eia, d = [], date(2025, 6, 2)
    level = {"RBRTE": 66.0, "RWTC": 62.5, "RNGWHHD": 3.2}
    meta = {
        "RBRTE": ("EPCBRENT", "UK Brent Crude Oil", "PF4", "Spot Price FOB",
                  "Europe Brent Spot Price FOB (Dollars per Barrel)", "$/BBL", "NA"),
        "RWTC": ("EPCWTI", "WTI Crude Oil", "PF4", "Spot Price FOB",
                 "Cushing, OK WTI Spot Price FOB (Dollars per Barrel)", "$/BBL", "YCUOK"),
        "RNGWHHD": ("EPG0", "Natural Gas", "PS0", "Spot Price",
                    "Henry Hub Natural Gas Spot Price (Dollars per Million Btu)", "$/MMBTU", "RGC"),
    }

    def eia_row(series: str, day: str, value: float) -> dict:
        prod, prod_name, proc, proc_name, desc, units, area = meta[series]
        return {"period": day, "duoarea": area, "area-name": "NA", "product": prod,
                "product-name": prod_name, "process": proc, "process-name": proc_name,
                "series": series, "series-description": desc, "value": value, "units": units}

    while d <= date(2025, 11, 28):
        if d.weekday() < 5:
            for s in level:
                vol = 0.012 if s != "RNGWHHD" else 0.03
                level[s] *= 1 + rng.gauss(0, vol)
                eia.append(eia_row(s, d.isoformat(), round(level[s], 2)))
        d += timedelta(days=1)
    eia.append(eia_row("RWTC", "2020-04-20", -36.98))  # real, famous, valid

    (OUT / "ember_generation_yearly.json").write_text(json.dumps({"stats": stats(len(yearly)), "data": yearly}, indent=1))
    (OUT / "ember_generation_monthly.json").write_text(json.dumps({"stats": stats(len(monthly)), "data": monthly}, indent=1))
    (OUT / "ember_carbon_intensity_yearly.json").write_text(json.dumps({"stats": stats(len(carbon)), "data": carbon}, indent=1))
    (OUT / "eia_spot_prices.json").write_text(json.dumps({"response": {"total": str(len(eia)), "data": eia}}, indent=1))
    print(f"yearly={len(yearly)} monthly={len(monthly)} carbon={len(carbon)} eia={len(eia)} -> {OUT}")


if __name__ == "__main__":
    main()
