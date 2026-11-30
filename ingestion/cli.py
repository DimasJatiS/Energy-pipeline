"""Extract step: pull Ember + EIA data and land it, untouched, in raw storage.

    python -m ingestion.cli                        # incremental, all sources
    python -m ingestion.cli --source eia --mode backfill
    python -m ingestion.cli --source ember --start 2018

Exit code is 1 if any request failed (so the scheduler alerts), but every
successful batch is still written: one bad country never blocks the rest.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, timedelta

from ingestion.http import SourceError, build_session
from ingestion.settings import Settings, load_settings
from ingestion.sources import eia, ember
from ingestion.storage import Storage, get_storage
from ingestion.writer import RunManifest, new_run_id, utc_now_str, write_batch

log = logging.getLogger("ingestion")


# --- extraction windows -------------------------------------------------------

def months_back(today: date, n: int) -> str:
    y, m = divmod((today.year * 12 + today.month - 1) - n, 12)
    return f"{y:04d}-{m + 1:02d}"


def ember_start(dataset: dict, mode: str, today: date, override: str | None = None) -> str:
    if override:
        return override
    if mode == "backfill":
        return str(dataset["backfill_start"])
    if dataset["grain"] == "yearly":
        return str(today.year - int(dataset["lookback"]))
    return months_back(today, int(dataset["lookback"]))


def eia_start(cfg: dict, mode: str, today: date, override: str | None = None) -> str:
    if override:
        return override
    if mode == "backfill":
        return str(cfg["backfill_start"])
    return (today - timedelta(days=int(cfg["lookback_days"]))).isoformat()


# --- runners ------------------------------------------------------------------

def run_ember(settings: Settings, storage: Storage, manifest: RunManifest, session,
              mode: str, today: date, start_override: str | None) -> None:
    cfg = settings.config["ember"]
    if not settings.ember_api_key:
        manifest.errors.append({"task": "ember", "error": "EMBER_API_KEY is not set"})
        return
    for ds in cfg["datasets"]:
        start = ember_start(ds, mode, today, start_override)
        for country in settings.countries:
            task = f"ember/{ds['name']}/{country}"
            try:
                records = ember.fetch(
                    session, base_url=cfg["base_url"], endpoint=ds["endpoint"],
                    entity_code=country, start_date=start, api_key=settings.ember_api_key,
                    timeout=settings.http_timeout,
                )
                write_batch(storage, manifest, source="ember", dataset=ds["name"],
                            partition=country, records=records)
            except SourceError as exc:
                log.error("FAILED %s: %s", task, exc)
                manifest.errors.append({"task": task, "error": str(exc)})


def run_eia(settings: Settings, storage: Storage, manifest: RunManifest, session,
            mode: str, today: date, start_override: str | None) -> None:
    cfg = settings.config["eia"]
    if not settings.eia_api_key:
        manifest.errors.append({"task": "eia", "error": "EIA_API_KEY is not set"})
        return
    start = eia_start(cfg, mode, today, start_override)
    for s in cfg["series"]:
        task = f"eia/{cfg['dataset']}/{s['series']}"
        try:
            records = eia.fetch(
                session, base_url=cfg["base_url"], route=s["route"], series=s["series"],
                start=start, api_key=settings.eia_api_key,
                page_size=int(cfg.get("page_size", 5000)), timeout=settings.http_timeout,
            )
            write_batch(storage, manifest, source="eia", dataset=cfg["dataset"],
                        partition=s["series"], records=records)
        except SourceError as exc:
            log.error("FAILED %s: %s", task, exc)
            manifest.errors.append({"task": task, "error": str(exc)})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", choices=["all", "ember", "eia"], default="all")
    parser.add_argument("--mode", choices=["incremental", "backfill"], default="incremental")
    parser.add_argument("--start", help="override start (YYYY, YYYY-MM or YYYY-MM-DD)")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)

    logging.basicConfig(level=args.log_level.upper(),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")

    settings = load_settings()
    storage = get_storage(settings)
    manifest = RunManifest(run_id=new_run_id(), started_at_utc=utc_now_str(),
                           mode=args.mode, storage_root=storage.uri_root)
    session = build_session()
    today = date.today()

    log.info("run_id=%s mode=%s storage=%s", manifest.run_id, args.mode, storage.uri_root)
    if args.source in ("all", "ember"):
        run_ember(settings, storage, manifest, session, args.mode, today, args.start)
    if args.source in ("all", "eia"):
        run_eia(settings, storage, manifest, session, args.mode, today, args.start)

    manifest.finished_at_utc = utc_now_str()
    storage.write_text(f"_manifests/{manifest.run_id}.json", manifest.to_json())

    rows = sum(f["rows"] for f in manifest.files)
    log.info("done run_id=%s files=%d rows=%d empty=%d errors=%d",
             manifest.run_id, len(manifest.files), rows, len(manifest.empty), len(manifest.errors))
    for task in manifest.empty:
        log.warning("no data returned for %s (source may not cover it at this grain)", task)
    return 0 if manifest.ok else 1


if __name__ == "__main__":
    sys.exit(main())
