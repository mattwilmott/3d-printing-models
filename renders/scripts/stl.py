"""Pure-Python STL parsing and measurement.

No bpy / numpy dependency so validation can run with the system Python.
STL coordinates are returned in the file's own units (the repository models
are in millimetres); the Blender import step applies the mm -> m scale.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path


class STLParseError(ValueError):
    """Raised when a file is not a readable binary or ASCII STL."""


@dataclass(frozen=True)
class MeshStats:
    file: str
    format: str
    triangles: int
    vertices: int
    bounds_min: tuple[float, float, float]
    bounds_max: tuple[float, float, float]
    surface_area: float
    volume: float

    @property
    def size(self) -> tuple[float, float, float]:
        return tuple(round(b - a, 4) for a, b in zip(self.bounds_min, self.bounds_max))  # type: ignore[return-value]

    @property
    def center(self) -> tuple[float, float, float]:
        return tuple(round((a + b) / 2.0, 4) for a, b in zip(self.bounds_min, self.bounds_max))  # type: ignore[return-value]

    @property
    def max_dimension(self) -> float:
        return max(self.size)

    def as_dict(self) -> dict:
        return {
            "file": self.file,
            "format": self.format,
            "triangles": self.triangles,
            "vertices": self.vertices,
            "bounds_min": list(self.bounds_min),
            "bounds_max": list(self.bounds_max),
            "size": list(self.size),
            "center": list(self.center),
            "surface_area": round(self.surface_area, 4),
            "volume": round(self.volume, 4),
        }


def _is_binary_stl(data: bytes) -> bool:
    if len(data) < 84:
        return False
    (count,) = struct.unpack_from("<I", data, 80)
    expected = 84 + count * 50
    if expected == len(data):
        return True
    # Some exporters pad trailing bytes; treat as binary if the header does not
    # look like ASCII STL and the declared size fits.
    head = data[:80].lstrip()
    if head[:5].lower() == b"solid" and b"facet" in data[:1024].lower():
        return False
    return 84 + count * 50 <= len(data)


def _measure(triangles) -> MeshStats:
    tri_count = 0
    verts: set[tuple[float, float, float]] = set()
    lo = [math.inf, math.inf, math.inf]
    hi = [-math.inf, -math.inf, -math.inf]
    area = 0.0
    volume = 0.0
    # Signed volume is origin-dependent; shift by one mesh vertex so a closed
    # mesh translates without changing its volume.
    ref = None

    for a, b, c in triangles:
        tri_count += 1
        if ref is None:
            ref = a
        for v in (a, b, c):
            # Round for vertex dedup so float noise doesn't inflate counts.
            verts.add((round(v[0], 5), round(v[1], 5), round(v[2], 5)))
            for i in range(3):
                if v[i] < lo[i]:
                    lo[i] = v[i]
                if v[i] > hi[i]:
                    hi[i] = v[i]
        ux, uy, uz = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        vx, vy, vz = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        area += 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)
        ax, ay, az = a[0] - ref[0], a[1] - ref[1], a[2] - ref[2]
        bx, by, bz = b[0] - ref[0], b[1] - ref[1], b[2] - ref[2]
        cx, cy, cz = c[0] - ref[0], c[1] - ref[1], c[2] - ref[2]
        volume += (
            ax * (by * cz - bz * cy)
            - ay * (bx * cz - bz * cx)
            + az * (bx * cy - by * cx)
        ) / 6.0

    if tri_count == 0:
        raise STLParseError("STL contains no triangles")

    return MeshStats(
        file="",
        format="",
        triangles=tri_count,
        vertices=len(verts),
        bounds_min=(round(lo[0], 4), round(lo[1], 4), round(lo[2], 4)),
        bounds_max=(round(hi[0], 4), round(hi[1], 4), round(hi[2], 4)),
        surface_area=abs(area),
        volume=abs(volume),
    )


def _parse_binary(data: bytes):
    (count,) = struct.unpack_from("<I", data, 80)
    offset = 84
    tri_struct = struct.Struct("<12fH")
    for i in range(count):
        vals = tri_struct.unpack_from(data, offset + i * 50)
        # vals[0:3] normal, 3:6 a, 6:9 b, 9:12 c, 12 attr
        yield (vals[3:6], vals[6:9], vals[9:12])


def _parse_ascii(data: bytes):
    text = data.decode("utf-8", errors="replace")
    current: list[tuple[float, float, float]] = []
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) == 4 and parts[0] == "vertex":
            current.append((float(parts[1]), float(parts[2]), float(parts[3])))
            if len(current) == 3:
                yield tuple(current)  # type: ignore[misc]
                current = []


def parse_stl(path: str | Path) -> MeshStats:
    """Parse a binary or ASCII STL and return its measured statistics."""
    p = Path(path)
    if not p.is_file():
        raise STLParseError(f"STL file not found: {p}")
    data = p.read_bytes()
    if len(data) < 15:
        raise STLParseError(f"{p.name}: file too small to be an STL")
    if _is_binary_stl(data):
        fmt = "binary"
        tris = _parse_binary(data)
    else:
        fmt = "ascii"
        tris = _parse_ascii(data)
    try:
        stats = _measure(tris)
    except (struct.error, ValueError) as exc:
        raise STLParseError(f"{p.name}: {exc}") from exc
    return MeshStats(
        file=str(p),
        format=fmt,
        triangles=stats.triangles,
        vertices=stats.vertices,
        bounds_min=stats.bounds_min,
        bounds_max=stats.bounds_max,
        surface_area=stats.surface_area,
        volume=stats.volume,
    )


def measure_mm_to_m(stats: MeshStats) -> MeshStats:
    """Return stats converted from millimetres to metres (lengths x0.001, area x1e-6, volume x1e-9)."""
    return MeshStats(
        file=stats.file,
        format=stats.format,
        triangles=stats.triangles,
        vertices=stats.vertices,
        bounds_min=tuple(round(v * 0.001, 6) for v in stats.bounds_min),  # type: ignore[arg-type]
        bounds_max=tuple(round(v * 0.001, 6) for v in stats.bounds_max),  # type: ignore[arg-type]
        surface_area=stats.surface_area * 1e-6,
        volume=stats.volume * 1e-9,
    )
