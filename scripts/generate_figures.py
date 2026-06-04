#!/usr/bin/env python3
"""Generate academic hydro validation figures and diagnostic tables."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_mpl_cache = PROJECT_ROOT / "build" / "matplotlib-cache"
_mpl_cache.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_mpl_cache))
_xdg_cache = PROJECT_ROOT / "build" / ".cache"
_xdg_cache.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("XDG_CACHE_HOME", str(_xdg_cache))

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis_utils import (
    BUILD_DIR,
    GAMMA,
    P_FLOOR,
    RHO_FLOOR,
    bondi_state,
    coordinates,
    cycle_from_path,
    derived_fields,
    ensure_dir,
    find_snapshots,
    grid_arrays,
    latest_snapshot,
    load_snapshot,
    output_dir_from_params,
    physical_mask,
    read_params,
    relative_error,
    set_academic_style,
)


def save_figure(fig: plt.Figure, out_dir: Path, stem: str, manifest: List[Dict[str, str]],
                caption: str) -> None:
    png = out_dir / f"{stem}.png"
    pdf = out_dir / f"{stem}.pdf"
    fig.savefig(png, bbox_inches="tight")
    fig.savefig(pdf, bbox_inches="tight")
    plt.close(fig)
    manifest.append({"figure": stem, "png": str(png), "pdf": str(pdf), "caption": caption})


def masked_log10(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    return np.where(mask, np.log10(np.maximum(values, 1.0e-300)), np.nan)


def add_reference_radii(ax: plt.Axes, params: Dict[str, float | int | str],
                        color: str = "white") -> None:
    angles = np.linspace(0.0, 0.5 * np.pi, 256)
    r_B = float(params["r_B"])
    r_g = float(params["r_g"])
    ax.plot(r_B * np.sin(angles), r_B * np.cos(angles), "--",
            color=color, linewidth=1.0, alpha=0.75, label=r"$r_B$")
    ax.plot(1.5 * r_g * np.sin(angles), 1.5 * r_g * np.cos(angles), ":",
            color=color, linewidth=1.0, alpha=0.75, label=r"$1.5 r_g$")


def plot_bondi_validation(snapshot: Path, params: Dict[str, float | int | str],
                          fig_dir: Path, diag_dir: Path,
                          manifest: List[Dict[str, str]]) -> None:
    df = load_snapshot(snapshot)
    arrays = grid_arrays(df)
    n_theta, n_r = arrays["r"].shape
    i_theta = n_theta - 1

    r = arrays["r"][i_theta, :]
    rho = arrays["density"][i_theta, :]
    pressure = arrays["pressure"][i_theta, :]
    v_r = arrays["v_r"][i_theta, :]

    exact = bondi_state(r, params)
    radial_mask = np.ones(n_r, dtype=bool)
    if n_r > 6:
        radial_mask[:3] = False
        radial_mask[-3:] = False
    radial_mask &= rho > 5.0 * RHO_FLOOR
    radial_mask &= pressure > 5.0 * P_FLOOR

    rho_err = relative_error(rho, exact["rho"].to_numpy())
    p_err = relative_error(pressure, exact["pressure"].to_numpy())
    v_err = relative_error(np.abs(v_r), np.abs(exact["v_r"].to_numpy()))

    metrics = {
        "cycle": cycle_from_path(snapshot),
        "L1_density": float(np.mean(rho_err[radial_mask])),
        "L2_density": float(np.sqrt(np.mean(rho_err[radial_mask] ** 2))),
        "Linf_density": float(np.max(rho_err[radial_mask])),
        "L1_pressure": float(np.mean(p_err[radial_mask])),
        "L2_pressure": float(np.sqrt(np.mean(p_err[radial_mask] ** 2))),
        "Linf_pressure": float(np.max(p_err[radial_mask])),
        "L1_velocity": float(np.mean(v_err[radial_mask])),
        "L2_velocity": float(np.sqrt(np.mean(v_err[radial_mask] ** 2))),
        "Linf_velocity": float(np.max(v_err[radial_mask])),
    }
    pd.DataFrame([metrics]).to_csv(
        diag_dir / f"bondi_error_metrics_cycle_{metrics['cycle']}.csv", index=False
    )

    fig, axes = plt.subplots(2, 3, figsize=(12, 7.5), constrained_layout=True)
    ax = axes.ravel()

    ax[0].loglog(r, exact["rho"], "k-", linewidth=1.6, label="Analytic")
    ax[0].loglog(r, rho, "o", markersize=2.5, label="Simulation")
    ax[0].set_ylabel(r"$\rho$")

    ax[1].loglog(r, exact["pressure"], "k-", linewidth=1.6)
    ax[1].loglog(r, pressure, "o", markersize=2.5)
    ax[1].set_ylabel(r"$P$")

    ax[2].loglog(r, np.abs(exact["v_r"]), "k-", linewidth=1.6)
    ax[2].loglog(r, np.abs(v_r), "o", markersize=2.5)
    ax[2].set_ylabel(r"$|v_r|$")

    cs_sim = np.sqrt(GAMMA * np.maximum(pressure, P_FLOOR) / np.maximum(rho, RHO_FLOOR))
    mach_sim = np.abs(v_r) / np.maximum(cs_sim, 1.0e-30)
    mach_exact = np.abs(exact["v_r"].to_numpy()) / np.maximum(exact["cs"].to_numpy(), 1.0e-30)
    ax[3].semilogx(r, mach_exact, "k-", linewidth=1.6)
    ax[3].semilogx(r, mach_sim, "o", markersize=2.5)
    ax[3].axhline(1.0, color="0.3", linestyle="--", linewidth=1.0)
    ax[3].set_ylabel("Mach number")

    ax[4].loglog(r[radial_mask], rho_err[radial_mask], ".", label=r"$\rho$")
    ax[4].loglog(r[radial_mask], p_err[radial_mask], ".", label=r"$P$")
    ax[4].loglog(r[radial_mask], v_err[radial_mask], ".", label=r"$|v_r|$")
    ax[4].set_ylabel("Relative error")
    ax[4].legend(frameon=False)

    entropy = pressure / np.maximum(rho, RHO_FLOOR) ** GAMMA
    ax[5].semilogx(r, entropy, "o", markersize=2.5)
    ax[5].set_ylabel(r"$P/\rho^\gamma$")

    for axis in ax:
        axis.axvline(float(params["r_B"]), color="0.5", linestyle=":", linewidth=1.0)
        axis.set_xlabel(r"$r$")

    ax[0].legend(frameon=False)
    fig.suptitle(f"Bondi validation at cycle {metrics['cycle']}")
    save_figure(
        fig,
        fig_dir,
        f"bondi_validation_cycle_{metrics['cycle']}",
        manifest,
        "One-dimensional comparison of numerical hydro state with the "
        "Paczynski-Wiita Bondi solution.",
    )


def plot_2d_state(snapshot: Path, params: Dict[str, float | int | str],
                  fig_dir: Path, manifest: List[Dict[str, str]]) -> None:
    df = load_snapshot(snapshot)
    arrays = grid_arrays(df)
    fields = derived_fields(arrays)
    mask = physical_mask(arrays)
    R, z = coordinates(arrays)
    cycle = cycle_from_path(snapshot)

    panels = [
        (masked_log10(arrays["density"], mask), r"$\log_{10}\rho$", "inferno"),
        (masked_log10(arrays["pressure"], mask), r"$\log_{10}P$", "magma"),
        (masked_log10(fields["mach"], mask), r"$\log_{10}{\cal M}$", "RdBu_r"),
        (
            np.where(mask, fields["specific_angular_momentum"], np.nan),
            r"$l = r \sin\theta v_\phi$",
            "viridis",
        ),
    ]

    fig, axes = plt.subplots(2, 2, figsize=(10, 8), constrained_layout=True)
    for axis, (data, label, cmap) in zip(axes.ravel(), panels):
        im = axis.contourf(R, z, data, levels=64, cmap=cmap)
        fig.colorbar(im, ax=axis, label=label)
        add_reference_radii(axis, params)
        if "cal M" in label:
            try:
                axis.contour(R, z, np.log10(fields["mach"]), levels=[0.0],
                             colors="black", linewidths=1.0)
            except ValueError:
                pass
        axis.set_aspect("equal")
        axis.set_xlabel(r"$R = r\sin\theta$")
        axis.set_ylabel(r"$z = r\cos\theta$")
        axis.set_xlim(0.0, float(params["r_max"]))
        axis.set_ylim(0.0, float(params["r_max"]))

    fig.suptitle(f"Hydrodynamic state at cycle {cycle}")
    save_figure(
        fig,
        fig_dir,
        f"state_maps_cycle_{cycle}",
        manifest,
        "Two-dimensional density, pressure, Mach number, and angular momentum maps.",
    )


def plot_velocity(snapshot: Path, params: Dict[str, float | int | str],
                  fig_dir: Path, manifest: List[Dict[str, str]]) -> None:
    df = load_snapshot(snapshot)
    arrays = grid_arrays(df)
    fields = derived_fields(arrays)
    mask = physical_mask(arrays)
    R, z = coordinates(arrays)
    cycle = cycle_from_path(snapshot)

    n_theta, n_r = arrays["r"].shape
    radial_stride = max(1, n_r // 28)
    angular_stride = max(1, n_theta // 18)
    speed = np.sqrt(fields["v_R"] ** 2 + fields["v_z"] ** 2)
    v_R = np.where(mask, fields["v_R"] / np.maximum(speed, 1.0e-30), np.nan)
    v_z = np.where(mask, fields["v_z"] / np.maximum(speed, 1.0e-30), np.nan)

    fig, ax = plt.subplots(figsize=(8, 7), constrained_layout=True)
    bg = ax.contourf(R, z, masked_log10(arrays["density"], mask), levels=64,
                     cmap="inferno")
    fig.colorbar(bg, ax=ax, label=r"$\log_{10}\rho$")
    ax.quiver(
        R[::angular_stride, ::radial_stride],
        z[::angular_stride, ::radial_stride],
        v_R[::angular_stride, ::radial_stride],
        v_z[::angular_stride, ::radial_stride],
        color="white",
        pivot="middle",
        scale=28,
        width=0.003,
        alpha=0.9,
    )
    add_reference_radii(ax, params)
    ax.set_aspect("equal")
    ax.set_xlim(0.0, float(params["r_max"]))
    ax.set_ylim(0.0, float(params["r_max"]))
    ax.set_xlabel(r"$R = r\sin\theta$")
    ax.set_ylabel(r"$z = r\cos\theta$")
    ax.set_title(f"Poloidal velocity direction at cycle {cycle}")
    ax.legend(frameon=False, loc="upper right")
    save_figure(
        fig,
        fig_dir,
        f"velocity_field_cycle_{cycle}",
        manifest,
        "Density map with normalized poloidal velocity vectors.",
    )


def plot_diagnostics(output_dir: Path, fig_dir: Path,
                     manifest: List[Dict[str, str]]) -> None:
    diag_path = output_dir / "diagnostics" / "hydro_diagnostics.csv"
    if not diag_path.exists():
        return

    df = pd.read_csv(diag_path)
    if df.empty:
        return

    fig, axes = plt.subplots(2, 2, figsize=(10, 7), constrained_layout=True)
    ax = axes.ravel()
    ax[0].plot(df["time"], df["dt"], color="black")
    ax[0].set_ylabel(r"$\Delta t$")
    ax[1].semilogy(df["time"], df["max_mach"], color="tab:red")
    ax[1].set_ylabel("Maximum Mach number")
    ax[2].semilogy(df["time"], df["min_pressure"], color="tab:blue")
    ax[2].set_ylabel("Minimum pressure")
    ax[3].plot(df["time"], df["total_mass"], color="tab:green")
    ax[3].set_ylabel("Total gas mass")

    for axis in ax:
        axis.set_xlabel(r"$t\,[r_g/c]$")

    save_figure(
        fig,
        fig_dir,
        "hydro_diagnostics_timeseries",
        manifest,
        "Time history of timestep, maximum Mach number, pressure floor proximity, and gas mass.",
    )


def write_manifest(manifest: List[Dict[str, str]], fig_dir: Path) -> None:
    pd.DataFrame(manifest).to_csv(fig_dir / "figure_manifest.csv", index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--params", type=Path, default=Path("params.txt"))
    parser.add_argument("--snapshot", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--all-snapshots",
        action="store_true",
        help="Generate state/velocity figures for every snapshot instead of latest only.",
    )
    args = parser.parse_args()

    set_academic_style()
    params = read_params(args.params)
    hydro_output = args.output_dir if args.output_dir is not None else output_dir_from_params(params)
    base_fig_dir = BUILD_DIR / "figures"
    base_diag_dir = BUILD_DIR / "diagnostics"
    if hydro_output.name != "output":
        fig_dir = ensure_dir(base_fig_dir / hydro_output.name)
        diag_dir = ensure_dir(base_diag_dir / hydro_output.name)
    else:
        fig_dir = ensure_dir(base_fig_dir)
        diag_dir = ensure_dir(base_diag_dir)
    manifest: List[Dict[str, str]] = []

    if args.snapshot is not None:
        snapshots = [args.snapshot]
    elif args.all_snapshots:
        snapshots = find_snapshots(hydro_output)
    else:
        snapshots = [latest_snapshot(hydro_output)]

    if not snapshots:
        raise FileNotFoundError(f"No snapshots found in {hydro_output}")

    latest = snapshots[-1]
    plot_bondi_validation(latest, params, fig_dir, diag_dir, manifest)
    plot_2d_state(latest, params, fig_dir, manifest)
    plot_velocity(latest, params, fig_dir, manifest)
    plot_diagnostics(hydro_output, fig_dir, manifest)

    if args.all_snapshots:
        for snapshot in snapshots[:-1]:
            plot_2d_state(snapshot, params, fig_dir, manifest)
            plot_velocity(snapshot, params, fig_dir, manifest)

    write_manifest(manifest, fig_dir)
    print(f"Wrote {len(manifest)} figure entries to {fig_dir / 'figure_manifest.csv'}")


if __name__ == "__main__":
    main()
