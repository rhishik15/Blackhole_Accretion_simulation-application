#!/usr/bin/env python3
"""Shared analysis utilities for XRDSpherical hydro validation."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Dict, Iterable, Tuple

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = PROJECT_ROOT / "build"
DEFAULT_OUTPUT_DIR = BUILD_DIR / "output"

GAMMA = 4.0 / 3.0
GAMMA_M1 = GAMMA - 1.0
G_CONST = 1.0
RHO_FLOOR = 1.0e-6
P_FLOOR = 1.0e-6
PI = math.pi
GHOST_CELLS = 3
G_CGS = 6.67430e-8
C_CGS = 2.99792458e10
MSUN_CGS = 1.98847e33


def read_params(path: Path | str | None = None) -> Dict[str, float | int | str]:
    params_path = Path(path) if path is not None else PROJECT_ROOT / "params.txt"
    params: Dict[str, float | int | str] = {
        "M_bh": 1.0,
        "rho_inf": 1.0,
        "cs_inf": 0.1,
        "lambda_bondi": 0.25,
        "lambda_angular_momentum": 0.0,
        "N_r": 128,
        "N_theta": 64,
        "r_min": 3.1,
        "r_max": 250.0,
        "log_grid": 1,
        "output_dir": "output",
        "physical_bh_mass_msun": 10.0,
        "time_unit_seconds": 0.0,
    }

    if not params_path.exists():
        return derived_params(params)

    with params_path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            if len(parts) != 2:
                continue
            key, value_text = parts
            params[key] = parse_value(value_text)

    return derived_params(params)


def parse_value(text: str) -> float | int | str:
    try:
        value = float(text)
    except ValueError:
        return text
    if value.is_integer():
        return int(value)
    return value


def derived_params(params: Dict[str, float | int | str]) -> Dict[str, float | int | str]:
    M = float(params.get("M_bh", 1.0))
    cs_inf = float(params.get("cs_inf", 0.1))
    rho_inf = float(params.get("rho_inf", 1.0))
    lambda_bondi = float(params.get("lambda_bondi", 0.25))

    r_g = 2.0 * G_CONST * M
    r_B = G_CONST * M / (cs_inf * cs_inf)
    params["r_g"] = r_g
    params["r_B"] = r_B
    params["R_ms"] = 3.0 * r_g
    params["R_out"] = 5.0 * r_B
    params["M_dot_bondi"] = (
        4.0
        * PI
        * lambda_bondi
        * rho_inf
        * (G_CONST * M)
        * (G_CONST * M)
        / (cs_inf * cs_inf * cs_inf)
    )
    if float(params.get("time_unit_seconds", 0.0)) <= 0.0:
        mass_msun = float(params.get("physical_bh_mass_msun", 10.0))
        params["time_unit_seconds"] = (
            G_CGS * mass_msun * MSUN_CGS / (C_CGS * C_CGS * C_CGS)
        )
    params["gamma"] = GAMMA
    return params


def output_dir_from_params(params: Dict[str, float | int | str]) -> Path:
    configured = Path(str(params.get("output_dir", "output")))
    if configured.is_absolute():
        return configured
    return BUILD_DIR / configured


def cycle_from_path(path: Path | str) -> int:
    match = re.search(r"grid_cycle_(\d+)", Path(path).stem)
    return int(match.group(1)) if match else -1


def find_snapshots(output_dir: Path | None = None) -> list[Path]:
    base = output_dir if output_dir is not None else DEFAULT_OUTPUT_DIR
    return sorted(base.glob("grid_cycle_*.csv"), key=cycle_from_path)


def latest_snapshot(output_dir: Path | None = None) -> Path:
    snapshots = find_snapshots(output_dir)
    if not snapshots:
        base = output_dir if output_dir is not None else DEFAULT_OUTPUT_DIR
        raise FileNotFoundError(f"No grid_cycle_*.csv files found in {base}")
    return snapshots[-1]


def load_snapshot(path: Path | str) -> pd.DataFrame:
    required = {
        "r",
        "theta",
        "density",
        "v_r",
        "v_theta",
        "v_phi",
        "pressure",
    }
    df = pd.read_csv(path)
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"{path} is missing required columns: {missing}")
    return df.sort_values(["theta", "r"]).reset_index(drop=True)


def grid_shape(df: pd.DataFrame) -> Tuple[int, int]:
    n_r = df["r"].nunique()
    n_theta = df["theta"].nunique()
    if n_r * n_theta != len(df):
        raise ValueError("Snapshot does not form a complete r-theta grid")
    return int(n_theta), int(n_r)


def grid_arrays(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    n_theta, n_r = grid_shape(df)
    arrays = {}
    for column in df.columns:
        if pd.api.types.is_numeric_dtype(df[column]):
            arrays[column] = df[column].to_numpy().reshape(n_theta, n_r)
    return arrays


def coordinates(arrays: Dict[str, np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
    r = arrays["r"]
    theta = arrays["theta"]
    R = r * np.sin(theta)
    z = r * np.cos(theta)
    return R, z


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


def derived_fields(arrays: Dict[str, np.ndarray]) -> Dict[str, np.ndarray]:
    density = np.maximum(arrays["density"], RHO_FLOOR)
    pressure = np.maximum(arrays["pressure"], P_FLOOR)
    v_r = arrays["v_r"]
    v_theta = arrays["v_theta"]
    v_phi = arrays["v_phi"]
    r = arrays["r"]
    theta = arrays["theta"]

    speed = np.sqrt(v_r * v_r + v_theta * v_theta + v_phi * v_phi)
    sound_speed = np.sqrt(GAMMA * pressure / density)
    mach = speed / np.maximum(sound_speed, 1.0e-30)
    temperature = pressure / density
    entropy = pressure / np.power(density, GAMMA)
    specific_l = v_phi * r * np.sin(theta)

    v_R = v_r * np.sin(theta) + v_theta * np.cos(theta)
    v_z = v_r * np.cos(theta) - v_theta * np.sin(theta)

    return {
        "speed": speed,
        "sound_speed": sound_speed,
        "mach": mach,
        "temperature": temperature,
        "entropy": entropy,
        "specific_angular_momentum": specific_l,
        "v_R": v_R,
        "v_z": v_z,
    }


def bernoulli_residual(
    v: float,
    r: float,
    r_g: float,
    M: float,
    K: float,
    mdot_over_4pi: float,
    B_inf: float,
) -> float:
    rho = mdot_over_4pi / (r * r * abs(v))
    cs2 = GAMMA * K * rho ** GAMMA_M1
    phi = -(G_CONST * M) / (r - r_g)
    return 0.5 * v * v + cs2 / GAMMA_M1 + phi - B_inf


def bondi_state(r_values: Iterable[float], params: Dict[str, float | int | str]) -> pd.DataFrame:
    M = float(params["M_bh"])
    r_g = float(params["r_g"])
    rho_inf = float(params["rho_inf"])
    cs_inf = float(params["cs_inf"])
    lambda_bondi = float(params["lambda_bondi"])

    r_B = G_CONST * M / (cs_inf * cs_inf)
    mdot_over_4pi = (
        lambda_bondi
        * rho_inf
        * (G_CONST * M)
        * (G_CONST * M)
        / (cs_inf * cs_inf * cs_inf)
    )
    P_inf = rho_inf * cs_inf * cs_inf / GAMMA
    K = P_inf / rho_inf ** GAMMA
    B_inf = cs_inf * cs_inf / GAMMA_M1

    rows = []
    for r in np.asarray(list(r_values), dtype=float):
        if r <= 1.5 * r_g:
            rows.append((r, RHO_FLOOR, 0.0, P_FLOOR, 0.0))
            continue

        v_freefall = math.sqrt(max(0.0, 2.0 * G_CONST * M / (r - r_g)))
        if r > r_B:
            v_lo, v_hi = 1.0e-12, cs_inf
        else:
            v_lo, v_hi = 1.0e-10, max(v_freefall, 1.0e-10)

        f_lo = bernoulli_residual(v_lo, r, r_g, M, K, mdot_over_4pi, B_inf)
        f_hi = bernoulli_residual(v_hi, r, r_g, M, K, mdot_over_4pi, B_inf)

        if f_lo * f_hi > 0.0:
            rho = max(rho_inf * (r_B / r) ** 1.5, RHO_FLOOR)
            v_mid = mdot_over_4pi / (r * r * rho)
        else:
            v_mid = 0.5 * (v_lo + v_hi)
            for _ in range(50):
                v_mid = 0.5 * (v_lo + v_hi)
                f_mid = bernoulli_residual(
                    v_mid, r, r_g, M, K, mdot_over_4pi, B_inf
                )
                if f_mid * f_lo < 0.0:
                    v_hi = v_mid
                    f_hi = f_mid
                else:
                    v_lo = v_mid
                    f_lo = f_mid
                if abs(v_hi - v_lo) < 1.0e-14 * max(abs(v_mid), 1.0e-30):
                    break

            rho = max(mdot_over_4pi / (r * r * v_mid), RHO_FLOOR)

        pressure = K * rho ** GAMMA
        sound_speed = math.sqrt(GAMMA * pressure / rho)
        rows.append((r, rho, -v_mid, pressure, sound_speed))

    return pd.DataFrame(rows, columns=["r", "rho", "v_r", "pressure", "cs"])


def relative_error(numerical: np.ndarray, reference: np.ndarray) -> np.ndarray:
    return np.abs(numerical - reference) / (np.abs(reference) + 1.0e-30)


def ensure_dir(path: Path | str) -> Path:
    out = Path(path)
    out.mkdir(parents=True, exist_ok=True)
    return out


def set_academic_style() -> None:
    import matplotlib.pyplot as plt

    plt.rcParams.update(
        {
            "figure.dpi": 140,
            "savefig.dpi": 300,
            "font.family": "serif",
            "font.size": 11,
            "axes.labelsize": 11,
            "axes.titlesize": 12,
            "legend.fontsize": 9,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linewidth": 0.5,
        }
    )
