#!/usr/bin/env python3
"""Final visualization suite for the XRDSpherical angular momentum study.

This script is intentionally self-contained. It reads the existing study
outputs for lambda = 0, 1, 2.5, 4, and 5, computes physically meaningful
derived fields, and writes report-ready figures plus audit tables.
"""

from __future__ import annotations

import argparse
import math
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = PROJECT_ROOT / "build"

_mpl_cache = BUILD_DIR / "matplotlib-cache"
_mpl_cache.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_mpl_cache))
_xdg_cache = BUILD_DIR / ".cache"
_xdg_cache.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("XDG_CACHE_HOME", str(_xdg_cache))

import matplotlib

matplotlib.use("Agg")

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:
    import imageio.v2 as imageio
except ImportError:  # pragma: no cover - optional animation dependency
    imageio = None


GAMMA = 4.0 / 3.0
GAMMA_M1 = GAMMA - 1.0
G_CONST = 1.0
RHO_FLOOR = 1.0e-6
P_FLOOR = 1.0e-6
GHOST_CELLS = 3
TINY = 1.0e-300


@dataclass(frozen=True)
class CaseSpec:
    key: str
    display: str
    lambda_value: float
    params_file: str
    aliases: Tuple[str, ...]


@dataclass
class CaseData:
    spec: CaseSpec
    output_dir: Path
    snapshot: Path
    cycle: int
    params: Dict[str, float | int | str]
    frame: pd.DataFrame
    arrays: Dict[str, np.ndarray]
    fields: Dict[str, np.ndarray]
    mask: np.ndarray
    R: np.ndarray
    z: np.ndarray


@dataclass(frozen=True)
class FieldSpec:
    label: str
    cmap: str
    signed: bool = False
    log_field: bool = False
    linthresh: float = 1.0e-3


CASE_SPECS: Tuple[CaseSpec, ...] = (
    CaseSpec(
        "lambda_0",
        "lambda = 0",
        0.0,
        "params_rotating_lambda_0.txt",
        ("lambda_0", "lambda0", "lambda 0", "lamnda0", "lamnda_0", "0"),
    ),
    CaseSpec(
        "lambda_1",
        "lambda = 1",
        1.0,
        "params_rotating_lambda_1.txt",
        ("lambda_1", "lambda1", "lambda 1", "lamnda1", "lamnda_1", "1"),
    ),
    CaseSpec(
        "lambda_2p5",
        "lambda = 2.5",
        2.5,
        "params_rotating_lambda_2p5.txt",
        (
            "lambda_2p5",
            "lambda2p5",
            "lambda2.5",
            "lambda 2.5",
            "lamnda2p5",
            "lamnda_2p5",
            "2.5",
            "2p5",
        ),
    ),
    CaseSpec(
        "lambda_4",
        "lambda = 4",
        4.0,
        "params_rotating_lambda_4.txt",
        ("lambda_4", "lambda4", "lambda 4", "lamnda4", "lamnda_4", "4"),
    ),
    CaseSpec(
        "lambda_5",
        "lambda = 5",
        5.0,
        "params_rotating_lambda_5.txt",
        ("lambda_5", "lambda5", "lambda 5", "lamnda5", "lamnda_5", "5"),
    ),
    CaseSpec(
        "lambda_10",
        "lambda = 10",
        10.0,
        "params_rotating_lambda_10.txt",
        ("lambda_10", "lambda10", "lambda 10", "lamnda10", "lamnda_10", "10"),
    ),
)


FIELD_SPECS: Dict[str, FieldSpec] = {
    "density_log": FieldSpec(r"$\log_{10}\rho$", "inferno", log_field=True),
    "pressure_log": FieldSpec(r"$\log_{10}P$", "magma", log_field=True),
    "mach_log": FieldSpec(r"$\log_{10}{\cal M}$", "RdBu_r", log_field=True),
    "radial_velocity": FieldSpec(r"$v_r$", "seismic", signed=True, linthresh=1.0e-2),
    "azimuthal_velocity": FieldSpec(r"$v_\phi$", "PuOr", signed=True, linthresh=1.0e-2),
    "angular_momentum": FieldSpec(r"$l = r\sin\theta v_\phi$", "viridis"),
    "support_log": FieldSpec(
        r"$\log_{10}(a_{\rm cent}/g)$", "cividis", log_field=True
    ),
    "temperature_log": FieldSpec(r"$\log_{10}(P/\rho)$", "hot", log_field=True),
    "entropy_log": FieldSpec(
        r"$\log_{10}(P/\rho^\gamma)$", "coolwarm", log_field=True
    ),
    "grad_l": FieldSpec(r"$\partial l/\partial r$", "PiYG", signed=True, linthresh=1.0e-3),
}


CASE_PANEL_FIELDS = (
    "density_log",
    "pressure_log",
    "mach_log",
    "radial_velocity",
    "azimuthal_velocity",
    "angular_momentum",
    "support_log",
    "temperature_log",
    "entropy_log",
)

COMPARISON_FIELDS = (
    "density_log",
    "pressure_log",
    "mach_log",
    "angular_momentum",
    "support_log",
)


def set_academic_style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 140,
            "savefig.dpi": 300,
            "font.family": "serif",
            "font.size": 10,
            "axes.labelsize": 10,
            "axes.titlesize": 10,
            "legend.fontsize": 8,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "axes.grid": True,
            "grid.alpha": 0.22,
            "grid.linewidth": 0.5,
        }
    )


def default_study_dir() -> Path:
    build_study = BUILD_DIR / "output" / "study"
    root_study = PROJECT_ROOT / "output" / "study"
    if build_study.exists():
        return build_study
    return root_study


def normalize_case_token(token: str) -> str:
    text = token.strip().lower()
    text = text.replace("lamnda", "lambda")
    text = text.replace("lambda", "lambda")
    text = text.replace(" ", "")
    text = text.replace("-", "_")
    text = text.replace(".", "p")
    return text


def case_lookup() -> Dict[str, CaseSpec]:
    lookup: Dict[str, CaseSpec] = {}
    for spec in CASE_SPECS:
        lookup[normalize_case_token(spec.key)] = spec
        for alias in spec.aliases:
            lookup[normalize_case_token(alias)] = spec
    return lookup


def parse_cases(text: str) -> List[CaseSpec]:
    if text.strip().lower() in {"all", "default"}:
        return list(CASE_SPECS)
    lookup = case_lookup()
    selected: List[CaseSpec] = []
    seen = set()
    for raw_token in text.split(","):
        token = normalize_case_token(raw_token)
        if not token:
            continue
        spec = lookup.get(token)
        if spec is None:
            raise ValueError(f"Unknown case '{raw_token}'. Use --cases all or lambda_0,lambda_1,...")
        if spec.key not in seen:
            selected.append(spec)
            seen.add(spec.key)
    if not selected:
        raise ValueError("No cases selected.")
    return selected


def parse_formats(text: str) -> Tuple[str, ...]:
    formats = tuple(fmt.strip().lower() for fmt in text.split(",") if fmt.strip())
    allowed = {"png", "pdf"}
    invalid = sorted(set(formats) - allowed)
    if invalid:
        raise ValueError(f"Unsupported figure format(s): {', '.join(invalid)}")
    return formats or ("png", "pdf")


def parse_value(text: str) -> float | int | str:
    try:
        value = float(text)
    except ValueError:
        return text
    if value.is_integer():
        return int(value)
    return value


def read_params(path: Path, lambda_value: float) -> Dict[str, float | int | str]:
    params: Dict[str, float | int | str] = {
        "M_bh": 1.0,
        "rho_inf": 1.0,
        "cs_inf": 0.1,
        "lambda_bondi": 0.25,
        "lambda_angular_momentum": lambda_value,
        "N_r": 128,
        "N_theta": 64,
        "r_min": 3.1,
        "r_max": 250.0,
        "log_grid": 1,
        "output_dir": "",
    }

    if path.exists():
        with path.open("r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.split("#", 1)[0].strip()
                if not line:
                    continue
                parts = line.split(maxsplit=1)
                if len(parts) != 2:
                    continue
                key, value_text = parts
                params[key] = parse_value(value_text)

    M = float(params.get("M_bh", 1.0))
    cs_inf = float(params.get("cs_inf", 0.1))
    rho_inf = float(params.get("rho_inf", 1.0))
    lambda_bondi = float(params.get("lambda_bondi", 0.25))
    r_g = 2.0 * G_CONST * M
    r_B = G_CONST * M / (cs_inf * cs_inf)
    params["gamma"] = GAMMA
    params["r_g"] = r_g
    params["r_B"] = r_B
    params["R_ms"] = 3.0 * r_g
    params["M_dot_bondi"] = (
        4.0
        * math.pi
        * lambda_bondi
        * rho_inf
        * (G_CONST * M)
        * (G_CONST * M)
        / (cs_inf * cs_inf * cs_inf)
    )
    return params


def cycle_from_path(path: Path) -> int:
    match = re.search(r"grid_cycle_(\d+)", path.stem)
    return int(match.group(1)) if match else -1


def find_snapshots(output_dir: Path) -> List[Path]:
    return sorted(output_dir.glob("grid_cycle_*.csv"), key=cycle_from_path)


def select_snapshot(output_dir: Path, cycle: str) -> Path:
    snapshots = find_snapshots(output_dir)
    if not snapshots:
        raise FileNotFoundError(f"No grid_cycle_*.csv files found in {output_dir}")
    if cycle.lower() == "latest":
        return snapshots[-1]
    requested = int(cycle)
    for snapshot in snapshots:
        if cycle_from_path(snapshot) == requested:
            return snapshot
    available = f"{cycle_from_path(snapshots[0])}..{cycle_from_path(snapshots[-1])}"
    raise FileNotFoundError(f"Cycle {requested} not found in {output_dir}; available range {available}")


def resolve_output_dir(study_dir: Path, spec: CaseSpec) -> Path:
    candidates = [
        study_dir / spec.key,
        study_dir / spec.key.replace("_", ""),
        study_dir / spec.key.replace("2p5", "2.5"),
        study_dir / spec.key.replace("_", " "),
    ]
    for alias in spec.aliases:
        candidates.append(study_dir / alias.replace(" ", "_"))
        candidates.append(study_dir / alias.replace(" ", ""))
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return study_dir / spec.key


def load_snapshot(path: Path) -> pd.DataFrame:
    required = {"r", "theta", "density", "v_r", "v_theta", "v_phi", "pressure"}
    frame = pd.read_csv(path)
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"{path} is missing required columns: {missing}")
    return frame.sort_values(["theta", "r"]).reset_index(drop=True)


def grid_shape(frame: pd.DataFrame) -> Tuple[int, int]:
    n_r = int(frame["r"].nunique())
    n_theta = int(frame["theta"].nunique())
    if n_r * n_theta != len(frame):
        raise ValueError("Snapshot does not form a complete r-theta grid.")
    return n_theta, n_r


def grid_arrays(frame: pd.DataFrame) -> Dict[str, np.ndarray]:
    n_theta, n_r = grid_shape(frame)
    arrays: Dict[str, np.ndarray] = {}
    for column in frame.columns:
        if pd.api.types.is_numeric_dtype(frame[column]):
            arrays[column] = frame[column].to_numpy().reshape(n_theta, n_r)
    return arrays


def coordinates(arrays: Dict[str, np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
    r = arrays["r"]
    theta = arrays["theta"]
    return r * np.sin(theta), r * np.cos(theta)


def physical_mask(arrays: Dict[str, np.ndarray]) -> np.ndarray:
    density = arrays["density"]
    pressure = arrays["pressure"]
    mask = np.isfinite(density) & np.isfinite(pressure)
    mask &= density > 5.0 * RHO_FLOOR
    mask &= pressure > 5.0 * P_FLOOR
    if density.shape[1] > 2 * GHOST_CELLS:
        mask[:, :GHOST_CELLS] = False
        mask[:, -GHOST_CELLS:] = False
    return mask


def radial_gradient(values: np.ndarray, r_axis: np.ndarray) -> np.ndarray:
    edge_order = 2 if values.shape[1] > 2 else 1
    return np.gradient(values, r_axis, axis=1, edge_order=edge_order)


def derived_fields(
    arrays: Dict[str, np.ndarray],
    params: Dict[str, float | int | str],
) -> Dict[str, np.ndarray]:
    density = np.maximum(arrays["density"], RHO_FLOOR)
    pressure = np.maximum(arrays["pressure"], P_FLOOR)
    r = arrays["r"]
    theta = arrays["theta"]
    v_r = arrays["v_r"]
    v_theta = arrays["v_theta"]
    v_phi = arrays["v_phi"]

    speed = np.sqrt(v_r * v_r + v_theta * v_theta + v_phi * v_phi)
    sound_speed = np.sqrt(GAMMA * pressure / density)
    mach = speed / np.maximum(sound_speed, 1.0e-30)
    temperature = pressure / density
    entropy = pressure / np.power(density, GAMMA)
    l_specific = r * np.sin(theta) * v_phi
    grad_l = radial_gradient(l_specific, r[0, :])

    M = float(params.get("M_bh", 1.0))
    r_g = float(params.get("r_g", 2.0 * G_CONST * M))
    gravity = G_CONST * M / np.maximum((r - r_g) * (r - r_g), 1.0e-30)
    radial_centrifugal = v_phi * v_phi / np.maximum(r, 1.0e-30)
    support_ratio = radial_centrifugal / np.maximum(gravity, 1.0e-30)
    support_ratio = np.where(r > 1.001 * r_g, support_ratio, np.nan)

    v_R = v_r * np.sin(theta) + v_theta * np.cos(theta)
    v_z = v_r * np.cos(theta) - v_theta * np.sin(theta)

    return {
        "speed": speed,
        "sound_speed": sound_speed,
        "mach": mach,
        "temperature": temperature,
        "entropy": entropy,
        "specific_angular_momentum": l_specific,
        "grad_l": grad_l,
        "support_ratio": support_ratio,
        "v_R": v_R,
        "v_z": v_z,
    }


def load_case(spec: CaseSpec, study_dir: Path, cycle: str) -> CaseData:
    output_dir = resolve_output_dir(study_dir, spec)
    params_path = PROJECT_ROOT / "studies" / spec.params_file
    params = read_params(params_path, spec.lambda_value)
    snapshot = select_snapshot(output_dir, cycle)
    frame = load_snapshot(snapshot)
    arrays = grid_arrays(frame)
    fields = derived_fields(arrays, params)
    mask = physical_mask(arrays)
    R, z = coordinates(arrays)
    return CaseData(
        spec=spec,
        output_dir=output_dir,
        snapshot=snapshot,
        cycle=cycle_from_path(snapshot),
        params=params,
        frame=frame,
        arrays=arrays,
        fields=fields,
        mask=mask,
        R=R,
        z=z,
    )


def masked_values(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    return np.where(mask & np.isfinite(values), values, np.nan)


def safe_log10(values: np.ndarray) -> np.ndarray:
    return np.log10(np.maximum(values, TINY))


def field_array(case: CaseData, field: str) -> np.ndarray:
    if field == "density_log":
        return safe_log10(case.arrays["density"])
    if field == "pressure_log":
        return safe_log10(case.arrays["pressure"])
    if field == "mach_log":
        return safe_log10(case.fields["mach"])
    if field == "radial_velocity":
        return case.arrays["v_r"]
    if field == "azimuthal_velocity":
        return case.arrays["v_phi"]
    if field == "angular_momentum":
        return case.fields["specific_angular_momentum"]
    if field == "support_log":
        return safe_log10(case.fields["support_ratio"])
    if field == "temperature_log":
        return safe_log10(case.fields["temperature"])
    if field == "entropy_log":
        return safe_log10(case.fields["entropy"])
    if field == "grad_l":
        return case.fields["grad_l"]
    raise KeyError(field)


def finite_data(values: np.ndarray) -> np.ndarray:
    data = np.asarray(values, dtype=float)
    data = data[np.isfinite(data)]
    return data


def robust_limits(field: str, values: np.ndarray, signed: bool) -> Tuple[float, float]:
    data = finite_data(values)
    if field == "angular_momentum" and (
        data.size == 0 or float(np.nanmax(np.abs(data))) < 1.0e-12
    ):
        return 0.0, 1.0
    if data.size == 0:
        return (-1.0, 1.0) if signed else (0.0, 1.0)
    if signed:
        high = float(np.nanpercentile(np.abs(data), 98.0))
        high = max(high, 1.0e-12)
        return -high, high
    lo = float(np.nanpercentile(data, 2.0))
    hi = float(np.nanpercentile(data, 98.0))
    if not np.isfinite(lo) or not np.isfinite(hi):
        return 0.0, 1.0
    if math.isclose(lo, hi, rel_tol=1.0e-12, abs_tol=1.0e-12):
        pad = max(abs(lo) * 0.05, 1.0e-6)
        lo -= pad
        hi += pad
    return lo, hi


def compute_limits(cases: Sequence[CaseData], fields: Iterable[str]) -> Dict[str, Tuple[float, float]]:
    limits: Dict[str, Tuple[float, float]] = {}
    for field in fields:
        spec = FIELD_SPECS[field]
        collected = []
        for case in cases:
            data = masked_values(field_array(case, field), case.mask)
            collected.append(finite_data(data))
        if collected:
            values = np.concatenate([arr for arr in collected if arr.size > 0]) if any(
                arr.size > 0 for arr in collected
            ) else np.array([])
        else:
            values = np.array([])
        limits[field] = robust_limits(field, values, spec.signed)
    return limits


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def report_path(path: Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def save_figure(
    fig: plt.Figure,
    out_dir: Path,
    stem: str,
    caption: str,
    manifest: List[Dict[str, str]],
    formats: Sequence[str],
) -> None:
    ensure_dir(out_dir)
    paths: Dict[str, str] = {}
    for fmt in formats:
        path = out_dir / f"{stem}.{fmt}"
        fig.savefig(path, bbox_inches="tight")
        paths[fmt] = report_path(path)
    plt.close(fig)
    row = {"figure": stem, "caption": caption}
    row.update({f"path_{fmt}": paths.get(fmt, "") for fmt in ("png", "pdf")})
    manifest.append(row)


def add_reference_radii(
    ax: plt.Axes,
    params: Dict[str, float | int | str],
    color: str = "white",
    labels: bool = False,
) -> None:
    angles = np.linspace(0.0, 0.5 * np.pi, 256)
    r_g = float(params["r_g"])
    r_B = float(params["r_B"])
    radii = [
        (r_g, ":", r"$r_g$"),
        (1.5 * r_g, "-.", r"$1.5r_g$"),
        (r_B, "--", r"$r_B$"),
    ]
    for radius, linestyle, label in radii:
        ax.plot(
            radius * np.sin(angles),
            radius * np.cos(angles),
            linestyle=linestyle,
            color=color,
            linewidth=0.9,
            alpha=0.72,
            label=label if labels else None,
        )


def plot_field_panel(
    ax: plt.Axes,
    case: CaseData,
    field: str,
    limits: Dict[str, Tuple[float, float]],
    show_references: bool = True,
) -> Optional[matplotlib.contour.QuadContourSet]:
    spec = FIELD_SPECS[field]
    data = masked_values(field_array(case, field), case.mask)
    vmin, vmax = limits[field]
    if spec.signed:
        norm = mcolors.SymLogNorm(
            linthresh=spec.linthresh,
            linscale=0.7,
            vmin=vmin,
            vmax=vmax,
            base=10,
        )
        levels = np.linspace(vmin, vmax, 81)
    else:
        norm = None
        levels = np.linspace(vmin, vmax, 81)

    if finite_data(data).size == 0:
        ax.text(0.5, 0.5, "No finite data", ha="center", va="center", transform=ax.transAxes)
        return None

    contour = ax.contourf(
        case.R,
        case.z,
        data,
        levels=levels,
        cmap=spec.cmap,
        norm=norm,
        extend="both",
    )
    if field == "mach_log":
        mach_data = masked_values(safe_log10(case.fields["mach"]), case.mask)
        try:
            ax.contour(case.R, case.z, mach_data, levels=[0.0], colors="black", linewidths=1.0)
        except ValueError:
            pass
    if show_references:
        add_reference_radii(ax, case.params)
    ax.set_title(spec.label)
    ax.set_aspect("equal")
    r_max = float(case.params.get("r_max", np.nanmax(case.arrays["r"])))
    ax.set_xlim(0.0, 150)
    ax.set_ylim(0.0, 150)
    ax.set_xlabel(r"$R = r\sin\theta$")
    ax.set_ylabel(r"$z = r\cos\theta$")
    return contour


def plot_case_state(
    case: CaseData,
    out_dir: Path,
    limits: Dict[str, Tuple[float, float]],
    formats: Sequence[str],
    manifest: List[Dict[str, str]],
) -> None:
    fig, axes = plt.subplots(3, 3, figsize=(14, 12), constrained_layout=True)
    for axis, field in zip(axes.ravel(), CASE_PANEL_FIELDS):
        contour = plot_field_panel(axis, case, field, limits)
        if contour is not None:
            fig.colorbar(contour, ax=axis, shrink=0.82, label=FIELD_SPECS[field].label)
    fig.suptitle(f"{case.spec.display}: final hydrodynamic state, cycle {case.cycle}", fontsize=13)
    save_figure(
        fig,
        out_dir,
        f"{case.spec.key}_state_cycle_{case.cycle}",
        "Nine-panel final state map: density, pressure, Mach number, velocities, "
        "specific angular momentum, centrifugal support, temperature, and entropy.",
        manifest,
        formats,
    )


def plot_velocity_field(
    case: CaseData,
    out_dir: Path,
    limits: Dict[str, Tuple[float, float]],
    formats: Sequence[str],
    manifest: List[Dict[str, str]],
) -> None:
    fig, ax = plt.subplots(figsize=(8, 7), constrained_layout=True)
    density = masked_values(field_array(case, "density_log"), case.mask)
    vmin, vmax = limits["density_log"]
    bg = ax.contourf(case.R, case.z, density, levels=np.linspace(vmin, vmax, 81), cmap="inferno")
    fig.colorbar(bg, ax=ax, label=r"$\log_{10}\rho$")

    n_theta, n_r = case.arrays["r"].shape
    theta_stride = max(1, n_theta // 22)
    radial_stride = max(1, n_r // 30)
    v_R = case.fields["v_R"]
    v_z = case.fields["v_z"]
    speed = np.sqrt(v_R * v_R + v_z * v_z)
    u = np.where(case.mask, v_R / np.maximum(speed, 1.0e-30), np.nan)
    w = np.where(case.mask, v_z / np.maximum(speed, 1.0e-30), np.nan)
    ax.quiver(
        case.R[::theta_stride, ::radial_stride],
        case.z[::theta_stride, ::radial_stride],
        u[::theta_stride, ::radial_stride],
        w[::theta_stride, ::radial_stride],
        color="white",
        pivot="middle",
        scale=30,
        width=0.003,
        alpha=0.88,
    )
    add_reference_radii(ax, case.params, labels=True)
    ax.legend(frameon=False, loc="upper right")
    r_max = float(case.params.get("r_max", np.nanmax(case.arrays["r"])))
    ax.set_xlim(0.0, 150)
    ax.set_ylim(0.0, 150)
    ax.set_aspect("equal")
    ax.set_xlabel(r"$R = r\sin\theta$")
    ax.set_ylabel(r"$z = r\cos\theta$")
    ax.set_title(f"{case.spec.display}: density and normalized poloidal velocity")
    save_figure(
        fig,
        out_dir,
        f"{case.spec.key}_velocity_cycle_{case.cycle}",
        "Density background with normalized poloidal velocity vectors and reference radii.",
        manifest,
        formats,
    )


def trapz(y: np.ndarray, x: np.ndarray, axis: int = 0) -> np.ndarray:
    if hasattr(np, "trapezoid"):
        return np.trapezoid(y, x=x, axis=axis)
    return np.trapz(y, x=x, axis=axis)


def radial_mass_flux(case: CaseData) -> Tuple[np.ndarray, np.ndarray]:
    r_axis = case.arrays["r"][0, :]
    theta_axis = case.arrays["theta"][:, 0]
    integrand = case.arrays["density"] * case.arrays["v_r"] * np.sin(case.arrays["theta"])
    theta_factor = 2.0 * math.pi
    if theta_axis.min() >= -1.0e-10 and theta_axis.max() <= 0.5 * math.pi + 1.0e-3:
        theta_factor *= 2.0
    mdot = theta_factor * r_axis * r_axis * trapz(integrand, theta_axis, axis=0)
    return r_axis, mdot


def equator_index(case: CaseData) -> int:
    return int(np.argmax(case.arrays["theta"][:, 0]))


def sonic_radius(case: CaseData) -> float:
    idx = equator_index(case)
    r = case.arrays["r"][idx, :]
    mach = case.fields["mach"][idx, :]
    valid = np.isfinite(r) & np.isfinite(mach)
    r = r[valid]
    mach = mach[valid]
    if r.size < 2:
        return float("nan")
    offset = mach - 1.0
    crossings = np.where(offset[:-1] * offset[1:] <= 0.0)[0]
    if crossings.size == 0:
        return float("nan")
    i = crossings[0]
    x0, x1 = r[i], r[i + 1]
    y0, y1 = offset[i], offset[i + 1]
    if math.isclose(y0, y1):
        return float(x0)
    return float(x0 - y0 * (x1 - x0) / (y1 - y0))


def mass_flux_flatness(case: CaseData) -> float:
    _, mdot = radial_mass_flux(case)
    if mdot.size > 2 * GHOST_CELLS + 4:
        mdot = mdot[GHOST_CELLS:-GHOST_CELLS]
    data = finite_data(np.abs(mdot))
    if data.size < 2:
        return float("nan")
    mean = float(np.mean(data))
    if mean <= 0.0:
        return float("nan")
    return float(np.std(data) / mean)


def plot_profiles(
    case: CaseData,
    out_dir: Path,
    formats: Sequence[str],
    manifest: List[Dict[str, str]],
) -> None:
    idx = equator_index(case)
    r = case.arrays["r"][idx, :]
    density = case.arrays["density"][idx, :]
    pressure = case.arrays["pressure"][idx, :]
    v_r = case.arrays["v_r"][idx, :]
    v_phi = case.arrays["v_phi"][idx, :]
    mach = case.fields["mach"][idx, :]
    l_specific = case.fields["specific_angular_momentum"][idx, :]
    grad_l = case.fields["grad_l"][idx, :]
    support = case.fields["support_ratio"][idx, :]
    flux_r, mdot = radial_mass_flux(case)
    mdot_abs = np.abs(mdot)
    mdot_norm = mdot_abs / np.nanmedian(mdot_abs[np.isfinite(mdot_abs)])

    fig, axes = plt.subplots(2, 3, figsize=(14, 8), constrained_layout=True)
    ax = axes.ravel()

    ax[0].loglog(r, np.maximum(density, RHO_FLOOR), label=r"$\rho$")
    ax[0].loglog(r, np.maximum(pressure, P_FLOOR), label=r"$P$")
    ax[0].set_ylabel("Primitive state")
    ax[0].legend(frameon=False)

    ax[1].semilogx(r, v_r, label=r"$v_r$")
    ax[1].semilogx(r, v_phi, label=r"$v_\phi$")
    ax[1].axhline(0.0, color="0.25", linewidth=0.8)
    ax[1].set_ylabel("Velocity")
    ax[1].legend(frameon=False)

    ax[2].semilogx(r, mach, color="tab:red")
    ax[2].axhline(1.0, color="black", linestyle="--", linewidth=0.9)
    r_sonic = sonic_radius(case)
    if np.isfinite(r_sonic):
        ax[2].axvline(r_sonic, color="tab:blue", linestyle=":", linewidth=1.0)
    ax[2].set_ylabel("Mach number")

    ax[3].semilogx(r, l_specific, label=r"$l$")
    ax[3].semilogx(r, grad_l, label=r"$\partial l/\partial r$")
    ax[3].axhline(0.0, color="0.25", linewidth=0.8)
    ax[3].set_ylabel("Angular momentum")
    ax[3].legend(frameon=False)

    ax[4].semilogx(r, support, color="tab:purple")
    ax[4].axhline(1.0, color="black", linestyle="--", linewidth=0.9)
    ax[4].set_ylabel(r"$a_{\rm cent}/g$")

    ax[5].semilogx(flux_r, mdot_norm, color="tab:green")
    ax[5].axhline(1.0, color="black", linestyle="--", linewidth=0.9)
    ax[5].set_ylabel(r"$|\dot M(r)|/\mathrm{median}|\dot M|$")

    for axis in ax:
        axis.axvline(float(case.params["r_B"]), color="0.5", linestyle=":", linewidth=0.8)
        axis.axvline(1.5 * float(case.params["r_g"]), color="0.7", linestyle="-.", linewidth=0.8)
        axis.set_xlabel(r"$r$")

    fig.suptitle(f"{case.spec.display}: equatorial profiles and radial mass flux")
    save_figure(
        fig,
        out_dir,
        f"{case.spec.key}_profiles_cycle_{case.cycle}",
        "Equatorial radial profiles with sonic radius, angular momentum, centrifugal "
        "support, and normalized radial mass-flux residual.",
        manifest,
        formats,
    )


def diagnostic_path(case: CaseData) -> Path:
    return case.output_dir / "diagnostics" / "hydro_diagnostics.csv"


def read_diagnostics(case: CaseData) -> Optional[pd.DataFrame]:
    path = diagnostic_path(case)
    if not path.exists():
        return None
    data = pd.read_csv(path)
    if data.empty:
        return None
    return data


def plot_case_diagnostics(
    case: CaseData,
    out_dir: Path,
    formats: Sequence[str],
    manifest: List[Dict[str, str]],
) -> None:
    diag = read_diagnostics(case)
    if diag is None:
        return
    fig, axes = plt.subplots(2, 3, figsize=(14, 8), constrained_layout=True)
    ax = axes.ravel()
    time = diag["time"] if "time" in diag else diag["cycle"]
    xlabel = r"$t$" if "time" in diag else "cycle"

    ax[0].plot(time, diag["dt"], color="black")
    ax[0].set_ylabel(r"$\Delta t$")

    ax[1].semilogy(time, np.maximum(diag["max_mach"], 1.0e-30), color="tab:red")
    ax[1].set_ylabel("Maximum Mach number")

    mass = diag["total_mass"].to_numpy()
    mass_drift = mass / mass[0] - 1.0 if mass[0] != 0.0 else mass * np.nan
    ax[2].plot(time, mass_drift, color="tab:green")
    ax[2].set_ylabel("Relative mass drift")

    ax[3].plot(time, diag["inner_mass_flux"], label="inner", color="tab:blue")
    ax[3].plot(time, diag["outer_mass_flux"], label="outer", color="tab:orange")
    ax[3].set_ylabel("Mass flux")
    ax[3].legend(frameon=False)

    ax[4].semilogy(time, np.maximum(diag["min_density"], TINY), label=r"$\rho_{\min}$")
    ax[4].semilogy(time, np.maximum(diag["min_pressure"], TINY), label=r"$P_{\min}$")
    ax[4].set_ylabel("Floor proximity")
    ax[4].legend(frameon=False)

    floor_total = diag.get("floor_density_cells", 0) + diag.get("floor_pressure_cells", 0)
    ax[5].plot(time, floor_total, color="tab:purple")
    ax[5].set_ylabel("Floor-cell count")

    for axis in ax:
        axis.set_xlabel(xlabel)

    fig.suptitle(f"{case.spec.display}: numerical diagnostics")
    save_figure(
        fig,
        out_dir,
        f"{case.spec.key}_diagnostics",
        "Diagnostic time series for timestep, Mach number, mass drift, mass flux, "
        "floor proximity, and floor-cell counts.",
        manifest,
        formats,
    )


def plot_comparison_maps(
    cases: Sequence[CaseData],
    out_dir: Path,
    limits: Dict[str, Tuple[float, float]],
    formats: Sequence[str],
    manifest: List[Dict[str, str]],
) -> None:
    for field in COMPARISON_FIELDS:
        fig, axes = plt.subplots(1, len(cases), figsize=(4.2 * len(cases), 4.4), constrained_layout=True)
        axes_array = np.atleast_1d(axes)
        last_contour = None
        for axis, case in zip(axes_array, cases):
            last_contour = plot_field_panel(axis, case, field, limits, show_references=True)
            axis.set_title(f"{case.spec.display}\ncycle {case.cycle}")
        if last_contour is not None:
            fig.colorbar(
                last_contour,
                ax=axes_array.ravel().tolist(),
                shrink=0.78,
                label=FIELD_SPECS[field].label,
            )
        fig.suptitle(f"Final comparison: {FIELD_SPECS[field].label}")
        save_figure(
            fig,
            out_dir,
            f"comparison_{field}",
            f"Same-scale final {FIELD_SPECS[field].label} comparison across angular momentum cases.",
            manifest,
            formats,
        )


def plot_comparison_profiles(
    cases: Sequence[CaseData],
    out_dir: Path,
    formats: Sequence[str],
    manifest: List[Dict[str, str]],
) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(14, 8), constrained_layout=True)
    ax = axes.ravel()
    for case in cases:
        idx = equator_index(case)
        r = case.arrays["r"][idx, :]
        label = case.spec.display
        ax[0].loglog(r, np.maximum(case.arrays["density"][idx, :], RHO_FLOOR), label=label)
        ax[1].semilogx(r, case.fields["mach"][idx, :], label=label)
        ax[2].semilogx(r, case.arrays["v_phi"][idx, :], label=label)
        ax[3].semilogx(r, case.fields["specific_angular_momentum"][idx, :], label=label)
        ax[4].semilogx(r, case.fields["support_ratio"][idx, :], label=label)
        flux_r, mdot = radial_mass_flux(case)
        mdot_abs = np.abs(mdot)
        norm = np.nanmedian(mdot_abs[np.isfinite(mdot_abs)])
        if np.isfinite(norm) and norm > 0.0:
            ax[5].semilogx(flux_r, mdot_abs / norm, label=label)

    ax[0].set_ylabel(r"$\rho_{\rm eq}$")
    ax[1].set_ylabel(r"${\cal M}_{\rm eq}$")
    ax[1].axhline(1.0, color="black", linestyle="--", linewidth=0.9)
    ax[2].set_ylabel(r"$v_{\phi,\rm eq}$")
    ax[3].set_ylabel(r"$l_{\rm eq}$")
    ax[4].set_ylabel(r"$a_{\rm cent}/g$")
    ax[4].axhline(1.0, color="black", linestyle="--", linewidth=0.9)
    ax[5].set_ylabel(r"$|\dot M(r)|/\mathrm{median}|\dot M|$")
    ax[5].axhline(1.0, color="black", linestyle="--", linewidth=0.9)

    for axis in ax:
        axis.set_xlabel(r"$r$")
        axis.legend(frameon=False)

    fig.suptitle("Equatorial and mass-flux comparison across angular momentum cases")
    save_figure(
        fig,
        out_dir,
        "comparison_equatorial_profiles",
        "Overlaid final radial profiles for density, Mach number, azimuthal velocity, "
        "specific angular momentum, centrifugal support, and mass flux.",
        manifest,
        formats,
    )


def plot_comparison_diagnostics(
    cases: Sequence[CaseData],
    out_dir: Path,
    formats: Sequence[str],
    manifest: List[Dict[str, str]],
) -> None:
    diagnostics = [(case, read_diagnostics(case)) for case in cases]
    diagnostics = [(case, diag) for case, diag in diagnostics if diag is not None]
    if not diagnostics:
        return

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    ax = axes.ravel()
    for case, diag in diagnostics:
        time = diag["time"] if "time" in diag else diag["cycle"]
        label = case.spec.display
        ax[0].semilogy(time, np.maximum(diag["max_mach"], 1.0e-30), label=label)
        mass = diag["total_mass"].to_numpy()
        drift = mass / mass[0] - 1.0 if mass[0] != 0.0 else mass * np.nan
        ax[1].plot(time, drift, label=label)
        ax[2].plot(time, diag["inner_mass_flux"], label=label)
        floor_total = diag.get("floor_density_cells", 0) + diag.get("floor_pressure_cells", 0)
        ax[3].plot(time, floor_total, label=label)

    ax[0].set_ylabel("Maximum Mach number")
    ax[1].set_ylabel("Relative mass drift")
    ax[2].set_ylabel("Inner mass flux")
    ax[3].set_ylabel("Floor-cell count")
    for axis in ax:
        axis.set_xlabel(r"$t$")
        axis.legend(frameon=False)

    fig.suptitle("Diagnostics comparison across angular momentum cases")
    save_figure(
        fig,
        out_dir,
        "comparison_diagnostics",
        "Time-series comparison of maximum Mach number, relative mass drift, inner mass flux, "
        "and floor-cell counts.",
        manifest,
        formats,
    )


def summarize_case(case: CaseData) -> Dict[str, float | int | str]:
    density = case.arrays["density"]
    pressure = case.arrays["pressure"]
    mach = case.fields["mach"]
    diag = read_diagnostics(case)
    diag_last = diag.iloc[-1].to_dict() if diag is not None else {}
    row: Dict[str, float | int | str] = {
        "case": case.spec.key,
        "lambda": case.spec.lambda_value,
        "cycle": case.cycle,
        "snapshot": str(case.snapshot.relative_to(PROJECT_ROOT)),
        "density_min": float(np.nanmin(density)),
        "density_max": float(np.nanmax(density)),
        "pressure_min": float(np.nanmin(pressure)),
        "pressure_max": float(np.nanmax(pressure)),
        "max_mach_snapshot": float(np.nanmax(mach)),
        "sonic_radius_equator": sonic_radius(case),
        "mass_flux_relative_std": mass_flux_flatness(case),
        "nonfinite_cells_snapshot": int(
            np.count_nonzero(~np.isfinite(density))
            + np.count_nonzero(~np.isfinite(pressure))
            + np.count_nonzero(~np.isfinite(mach))
        ),
        "density_floor_cells_snapshot": int(np.count_nonzero(density <= 5.0 * RHO_FLOOR)),
        "pressure_floor_cells_snapshot": int(np.count_nonzero(pressure <= 5.0 * P_FLOOR)),
    }
    for key in (
        "time",
        "dt",
        "max_mach",
        "total_mass",
        "inner_mass_flux",
        "outer_mass_flux",
        "nonfinite_cells",
        "floor_density_cells",
        "floor_pressure_cells",
    ):
        if key in diag_last:
            row[f"diagnostic_{key}"] = diag_last[key]
    return row


def write_tables(
    cases: Sequence[CaseData],
    out_dir: Path,
    manifest: List[Dict[str, str]],
) -> None:
    ensure_dir(out_dir)
    summary = pd.DataFrame([summarize_case(case) for case in cases])
    summary.to_csv(out_dir / "final_visuals_case_summary.csv", index=False)
    pd.DataFrame(manifest).to_csv(out_dir / "final_visuals_manifest.csv", index=False)


def animation_sample(snapshots: Sequence[Path], max_frames: int) -> List[Path]:
    if len(snapshots) <= max_frames:
        return list(snapshots)
    idx = np.linspace(0, len(snapshots) - 1, max_frames).round().astype(int)
    return [snapshots[i] for i in sorted(set(idx))]


def frame_case_from_snapshot(case: CaseData, snapshot: Path) -> CaseData:
    frame = load_snapshot(snapshot)
    arrays = grid_arrays(frame)
    fields = derived_fields(arrays, case.params)
    mask = physical_mask(arrays)
    R, z = coordinates(arrays)
    return CaseData(
        spec=case.spec,
        output_dir=case.output_dir,
        snapshot=snapshot,
        cycle=cycle_from_path(snapshot),
        params=case.params,
        frame=frame,
        arrays=arrays,
        fields=fields,
        mask=mask,
        R=R,
        z=z,
    )


def make_case_animation(
    case: CaseData,
    out_dir: Path,
    max_frames: int,
    fps: int,
    global_limits: Dict[str, Tuple[float, float]],
    manifest: List[Dict[str, str]],
) -> None:
    if imageio is None:
        print("Skipping animations: imageio is not installed.")
        return
    snapshots = animation_sample(find_snapshots(case.output_dir), max_frames)
    if not snapshots:
        return

    sample_cases = [frame_case_from_snapshot(case, snapshot) for snapshot in snapshots]
    limits = compute_limits(sample_cases, ("density_log", "pressure_log", "mach_log", "angular_momentum"))
    if "angular_momentum" in global_limits:
        limits["angular_momentum"] = global_limits["angular_momentum"]
    frame_dir = ensure_dir(out_dir / f"_frames_{case.spec.key}")
    frame_paths: List[Path] = []
    fields = ("density_log", "pressure_log", "mach_log", "angular_momentum")

    try:
        for i, frame_case in enumerate(sample_cases):
            fig, axes = plt.subplots(2, 2, figsize=(10, 8), constrained_layout=True)
            for axis, field in zip(axes.ravel(), fields):
                contour = plot_field_panel(axis, frame_case, field, limits)
                if contour is not None:
                    fig.colorbar(contour, ax=axis, shrink=0.8, label=FIELD_SPECS[field].label)
            fig.suptitle(f"{case.spec.display}: evolution cycle {frame_case.cycle}")
            frame_path = frame_dir / f"frame_{i:04d}.png"
            fig.savefig(frame_path, bbox_inches="tight", dpi=120)
            plt.close(fig)
            frame_paths.append(frame_path)
        gif_path = out_dir / f"{case.spec.key}_evolution.gif"
        imageio.mimsave(gif_path, [imageio.imread(path) for path in frame_paths], fps=fps)
        manifest.append(
            {
                "figure": f"{case.spec.key}_evolution",
                "caption": "Four-panel GIF animation of density, pressure, Mach number, and "
                "specific angular momentum evolution.",
                "path_png": "",
                "path_pdf": "",
                "path_gif": report_path(gif_path),
                "frames": len(frame_paths),
                "fps": fps,
            }
        )
    finally:
        shutil.rmtree(frame_dir, ignore_errors=True)


def build_visuals(
    cases: Sequence[CaseData],
    out_dir: Path,
    formats: Sequence[str],
    animations: bool,
    max_animation_frames: int,
    animation_fps: int,
) -> None:
    ensure_dir(out_dir)
    set_academic_style()
    manifest: List[Dict[str, str]] = []
    limits = compute_limits(cases, set(CASE_PANEL_FIELDS) | set(COMPARISON_FIELDS) | {"grad_l"})

    for case in cases:
        case_dir = ensure_dir(out_dir / case.spec.key)
        plot_case_state(case, case_dir, limits, formats, manifest)
        plot_velocity_field(case, case_dir, limits, formats, manifest)
        plot_profiles(case, case_dir, formats, manifest)
        plot_case_diagnostics(case, case_dir, formats, manifest)
        if animations:
            make_case_animation(
                case,
                case_dir,
                max_animation_frames,
                animation_fps,
                limits,
                manifest,
            )

    comparison_dir = ensure_dir(out_dir / "comparison")
    plot_comparison_maps(cases, comparison_dir, limits, formats, manifest)
    plot_comparison_profiles(cases, comparison_dir, formats, manifest)
    plot_comparison_diagnostics(cases, comparison_dir, formats, manifest)
    write_tables(cases, out_dir, manifest)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--study-dir",
        type=Path,
        default=default_study_dir(),
        help="Directory containing lambda case folders. Default: build/output/study if present.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=BUILD_DIR / "figures" / "final_visuals",
        help="Output directory for final figures and tables.",
    )
    parser.add_argument(
        "--cases",
        default="all",
        help="Comma-separated cases, for example lambda_0,lambda_1,lambda_2p5,lambda_4,lambda_5.",
    )
    parser.add_argument(
        "--cycle",
        default="latest",
        help="Cycle to visualize, or 'latest'.",
    )
    parser.add_argument(
        "--formats",
        default="png,pdf",
        help="Figure formats to write: png,pdf or one of them.",
    )
    parser.add_argument(
        "--animations",
        action="store_true",
        help="Also write one four-panel GIF animation per lambda case.",
    )
    parser.add_argument(
        "--max-animation-frames",
        type=int,
        default=80,
        help="Maximum frames per case when --animations is enabled.",
    )
    parser.add_argument(
        "--animation-fps",
        type=int,
        default=6,
        help="Frames per second for GIF output when --animations is enabled.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print selected cases and snapshots without creating figures.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    selected_specs = parse_cases(args.cases)
    formats = parse_formats(args.formats)
    cases: List[CaseData] = []

    for spec in selected_specs:
        output_dir = resolve_output_dir(args.study_dir, spec)
        if not output_dir.exists():
            print(f"Skipping {spec.display}: missing directory {output_dir}")
            continue
        snapshots = find_snapshots(output_dir)
        if not snapshots:
            print(f"Skipping {spec.display}: no grid snapshots in {output_dir}")
            continue
        selected_snapshot = select_snapshot(output_dir, args.cycle)
        print(f"{spec.display}: {selected_snapshot.relative_to(PROJECT_ROOT)}")
        if not args.dry_run:
            cases.append(load_case(spec, args.study_dir, args.cycle))

    if args.dry_run:
        return
    if not cases:
        raise SystemExit("No usable lambda cases were found.")

    build_visuals(
        cases=cases,
        out_dir=args.out_dir,
        formats=formats,
        animations=args.animations,
        max_animation_frames=max(1, args.max_animation_frames),
        animation_fps=max(1, args.animation_fps),
    )
    print(f"Wrote final visualization products to {args.out_dir}")


if __name__ == "__main__":
    main()
