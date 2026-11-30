"""Raw table contracts: the single source of truth shared by both loaders.

Raw tables are deliberately *untyped* (every column is text). Typing, casting
and de-duplication belong to dbt staging, where they are tested. That way a
surprise value like "NA" never breaks a load; it surfaces as a failed test.
"""

from __future__ import annotations

from dataclasses import dataclass

# (json_key_in_file, column_name_in_warehouse)
Column = tuple[str, str]

METADATA_COLUMNS: list[Column] = [("_run_id", "_run_id"), ("_ingested_at_utc", "_ingested_at_utc")]


@dataclass(frozen=True)
class RawTable:
    name: str
    prefix: str  # storage prefix, relative to the raw root
    columns: list[Column]

    @property
    def all_columns(self) -> list[Column]:
        return self.columns + METADATA_COLUMNS

    @property
    def column_names(self) -> list[str]:
        # _source_file is filled by the loader, not read from the JSON
        return [c for _, c in self.all_columns] + ["_source_file"]


_EMBER_GENERATION = [
    ("entity", "entity"),
    ("entity_code", "entity_code"),
    ("is_aggregate_entity", "is_aggregate_entity"),
    ("date", "period"),
    ("series", "series"),
    ("is_aggregate_series", "is_aggregate_series"),
    ("generation_twh", "generation_twh"),
    ("share_of_generation_pct", "share_of_generation_pct"),
]

_EMBER_CARBON = [
    ("entity", "entity"),
    ("entity_code", "entity_code"),
    ("is_aggregate_entity", "is_aggregate_entity"),
    ("date", "period"),
    ("emissions_intensity_gco2_per_kwh", "emissions_intensity_gco2_per_kwh"),
]

_EIA_PRICES = [
    ("period", "period"),
    ("duoarea", "duoarea"),
    ("area-name", "area_name"),
    ("product", "product"),
    ("product-name", "product_name"),
    ("process", "process"),
    ("process-name", "process_name"),
    ("series", "series"),
    ("series-description", "series_description"),
    ("value", "value"),
    ("units", "units"),
]

RAW_TABLES: dict[str, RawTable] = {
    t.name: t
    for t in [
        RawTable("ember_generation_yearly", "ember/generation_yearly/", _EMBER_GENERATION),
        RawTable("ember_generation_monthly", "ember/generation_monthly/", _EMBER_GENERATION),
        RawTable("ember_carbon_intensity_yearly", "ember/carbon_intensity_yearly/", _EMBER_CARBON),
        RawTable("eia_spot_prices_daily", "eia/spot_prices_daily/", _EIA_PRICES),
    ]
}


def as_text(value: object) -> str | None:
    """Normalise JSON scalars to text the same way in every warehouse."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
