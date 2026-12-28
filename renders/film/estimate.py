"""Local render-time/cost estimates for film pricing (no network, no spend).

The pricing stage mirrors Scenario's "request price" step but is purely local:
it estimates CPU render seconds from frame count, resolution and sample count
and converts that to an indicative electricity cost at a nominal rate. The
``spend`` amount is always zero because nothing is purchased.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DEFAULT_CPU_CORES = 16
DEFAULT_WATTS = 180.0
DEFAULT_ELECTRICITY_AUD_PER_KWH = 0.35

# Rough empirical throughput: pixels*samples per second on a 16-core CPU via
# Cycles, calibrated conservatively so estimates over-run rather than under-run.
THROUGHPUT_PIXEL_SAMPLES_PER_SEC = 3_200_000.0


@dataclass
class ShotEstimate:
    shot_id: str
    frames: int
    resolution: list[int]
    samples: int
    tier: str = "preview"
    seconds_per_frame: float = 0.0
    render_seconds: float = 0.0
    energy_kwh: float = 0.0
    cost_aud: float = 0.0
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shot_id": self.shot_id,
            "frames": self.frames,
            "resolution": list(self.resolution),
            "samples": self.samples,
            "tier": self.tier,
            "seconds_per_frame": round(self.seconds_per_frame, 3),
            "render_seconds": round(self.render_seconds, 3),
            "energy_kwh": round(self.energy_kwh, 5),
            "cost_aud": round(self.cost_aud, 4),
            "notes": list(self.notes),
        }


def seconds_per_frame(resolution: tuple[int, int] | list[int], samples: int, *, tier: str = "preview") -> float:
    width, height = int(resolution[0]), int(resolution[1])
    pixels = max(1, width * height)
    samples = max(1, int(samples))
    work = pixels * samples
    # Final renders enable PBR/HDRI and cost more per sample than preview.
    factor = 1.25 if tier == "final" else 1.0
    return max(0.15, (work / THROUGHPUT_PIXEL_SAMPLES_PER_SEC) * factor)


def estimate_shot(
    shot_id: str,
    *,
    frames: int,
    resolution: tuple[int, int] | list[int],
    samples: int,
    tier: str = "preview",
    cores: int = DEFAULT_CPU_CORES,
    watts: float = DEFAULT_WATTS,
    aud_per_kwh: float = DEFAULT_ELECTRICITY_AUD_PER_KWH,
) -> ShotEstimate:
    frames = max(1, int(frames))
    spf = seconds_per_frame(resolution, samples, tier=tier)
    total = spf * frames
    scale = DEFAULT_CPU_CORES / max(1.0, float(cores))
    total *= scale
    hours = total / 3600.0
    kwh = hours * (watts / 1000.0)
    cost = kwh * aud_per_kwh
    notes: list[str] = []
    if tier == "final":
        notes.append("final tier enables PBR/HDRI and higher samples")
    return ShotEstimate(
        shot_id=shot_id,
        frames=frames,
        resolution=[int(resolution[0]), int(resolution[1])],
        samples=max(1, int(samples)),
        tier=tier,
        seconds_per_frame=spf * scale,
        render_seconds=total,
        energy_kwh=kwh,
        cost_aud=cost,
        notes=notes,
    )


def estimate_project(
    shots: list[dict[str, Any]],
    *,
    cores: int = DEFAULT_CPU_CORES,
    watts: float = DEFAULT_WATTS,
    aud_per_kwh: float = DEFAULT_ELECTRICITY_AUD_PER_KWH,
    previs: bool = False,
) -> dict[str, Any]:
    """Estimate a whole project from shot dicts (``frames/resolution/samples/tier``)."""
    estimates: list[ShotEstimate] = []
    for shot in shots:
        shot_id = str(shot.get("id") or shot.get("shot_id") or "shot")
        tier = "preview" if previs else str(shot.get("tier") or "preview")
        estimates.append(
            estimate_shot(
                shot_id,
                frames=int(shot.get("frames", 24)),
                resolution=shot.get("resolution") or [1280, 720],
                samples=int(shot.get("samples", 16)),
                tier=tier,
                cores=cores,
                watts=watts,
                aud_per_kwh=aud_per_kwh,
            )
        )
    total_seconds = sum(e.render_seconds for e in estimates)
    total_kwh = sum(e.energy_kwh for e in estimates)
    total_cost = sum(e.cost_aud for e in estimates)
    return {
        "schema_version": 1,
        "provider": "local-estimate",
        "currency": "AUD",
        "spend": 0.0,
        "spend_currency": "AUD",
        "network": False,
        "previs": bool(previs),
        "assumptions": {
            "cores": cores,
            "watts": watts,
            "aud_per_kwh": aud_per_kwh,
            "throughput_pixel_samples_per_sec": THROUGHPUT_PIXEL_SAMPLES_PER_SEC,
        },
        "total_frames": sum(e.frames for e in estimates),
        "total_render_seconds": round(total_seconds, 2),
        "total_energy_kwh": round(total_kwh, 5),
        "total_cost_aud": round(total_cost, 4),
        "shots": [e.to_dict() for e in estimates],
    }
