#!/usr/bin/env python3
"""Post-process a hydro snapshot into lamp-post X-ray lag products."""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_mpl_cache = PROJECT_ROOT / "build" / "matplotlib-cache"
_mpl_cache.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_mpl_cache))

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis_utils import (
    RHO_FLOOR,
    P_FLOOR,
    cycle_from_path,
    grid_arrays,
    latest_snapshot,
    load_snapshot,
    output_dir_from_params,
    read_params,
)


def parse_band(text: str) -> Tuple[float, float]:
    left, right = text.split(":", 1)
    lo = float(left)
    hi = float(right)
    if not (lo < hi):
        raise ValueError(f"Invalid energy band '{text}'")
    return lo, hi


def parse_bands(text: str) -> List[Tuple[float, float]]:
    bands = [parse_band(piece.strip()) for piece in text.split(",") if piece.strip()]
    if not bands:
        raise ValueError("At least one energy band is required")
    return bands


def band_name(band: Tuple[float, float]) -> str:
    return f"{band[0]:g}_{band[1]:g}keV".replace(".", "p")


def sample_power_law(
    rng: np.random.Generator, count: int, emin: float, emax: float, index: float
) -> np.ndarray:
    if abs(index - 1.0) < 1.0e-12:
        return emin * (emax / emin) ** rng.random(count)
    exponent = 1.0 - index
    lo = emin ** exponent
    hi = emax ** exponent
    return (lo + (hi - lo) * rng.random(count)) ** (1.0 / exponent)


def isotropic_directions(rng: np.random.Generator, count: int) -> np.ndarray:
    mu = 1.0 - 2.0 * rng.random(count)
    phi = 2.0 * math.pi * rng.random(count)
    sintheta = np.sqrt(np.maximum(0.0, 1.0 - mu * mu))
    return np.column_stack((sintheta * np.cos(phi), sintheta * np.sin(phi), mu))


def nearest_lookup(
    arrays: Dict[str, np.ndarray],
    r_axis: np.ndarray,
    theta_axis: np.ndarray,
    x: float,
    y: float,
    z: float,
) -> Tuple[float, float]:
    r = math.sqrt(x * x + y * y + z * z)
    if r <= 0.0:
        return RHO_FLOOR, P_FLOOR
    theta = math.acos(abs(z) / r)
    if theta > 0.5 * math.pi:
        theta = math.pi - theta
    i_r = int(np.searchsorted(r_axis, r))
    i_t = int(np.searchsorted(theta_axis, theta))
    i_r = min(max(i_r, 0), len(r_axis) - 1)
    i_t = min(max(i_t, 0), len(theta_axis) - 1)
    return (
        float(max(arrays["density"][i_t, i_r], RHO_FLOOR)),
        float(max(arrays["pressure"][i_t, i_r], P_FLOOR)),
    )


def scatter_photon(
    rng: np.random.Generator,
    energy: float,
    temperature_code: float,
    compton_gain: float,
) -> Tuple[float, np.ndarray]:
    # V1 uses current gas temperature only. The scaling is deliberately
    # configurable because the hydro state is dimensionless.
    delta = compton_gain * energy * (4.0 * temperature_code - energy / 511.0)
    energy = max(energy + delta, 1.0e-6)
    return energy, isotropic_directions(rng, 1)[0]


def propagate_photons(
    arrays: Dict[str, np.ndarray],
    params: Dict[str, float | int | str],
    args: argparse.Namespace,
) -> pd.DataFrame:
    rng = np.random.default_rng(args.seed)
    r_axis = arrays["r"][0, :]
    theta_axis = arrays["theta"][:, 0]
    dr_min = float(np.min(np.diff(r_axis))) if len(r_axis) > 1 else 1.0
    dl = args.step_fraction * dr_min
    r_max = float(params.get("r_max", float(np.max(r_axis))))
    r_absorb = args.absorb_radius if args.absorb_radius > 0.0 else 1.5 * float(params["r_g"])

    positions = np.zeros((args.num_photons, 3), dtype=float)
    positions[:, 2] = args.lamp_height
    directions = isotropic_directions(rng, args.num_photons)
    energies = sample_power_law(
        rng, args.num_photons, args.energy_min, args.energy_max, args.power_law_index
    )
    initial_energies = energies.copy()
    emission_times = args.source_duration * rng.random(args.num_photons)

    rows = []
    for photon_id in range(args.num_photons):
        x, y, z = positions[photon_id]
        dx, dy, dz = directions[photon_id]
        energy = float(energies[photon_id])
        time = float(emission_times[photon_id])
        scatter_count = 0
        escaped = 0
        absorbed = 0

        for _ in range(args.max_steps):
            x += dx * dl
            y += dy * dl
            z += dz * dl
            time += dl

            radius = math.sqrt(x * x + y * y + z * z)
            if radius >= r_max:
                escaped = 1
                break
            if radius <= r_absorb:
                absorbed = 1
                break

            rho, pressure = nearest_lookup(arrays, r_axis, theta_axis, x, y, z)
            tau_step = max(rho, RHO_FLOOR) * args.opacity_scale * dl
            scatter_probability = 1.0 - math.exp(-min(tau_step, 50.0))
            if rng.random() < scatter_probability:
                temperature = pressure / max(rho, RHO_FLOOR)
                energy, direction = scatter_photon(
                    rng, energy, temperature, args.compton_gain
                )
                dx, dy, dz = map(float, direction)
                scatter_count += 1

        rows.append(
            {
                "photon_id": photon_id,
                "emission_time_code": emission_times[photon_id],
                "escape_time_code": time if escaped else np.nan,
                "travel_time_code": time - emission_times[photon_id]
                if escaped
                else np.nan,
                "initial_energy_keV": initial_energies[photon_id],
                "final_energy_keV": energy,
                "weight": 1.0,
                "scattering_count": scatter_count,
                "escaped": escaped,
                "absorbed": absorbed,
                "x": x,
                "y": y,
                "z": z,
            }
        )

    frame = pd.DataFrame(rows)
    time_unit = float(params.get("time_unit_seconds", 1.0))
    frame["emission_time_seconds"] = frame["emission_time_code"] * time_unit
    frame["escape_time_seconds"] = frame["escape_time_code"] * time_unit
    frame["travel_time_seconds"] = frame["travel_time_code"] * time_unit
    return frame


def make_light_curves(
    events: pd.DataFrame,
    bands: Iterable[Tuple[float, float]],
    time_bin: float,
) -> pd.DataFrame:
    escaped = events[events["escaped"] == 1].copy()
    if escaped.empty:
        raise RuntimeError("No escaped photons; cannot build light curves")
    t_min = float(escaped["escape_time_code"].min())
    t_max = float(escaped["escape_time_code"].max())
    bins = np.arange(t_min, t_max + time_bin, time_bin)
    if len(bins) < 2:
        bins = np.array([t_min, t_min + time_bin])
    output = pd.DataFrame({"time_code": 0.5 * (bins[:-1] + bins[1:])})
    for band in bands:
        mask = (escaped["final_energy_keV"] >= band[0]) & (
            escaped["final_energy_keV"] < band[1]
        )
        counts, _ = np.histogram(
            escaped.loc[mask, "escape_time_code"], bins=bins,
            weights=escaped.loc[mask, "weight"]
        )
        output[f"band_{band_name(band)}"] = counts
    return output


def lag_frequency(
    light_curves: pd.DataFrame,
    soft_band: Tuple[float, float],
    hard_band: Tuple[float, float],
    time_bin: float,
    time_unit_seconds: float,
) -> pd.DataFrame:
    soft = light_curves[f"band_{band_name(soft_band)}"].to_numpy(dtype=float)
    hard = light_curves[f"band_{band_name(hard_band)}"].to_numpy(dtype=float)
    soft = soft - np.mean(soft)
    hard = hard - np.mean(hard)
    soft_fft = np.fft.rfft(soft)
    hard_fft = np.fft.rfft(hard)
    freq_code = np.fft.rfftfreq(len(soft), d=time_bin)
    cross = hard_fft * np.conj(soft_fft)
    keep = freq_code > 0.0
    phase = np.angle(cross[keep])
    lag_code = -phase / (2.0 * math.pi * freq_code[keep])
    return pd.DataFrame(
        {
            "frequency_code": freq_code[keep],
            "frequency_hz": freq_code[keep] / time_unit_seconds,
            "phase_rad": phase,
            "lag_code": lag_code,
            "lag_seconds": lag_code * time_unit_seconds,
            "cross_power": np.abs(cross[keep]),
        }
    )


def lag_energy(
    events: pd.DataFrame,
    bands: Iterable[Tuple[float, float]],
    reference_band: Tuple[float, float],
    time_unit_seconds: float,
) -> pd.DataFrame:
    escaped = events[events["escaped"] == 1]
    ref_mask = (escaped["final_energy_keV"] >= reference_band[0]) & (
        escaped["final_energy_keV"] < reference_band[1]
    )
    ref_time = np.average(
        escaped.loc[ref_mask, "escape_time_code"],
        weights=escaped.loc[ref_mask, "weight"],
    ) if ref_mask.any() else np.nan
    rows = []
    for band in bands:
        mask = (escaped["final_energy_keV"] >= band[0]) & (
            escaped["final_energy_keV"] < band[1]
        )
        mean_time = (
            np.average(
                escaped.loc[mask, "escape_time_code"],
                weights=escaped.loc[mask, "weight"],
            )
            if mask.any()
            else np.nan
        )
        rows.append(
            {
                "energy_min_keV": band[0],
                "energy_max_keV": band[1],
                "energy_center_keV": math.sqrt(band[0] * band[1]),
                "mean_escape_time_code": mean_time,
                "lag_code": mean_time - ref_time,
                "lag_seconds": (mean_time - ref_time) * time_unit_seconds,
                "escaped_weight": float(escaped.loc[mask, "weight"].sum()),
            }
        )
    return pd.DataFrame(rows)


def write_products(
    events: pd.DataFrame,
    light_curves: pd.DataFrame,
    lag_freq: pd.DataFrame,
    lag_e: pd.DataFrame,
    out_dir: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    events.to_csv(out_dir / "photon_events.csv", index=False)
    light_curves.to_csv(out_dir / "light_curves.csv", index=False)
    lag_freq.to_csv(out_dir / "lag_frequency.csv", index=False)
    lag_e.to_csv(out_dir / "lag_energy.csv", index=False)

    escaped = events[events["escaped"] == 1]
    hist, edges = np.histogram(escaped["final_energy_keV"], bins=80)
    pd.DataFrame(
        {
            "energy_min_keV": edges[:-1],
            "energy_max_keV": edges[1:],
            "counts": hist,
        }
    ).to_csv(out_dir / "spectrum.csv", index=False)

    fig, ax = plt.subplots(figsize=(6, 4), constrained_layout=True)
    ax.step(0.5 * (edges[:-1] + edges[1:]), hist, where="mid")
    ax.set_xlabel("Energy [keV]")
    ax.set_ylabel("Escaped photon count")
    ax.set_xscale("log")
    fig.savefig(out_dir / "spectrum.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4), constrained_layout=True)
    for column in light_curves.columns:
        if column.startswith("band_"):
            ax.plot(light_curves["time_code"], light_curves[column], label=column[5:])
    ax.set_xlabel("Escape time [code units]")
    ax.set_ylabel("Weighted counts")
    ax.legend(frameon=False)
    fig.savefig(out_dir / "light_curves.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 4), constrained_layout=True)
    ax.semilogx(lag_freq["frequency_hz"], lag_freq["lag_seconds"], marker="o")
    ax.set_xlabel("Frequency [Hz]")
    ax.set_ylabel("Hard lag [s]")
    fig.savefig(out_dir / "lag_frequency.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 4), constrained_layout=True)
    ax.errorbar(lag_e["energy_center_keV"], lag_e["lag_seconds"], fmt="o-")
    ax.set_xlabel("Energy [keV]")
    ax.set_ylabel("Lag vs reference band [s]")
    ax.set_xscale("log")
    fig.savefig(out_dir / "lag_energy.png", dpi=180)
    plt.close(fig)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--params", type=Path, default=Path("params.txt"))
    parser.add_argument("--snapshot", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=Path("build/xray_lags"))
    parser.add_argument("--num-photons", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--lamp-height", type=float, default=10.0)
    parser.add_argument("--source-duration", type=float, default=1000.0)
    parser.add_argument("--time-bin", type=float, default=2.0)
    parser.add_argument("--energy-min", type=float, default=0.3)
    parser.add_argument("--energy-max", type=float, default=30.0)
    parser.add_argument("--power-law-index", type=float, default=2.0)
    parser.add_argument("--opacity-scale", type=float, default=1.0e-3)
    parser.add_argument("--compton-gain", type=float, default=1.0)
    parser.add_argument("--step-fraction", type=float, default=0.5)
    parser.add_argument("--max-steps", type=int, default=100000)
    parser.add_argument("--absorb-radius", type=float, default=-1.0)
    parser.add_argument("--energy-bands", default="0.3:1,1:3,3:10,10:30")
    parser.add_argument("--soft-band", default="0.3:1")
    parser.add_argument("--hard-band", default="3:10")
    parser.add_argument("--reference-band", default="0.3:1")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    params = read_params(args.params)
    if args.snapshot is None:
        snapshot = latest_snapshot(output_dir_from_params(params))
    else:
        snapshot = args.snapshot
    frame = load_snapshot(snapshot)
    arrays = grid_arrays(frame)
    bands = parse_bands(args.energy_bands)
    soft_band = parse_band(args.soft_band)
    hard_band = parse_band(args.hard_band)
    reference_band = parse_band(args.reference_band)

    events = propagate_photons(arrays, params, args)
    light_curves = make_light_curves(events, bands, args.time_bin)
    time_unit = float(params.get("time_unit_seconds", 1.0))
    lag_freq = lag_frequency(light_curves, soft_band, hard_band, args.time_bin, time_unit)
    lag_e = lag_energy(events, bands, reference_band, time_unit)

    case_out = args.output_dir / f"cycle_{cycle_from_path(snapshot)}"
    write_products(events, light_curves, lag_freq, lag_e, case_out)
    escaped = int(events["escaped"].sum())
    print(f"Wrote X-ray lag products to {case_out}")
    print(f"Escaped photons: {escaped} / {len(events)}")


if __name__ == "__main__":
    main()
