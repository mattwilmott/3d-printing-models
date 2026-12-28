#!/usr/bin/env python3
"""Fetch optional CC0 PBR texture sets and HDRIs from Poly Haven / ambientCG.

The pipeline works fully offline from vendored assets under `renders/assets/`.
This script documents and automates how those vendored assets are sourced and
lets you add more families later. It is idempotent: existing files with matching
checksums are skipped, and manifests/CREDITS.md are regenerated deterministically.

CC0 only: every source entry in `CATALOG` must declare `license: CC0-1.0`.
Network is only used when the script runs; renders never download anything.

Usage:
    python3 renders/scripts/fetch_pbr_assets.py [--only NAME[,NAME...]] [--kind pbr|hdri|all]
        [--force] [--dry-run] [--verify] [--timeout SECONDS] [--assets-root DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None  # type: ignore[assignment]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ASSETS_ROOT = REPO_ROOT / "renders" / "assets"
USER_AGENT = "loosepin-3d-printing-models-fetch-pbr/1.0 (+local render pipeline tool)"


@dataclass(frozen=True)
class CatalogEntry:
    key: str
    kind: str  # "pbr" | "hdri"
    source: str  # "Poly Haven" | "ambientCG"
    asset_id: str
    label: str
    description: str
    license: str = "CC0-1.0"
    resolution: str = "1k"
    tintable: bool = True
    scale_hint: float = 1.0
    authors: tuple[str, ...] = field(default_factory=tuple)
    filename: str | None = None
    category: str = ""
    maps: tuple[str, ...] = ("albedo", "normal", "roughness", "ao")


# New families/HDRIs added beyond the original 18 Poly Haven families.
# Existing families are left untouched so their checksums stay stable.
CATALOG: tuple[CatalogEntry, ...] = (
    CatalogEntry(
        key="brushed_metal",
        kind="pbr",
        source="ambientCG",
        asset_id="Metal009",
        label="Brushed steel",
        description="brushed silver steel with fine scratches (server chassis, racks, tools)",
        maps=("albedo", "normal", "roughness", "metal"),
        scale_hint=1.0,
        tintable=False,
    ),
    CatalogEntry(
        key="painted_metal_powder",
        kind="pbr",
        source="ambientCG",
        asset_id="Metal027",
        label="Powder-coated black metal",
        description="black powder-coated painted steel (rack rails, desk frames, printer gantry)",
        maps=("albedo", "normal", "roughness", "metal"),
        scale_hint=1.0,
        tintable=True,
    ),
    CatalogEntry(
        key="dark_wood",
        kind="pbr",
        source="Poly Haven",
        asset_id="dark_wood",
        label="Dark stained wood",
        description="dark stained timber (furniture, homelab shelving, desk tops)",
        authors=("Dario Barresi", "Dimitrios Savva", "Rico Cilliers"),
        scale_hint=1.0,
        tintable=True,
    ),
    CatalogEntry(
        key="white_plaster",
        kind="pbr",
        source="Poly Haven",
        asset_id="white_plaster_02",
        label="White painted plaster",
        description="clean white interior plaster wall (Australian lounge rooms and studies)",
        authors=("Dimitrios Savva", "Rico Cilliers"),
        scale_hint=1.0,
        tintable=False,
    ),
    CatalogEntry(
        key="woven_fabric",
        kind="pbr",
        source="ambientCG",
        asset_id="Fabric061",
        label="Woven upholstery fabric",
        description="rough woven fabric (curtains, couches, soft props)",
        maps=("albedo", "normal", "roughness", "ao"),
        scale_hint=2.0,
        tintable=True,
    ),
    CatalogEntry(
        key="office_carpet",
        kind="pbr",
        source="ambientCG",
        asset_id="Carpet012",
        label="Office carpet",
        description="dark blue commercial loop carpet (study, home office, bedroom)",
        maps=("albedo", "normal", "roughness", "ao"),
        scale_hint=2.0,
        tintable=False,
    ),
    CatalogEntry(
        key="garage_floor",
        kind="pbr",
        source="Poly Haven",
        asset_id="garage_floor",
        label="Garage floor",
        description="sealed concrete garage floor (garage, driveway undercover)",
        authors=("Dimitrios Savva", "Rico Cilliers"),
        scale_hint=1.0,
        tintable=False,
    ),
    CatalogEntry(
        key="laminate_floor",
        kind="pbr",
        source="Poly Haven",
        asset_id="laminate_floor",
        label="Timber laminate floor",
        description="light timber laminate flooring (lounge, office, bedroom)",
        authors=("Dario Barresi", "Dimitrios Savva"),
        scale_hint=1.0,
        tintable=False,
    ),
    CatalogEntry(
        key="server_room",
        kind="hdri",
        source="Poly Haven",
        asset_id="small_empty_room_2",
        label="Small Empty Room 2",
        description="dim interior with artificial light (homelab rack and server room reflections)",
        resolution="2k",
        filename="server_room.hdr",
        category="interior",
        authors=("Sergej Majboroda",),
        maps=(),
    ),
    CatalogEntry(
        key="workshop",
        kind="hdri",
        source="Poly Haven",
        asset_id="skylit_garage",
        label="Skylit Garage",
        description="skylit Australian-style garage interior (garage and workshop reflections)",
        resolution="2k",
        filename="workshop.hdr",
        category="interior",
        authors=("Sergej Majboroda",),
        maps=(),
    ),
    CatalogEntry(
        key="clear_day_outdoor",
        kind="hdri",
        source="Poly Haven",
        asset_id="kloofendal_43d_clear_puresky",
        label="Kloofendal 43d Clear (Pure Sky)",
        description="clear midday blue sky (Australian summer outdoor scenes)",
        resolution="2k",
        filename="clear_day_outdoor.hdr",
        category="outdoor_clear",
        authors=("Jarod Guest", "Sergej Majboroda"),
        maps=(),
    ),
)

# Poly Haven map names -> our canonical map key.
_PH_MAP_KEYS: dict[str, str] = {
    "Diffuse": "albedo",
    "nor_gl": "normal",
    "Rough": "roughness",
    "AO": "ao",
    "Metal": "metal",
}
# ambientCG file suffixes -> our canonical map key.
_ACG_MAP_KEYS: dict[str, str] = {
    "_Color": "albedo",
    "_NormalGL": "normal",
    "_Roughness": "roughness",
    "_AmbientOcclusion": "ao",
    "_Metalness": "metal",
}


class FetchError(RuntimeError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _http_get(url: str, *, timeout: float = 120.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https hosts
            return response.read()
    except (urllib.error.URLError, TimeoutError) as exc:
        raise FetchError(f"GET {url} failed: {exc}") from exc


def _http_json(url: str, *, timeout: float = 60.0) -> Any:
    return json.loads(_http_get(url, timeout=timeout).decode("utf-8"))


def _entry_files(entry: CatalogEntry, *, timeout: float) -> tuple[dict[str, bytes], dict[str, Any]]:
    """Return ({map_key|"file": bytes}, metadata) for a catalog entry."""
    if entry.license != "CC0-1.0":
        raise FetchError(f"{entry.key}: refusing non-CC0 license {entry.license!r}")
    if entry.source == "Poly Haven":
        return _fetch_polyhaven(entry, timeout=timeout)
    if entry.source == "ambientCG":
        return _fetch_ambientcg(entry, timeout=timeout)
    raise FetchError(f"{entry.key}: unknown source {entry.source!r}")


def _fetch_polyhaven(entry: CatalogEntry, *, timeout: float) -> tuple[dict[str, bytes], dict[str, Any]]:
    info = _http_json(f"https://api.polyhaven.com/info/{entry.asset_id}", timeout=timeout)
    authors = tuple(info.get("authors") or entry.authors or ())
    files = _http_json(f"https://api.polyhaven.com/files/{entry.asset_id}", timeout=timeout)
    out: dict[str, bytes] = {}
    if entry.kind == "hdri":
        resolution = entry.resolution or "2k"
        node = files.get("hdri", {}).get(resolution, {}).get("hdr")
        if not node or not node.get("url"):
            raise FetchError(f"{entry.key}: no {resolution} hdr in Poly Haven file listing")
        out["file"] = _http_get(node["url"], timeout=timeout)
    else:
        resolution = entry.resolution or "1k"
        wanted = set(entry.maps) | {"albedo"}
        for ph_key, map_key in _PH_MAP_KEYS.items():
            if map_key not in wanted:
                continue
            node = files.get(ph_key, {}).get(resolution, {}).get("jpg")
            if not node or not node.get("url"):
                continue
            out[map_key] = _http_get(node["url"], timeout=timeout)
        if "albedo" not in out:
            raise FetchError(f"{entry.key}: Poly Haven listing had no {resolution} JPG albedo")
    metadata = {
        "authors": list(authors),
        "source_url": f"https://polyhaven.com/a/{entry.asset_id}",
        "name": info.get("name") or entry.label,
    }
    return out, metadata


def _fetch_ambientcg(entry: CatalogEntry, *, timeout: float) -> tuple[dict[str, bytes], dict[str, Any]]:
    resolution = (entry.resolution or "1k").upper()
    download_url = f"https://ambientcg.com/get?file={entry.asset_id}_{resolution}-JPG.zip"
    archive = _http_get(download_url, timeout=timeout)
    out: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        for name in zf.namelist():
            if not name.lower().endswith(".jpg"):
                continue
            stem = Path(name).stem
            for suffix, map_key in _ACG_MAP_KEYS.items():
                if stem.endswith(suffix) and map_key in set(entry.maps) | {"albedo"}:
                    out[map_key] = zf.read(name)
                    break
    if "albedo" not in out:
        raise FetchError(f"{entry.key}: ambientCG archive had no Color map")
    out.pop("displacement", None)
    metadata = {
        "authors": list(entry.authors) or ["ambientCG"],
        "source_url": f"https://ambientcg.com/view?id={entry.asset_id}",
        "name": entry.label,
    }
    return out, metadata


def _mean_luminance(data: bytes) -> float | None:
    try:
        from PIL import Image  # type: ignore

        image = Image.open(io.BytesIO(data)).convert("L")
        image.thumbnail((128, 128))
        pixels = list(image.getdata())
        if not pixels:
            return None
        return round(sum(pixels) / (len(pixels) * 255.0), 3)
    except Exception:
        return None


def _luminance_std(data: bytes) -> float | None:
    try:
        from PIL import Image  # type: ignore

        image = Image.open(io.BytesIO(data)).convert("L")
        image.thumbnail((128, 128))
        pixels = [p / 255.0 for p in image.getdata()]
        if not pixels:
            return None
        mean = sum(pixels) / len(pixels)
        variance = sum((p - mean) ** 2 for p in pixels) / len(pixels)
        return round(variance ** 0.5, 3)
    except Exception:
        return None


def _write_if_changed(path: Path, data: bytes, *, force: bool) -> bool:
    if path.is_file() and not force:
        if path.stat().st_size == len(data) and sha256_file(path) == sha256_bytes(data):
            return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def _load_manifest(path: Path) -> dict[str, Any]:
    if yaml is None:
        raise FetchError("PyYAML is required")
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _pbr_manifest_text(manifest: dict[str, Any]) -> str:
    if yaml is None:
        raise FetchError("PyYAML is required")
    return yaml.safe_dump(manifest, sort_keys=False, width=110)


def _credits_pbr_rows(manifest: dict[str, Any]) -> list[str]:
    rows = []
    for key in sorted(manifest.get("families") or {}):
        fam = manifest["families"][key]
        maps = ", ".join(sorted(fam.get("maps") or {}))
        rows.append(
            f"| `{key}` | [{fam.get('source_asset', key)}]({fam.get('source_url', '')}) | "
            f"{', '.join(fam.get('authors') or [])} | {fam.get('license', 'CC0-1.0')} | {maps} |"
        )
    return rows


def _credits_hdri_rows(manifest: dict[str, Any]) -> list[str]:
    rows = []
    for key in sorted(manifest.get("hdris") or {}):
        hdri = manifest["hdris"][key]
        rows.append(
            f"| `{key}` | [{hdri.get('source_asset', key)}]({hdri.get('source_url', '')}) | "
            f"{', '.join(hdri.get('authors') or [])} | {hdri.get('license', 'CC0-1.0')} | {hdri.get('resolution', '')} |"
        )
    return rows


def _update_credits(assets_root: Path, pbr_manifest: dict[str, Any] | None, hdri_manifest: dict[str, Any] | None) -> None:
    credits = assets_root / "CREDITS.md"
    if not credits.is_file():
        return
    text = credits.read_text(encoding="utf-8")
    if pbr_manifest is not None:
        rows = "\n".join(_credits_pbr_rows(pbr_manifest))
        start = text.find("## PBR texture sets")
        end = text.find("## HDRIs")
        if start != -1 and end != -1:
            head = text[:start]
            tail = text[end:]
            block = (
                "## PBR texture sets (`renders/assets/pbr/`)\n\n"
                "| Family | Source asset | Author(s) | License | Maps |\n"
                "|---|---|---|---|---|\n"
                f"{rows}\n\n"
            )
            text = head + block + tail
    if hdri_manifest is not None:
        rows = "\n".join(_credits_hdri_rows(hdri_manifest))
        start = text.find("## HDRIs")
        end = text.find("## Adding or replacing assets")
        if start != -1 and end != -1:
            head = text[:start]
            tail = text[end:]
            block = (
                "## HDRIs (`renders/assets/hdri/`)\n\n"
                "| Key | Source asset | Author(s) | License | Resolution |\n"
                "|---|---|---|---|---|\n"
                f"{rows}\n\n"
            )
            text = head + block + tail
    credits.write_text(text, encoding="utf-8")


def fetch_entry(
    entry: CatalogEntry,
    *,
    assets_root: Path,
    force: bool = False,
    dry_run: bool = False,
    timeout: float = 120.0,
    fetched_on: str | None = None,
) -> dict[str, Any]:
    """Fetch one catalog entry. Returns a report dict (never writes in dry_run)."""
    root = assets_root
    report: dict[str, Any] = {"key": entry.key, "kind": entry.kind, "source": entry.source, "asset_id": entry.asset_id}
    if dry_run:
        report.update({"ok": True, "dry_run": True})
        return report
    files, metadata = _entry_files(entry, timeout=timeout)
    fetched_on = fetched_on or date.today().isoformat()
    if entry.kind == "hdri":
        hdri_root = root / "hdri"
        filename = entry.filename or f"{entry.key}.hdr"
        data = files["file"]
        changed = _write_if_changed(hdri_root / filename, data, force=force)
        hdri_manifest = _load_manifest(hdri_root / "manifest.yaml")
        hdris = hdri_manifest.setdefault("hdris", {})
        hdris[entry.key] = {
            "name": metadata.get("name") or entry.label,
            "category": entry.category,
            "file": filename,
            "source": entry.source,
            "source_asset": entry.asset_id,
            "source_url": metadata["source_url"],
            "license": entry.license,
            "authors": metadata["authors"],
            "resolution": entry.resolution,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "fetched": fetched_on,
        }
        hdri_manifest.setdefault("version", 1)
        hdri_manifest.setdefault("assets_root", "renders/assets")
        hdri_manifest.setdefault("defaults", {"tier": "final"})
        ordered = {k: hdri_manifest[k] for k in ("version", "assets_root", "defaults") if k in hdri_manifest}
        ordered["hdris"] = {k: hdris[k] for k in sorted(hdris)}
        (hdri_root / "manifest.yaml").write_text(_pbr_manifest_text(ordered), encoding="utf-8")
        report.update({"ok": True, "file": str(hdri_root / filename), "bytes": len(data), "changed": changed})
        return report

    pbr_root = root / "pbr"
    fam_dir = pbr_root / entry.key
    maps: dict[str, dict[str, Any]] = {}
    changed_any = False
    for map_key in sorted(files):
        data = files[map_key]
        filename = f"{map_key}.jpg"
        changed_any = _write_if_changed(fam_dir / filename, data, force=force) or changed_any
        maps[map_key] = {"file": filename, "bytes": len(data), "sha256": sha256_bytes(data)}
    pbr_manifest = _load_manifest(pbr_root / "manifest.yaml")
    families = pbr_manifest.setdefault("families", {})
    family_entry: dict[str, Any] = {
        "label": entry.label,
        "description": entry.description,
        "source": entry.source,
        "source_asset": entry.asset_id,
        "source_url": metadata["source_url"],
        "license": entry.license,
        "authors": metadata["authors"],
        "resolution": entry.resolution,
        "tintable": entry.tintable,
        "scale_hint": entry.scale_hint,
        "maps": maps,
    }
    if "albedo" in files:
        mean = _mean_luminance(files["albedo"])
        std = _luminance_std(files["albedo"])
        if mean is not None:
            family_entry["mean_luminance"] = mean
        if std is not None:
            family_entry["luminance_std"] = std
    family_entry["fetched"] = fetched_on
    families[entry.key] = family_entry
    ordered = {
        "version": pbr_manifest.get("version", 1),
        "defaults": pbr_manifest.get("defaults", {"projection": "box", "resolution": "1k"}),
        "families": {k: families[k] for k in sorted(families)},
    }
    (pbr_root / "manifest.yaml").write_text(_pbr_manifest_text(ordered), encoding="utf-8")
    report.update({"ok": True, "dir": str(fam_dir), "maps": sorted(maps), "changed": changed_any})
    return report


def verify_assets(assets_root: Path) -> dict[str, Any]:
    """Verify manifest entries exist with matching sizes and sha256 checksums."""
    errors: list[str] = []
    checked = 0
    for kind, manifest_rel, container, base in (
        ("pbr", "pbr/manifest.yaml", "families", assets_root / "pbr"),
        ("hdri", "hdri/manifest.yaml", "hdris", assets_root / "hdri"),
    ):
        path = assets_root / manifest_rel
        if not path.is_file():
            errors.append(f"{kind} manifest missing: {path}")
            continue
        manifest = _load_manifest(path)
        entries = manifest.get(container) or {}
        for key, entry in sorted(entries.items()):
            if kind == "pbr":
                for map_key, info in sorted((entry.get("maps") or {}).items()):
                    file_path = base / key / info["file"]
                    checked += 1
                    if not file_path.is_file():
                        errors.append(f"{kind} {key}/{map_key}: missing {file_path}")
                        continue
                    if info.get("bytes") and file_path.stat().st_size != int(info["bytes"]):
                        errors.append(f"{kind} {key}/{map_key}: size mismatch")
                    if info.get("sha256") and sha256_file(file_path) != info["sha256"]:
                        errors.append(f"{kind} {key}/{map_key}: sha256 mismatch")
            else:
                file_path = base / entry["file"]
                checked += 1
                if not file_path.is_file():
                    errors.append(f"{kind} {key}: missing {file_path}")
                    continue
                if entry.get("bytes") and file_path.stat().st_size != int(entry["bytes"]):
                    errors.append(f"{kind} {key}: size mismatch")
                if entry.get("sha256") and sha256_file(file_path) != entry["sha256"]:
                    errors.append(f"{kind} {key}: sha256 mismatch")
    return {"ok": not errors, "checked": checked, "errors": errors}


def fetch_all(
    *,
    assets_root: Path = DEFAULT_ASSETS_ROOT,
    only: set[str] | None = None,
    kind: str = "all",
    force: bool = False,
    dry_run: bool = False,
    timeout: float = 120.0,
) -> dict[str, Any]:
    entries = [
        entry
        for entry in CATALOG
        if (kind == "all" or entry.kind == kind) and (not only or entry.key in only)
    ]
    reports: list[dict[str, Any]] = []
    errors: list[str] = []
    for entry in entries:
        try:
            reports.append(
                fetch_entry(entry, assets_root=assets_root, force=force, dry_run=dry_run, timeout=timeout)
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{entry.key}: {exc}")
    if not dry_run and not errors:
        if any(entry.kind == "pbr" for entry in entries):
            _update_credits(assets_root, _load_manifest(assets_root / "pbr" / "manifest.yaml"), None)
        if any(entry.kind == "hdri" for entry in entries):
            _update_credits(assets_root, None, _load_manifest(assets_root / "hdri" / "manifest.yaml"))
    return {"ok": not errors, "dry_run": dry_run, "entries": reports, "errors": errors}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch optional CC0 PBR textures and HDRIs (idempotent).")
    parser.add_argument("--only", default="", help="comma-separated catalog keys to fetch")
    parser.add_argument("--kind", choices=("pbr", "hdri", "all"), default="all")
    parser.add_argument("--force", action="store_true", help="re-download even if local files already match")
    parser.add_argument("--dry-run", action="store_true", help="list what would be fetched")
    parser.add_argument("--verify", action="store_true", help="only verify vendored asset checksums")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--assets-root", default=str(DEFAULT_ASSETS_ROOT))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    assets_root = Path(args.assets_root).resolve()
    if args.verify:
        result = verify_assets(assets_root)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"checked {result['checked']} file(s); {'OK' if result['ok'] else 'FAILED'}")
            for err in result["errors"]:
                print(f"error: {err}", file=sys.stderr)
        return 0 if result["ok"] else 1

    only = {part.strip() for part in args.only.split(",") if part.strip()} or None
    result = fetch_all(
        assets_root=assets_root,
        only=only,
        kind=args.kind,
        force=args.force,
        dry_run=args.dry_run,
        timeout=args.timeout,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for report in result["entries"]:
            state = "would fetch" if report.get("dry_run") else ("updated" if report.get("changed") else "up to date")
            print(f"{report['key']} ({report['kind']}, {report['source']}): {state}")
        for err in result["errors"]:
            print(f"error: {err}", file=sys.stderr)
        print("OK" if result["ok"] else f"FAILED ({len(result['errors'])} error(s))")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
