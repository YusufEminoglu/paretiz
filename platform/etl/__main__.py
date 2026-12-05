"""CLI (run from platform/): py -3.13 -m etl {publish <run_dir> [--dry-run] | publish-all | verify | list}."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import publish


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="etl", description="PARETİZ nihai koşu yayımlama")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("publish", help="bir paretiz_core koşu klasörünü yayımla")
    p.add_argument("run_dir")
    p.add_argument("--dry-run", action="store_true")
    sub.add_parser("publish-all", help="06_analysis_outputs/final_runs altındaki tüm koşuları yayımla")
    sub.add_parser("verify", help="yayımlanmış her dosyayı manifeste karşı yeniden özetle")
    sub.add_parser("list", help="yayımlanmış koşuları listele")
    args = parser.parse_args(argv)

    if args.cmd == "publish":
        try:
            result = publish.publish_run(Path(args.run_dir), dry_run=args.dry_run)
        except publish.PublishError as exc:
            print(f"HATA: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.cmd == "publish-all":
        staging = publish.DEFAULT_STAGING
        dirs = sorted(p for p in staging.glob("*") if p.is_dir()) if staging.is_dir() else []
        failures = 0
        from engine.final_runs import CONTRACT_FILENAMES
        for run_dir in dirs:
            if not any((run_dir / name).is_file() for name in CONTRACT_FILENAMES):
                print(f"{'atlandı':>10}  {run_dir.name}: sonuç sözleşmesi yok (sürmekte olan koşu veya kıyaslama)")
                continue
            try:
                result = publish.publish_run(run_dir)
                print(f"{result['action']:>10}  {result['run_id']}")
            except publish.PublishError as exc:
                failures += 1
                print(f"{'HATA':>10}  {run_dir.name}: {exc}", file=sys.stderr)
        print(f"{len(dirs)} klasör, {failures} hata")
        return 1 if failures else 0
    if args.cmd == "verify":
        rows = publish.verify() + [{"run_id": "paper01", **row} for row in publish.verify_paper01()]
        bad = [row for row in rows if not row["ok"]]
        for row in bad:
            print(f"BOZUK  {row['run_id']}  {row['path']}")
        print(f"verify: {len(rows) - len(bad)} ok, {len(bad)} bozuk")
        return 1 if bad else 0
    manifest = publish.read_manifest(publish.published_dir())
    if not manifest["runs"]:
        print("Yayımlanmış nihai koşu yok.")
    for run_id, entry in manifest["runs"].items():
        print(f"{run_id}\t{entry['status']}\tready_claimed={entry['research_result_ready_claimed']}\t{entry['published_at']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
