#!/usr/bin/env python3
"""Dash localhost dashboard for XRDSpherical CSV outputs."""

from __future__ import annotations

import math
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.interpolate import griddata

try:
    import plotly.graph_objects as go
    from dash import Dash, Input, Output, State, dcc, html
    from plotly.subplots import make_subplots
except ImportError as exc:  # pragma: no cover - exercised by runtime setup
    raise SystemExit(
        "Dash and Plotly are required. Install them with: "
        "python3 -m pip install -r requirements.txt"
    ) from exc


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from analysis_utils import (  # noqa: E402
    BUILD_DIR,
    P_FLOOR,
    RHO_FLOOR,
    coordinates,
    cycle_from_path,
    derived_fields,
    find_snapshots,
    grid_arrays,
    load_snapshot,
    output_dir_from_params,
    physical_mask,
    read_params,
)


PLOT_BG = "#f8fafc"
PAPER_BG = "#ffffff"
TEXT = "#050816"
MUTED = "#334155"
ACCENT = "#2563eb"
GRID = "rgba(15,23,42,0.16)"
PANEL = "#f8fafc"
BORDER = "#d7dee8"
FONT_FAMILY = (
    '"Avenir Next", "SF Pro Text", Inter, ui-sans-serif, system-ui, '
    '-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'
)
MAX_COMPARE_CASES = 4
MAP_RESOLUTION = 320
TAB_STYLE = {
    "background": "#eef3f8",
    "border": f"1px solid {BORDER}",
    "color": MUTED,
    "fontFamily": FONT_FAMILY,
    "fontSize": "14px",
    "fontWeight": 600,
    "padding": "12px 8px",
    "whiteSpace": "nowrap",
}
SELECTED_TAB_STYLE = {
    "background": "#ffffff",
    "border": f"1px solid {BORDER}",
    "borderTop": f"2px solid {ACCENT}",
    "color": TEXT,
    "fontFamily": FONT_FAMILY,
    "fontSize": "14px",
    "fontWeight": 700,
    "padding": "11px 8px 12px",
    "whiteSpace": "nowrap",
}


FIELD_OPTIONS: dict[str, dict[str, Any]] = {
    "density": {"label": "density", "log": True},
    "pressure": {"label": "pressure", "log": True},
    "mach": {"label": "Mach number", "log": True},
    "temperature": {"label": "temperature P/rho", "log": True},
    "entropy": {"label": "entropy P/rho^gamma", "log": True},
    "v_r": {"label": "radial velocity", "log": False},
    "v_phi": {"label": "azimuthal velocity", "log": False},
    "specific_angular_momentum": {"label": "specific angular momentum", "log": False},
    "ang_mom_gradient_r": {"label": "angular momentum gradient", "log": False},
    "centrifugal_support": {"label": "centrifugal support", "log": True},
}

EVOLUTION_FRAME_OPTIONS = [
    {"label": "last 12 snapshots", "value": 12},
    {"label": "last 24 snapshots", "value": 24},
    {"label": "last 48 snapshots", "value": 48},
]
EVOLUTION_STRIDE_OPTIONS = [
    {"label": "every snapshot", "value": 1},
    {"label": "every 2nd", "value": 2},
    {"label": "every 5th", "value": 5},
    {"label": "every 10th", "value": 10},
]
EVOLUTION_SPEED_OPTIONS = [
    {"label": "0.5x", "value": 0.5},
    {"label": "1x", "value": 1.0},
    {"label": "2x", "value": 2.0},
    {"label": "4x", "value": 4.0},
    {"label": "8x", "value": 8.0},
]


def _style_graph(fig: go.Figure) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor=PAPER_BG,
        plot_bgcolor=PLOT_BG,
        font={"family": FONT_FAMILY, "color": TEXT, "size": 12},
        margin={"l": 58, "r": 28, "t": 92, "b": 56},
        title={"font": {"size": 16}, "x": 0.0, "xanchor": "left"},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.12,
            "xanchor": "left",
            "x": 0.0,
        },
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID)
    return fig


def empty_figure(message: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font={"color": MUTED, "size": 14},
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _style_graph(fig)


def safe_stat(path: Path) -> tuple[int, int]:
    try:
        stat = path.stat()
    except OSError:
        return (0, 0)
    return (stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=12)
def _read_snapshot_cached(path_text: str, mtime_ns: int, size: int) -> pd.DataFrame:
    del mtime_ns, size
    return load_snapshot(Path(path_text))


def read_snapshot(path: Path) -> pd.DataFrame:
    mtime_ns, size = safe_stat(path)
    return _read_snapshot_cached(str(path), mtime_ns, size)


@lru_cache(maxsize=16)
def _read_csv_cached(path_text: str, mtime_ns: int, size: int) -> pd.DataFrame:
    del mtime_ns, size
    return pd.read_csv(path_text)


def read_csv_if_exists(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    try:
        mtime_ns, size = safe_stat(path)
        return _read_csv_cached(str(path), mtime_ns, size)
    except (OSError, pd.errors.EmptyDataError, pd.errors.ParserError, ValueError):
        return None


def unique_paths(paths: list[Path]) -> list[Path]:
    seen: set[Path] = set()
    out: list[Path] = []
    for path in paths:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        out.append(path)
    return out


def discover_cases() -> list[dict[str, str]]:
    params = read_params()
    candidates = [
        output_dir_from_params(params),
        BUILD_DIR / "output",
    ]
    study_root = BUILD_DIR / "output" / "study"
    if study_root.exists():
        candidates.extend(sorted(path for path in study_root.iterdir() if path.is_dir()))

    cases: list[dict[str, str]] = []
    for path in unique_paths(candidates):
        if find_snapshots(path):
            label = path.relative_to(PROJECT_ROOT).as_posix()
            cases.append({"label": label, "value": str(path)})
    return cases


def discover_xray_products() -> list[dict[str, str]]:
    products: list[Path] = []
    for root in sorted(BUILD_DIR.glob("xray_lags*")):
        if not root.is_dir():
            continue
        products.extend(path.parent for path in root.glob("**/photon_events.csv"))

    options: list[dict[str, str]] = []
    for path in unique_paths(products):
        label = path.relative_to(PROJECT_ROOT).as_posix()
        options.append({"label": label, "value": str(path)})
    return options


def snapshot_options(case_path: str | None) -> list[dict[str, str]]:
    if not case_path:
        return []
    snapshots = find_snapshots(Path(case_path))
    return [
        {"label": f"cycle {cycle_from_path(path):d}", "value": str(path)}
        for path in reversed(snapshots)
    ]


def latest_readable_snapshot(case_path: str | None) -> Path | None:
    if not case_path:
        return None
    for path in reversed(find_snapshots(Path(case_path))):
        try:
            read_snapshot(path)
            return path
        except (OSError, ValueError, pd.errors.EmptyDataError, pd.errors.ParserError):
            continue
    return None


def load_bundle(snapshot_path: str | None) -> dict[str, Any] | None:
    if not snapshot_path:
        return None
    path = Path(snapshot_path)
    try:
        df = read_snapshot(path)
        arrays = grid_arrays(df)
    except (OSError, ValueError, pd.errors.EmptyDataError, pd.errors.ParserError):
        return None

    params = read_params()
    fields = derived_fields(arrays)
    R, z = coordinates(arrays)
    mask = physical_mask(arrays)
    add_dashboard_fields(arrays, fields, params)
    return {
        "path": path,
        "df": df,
        "arrays": arrays,
        "fields": fields,
        "R": R,
        "z": z,
        "mask": mask,
        "params": params,
    }


def add_dashboard_fields(
    arrays: dict[str, np.ndarray],
    fields: dict[str, np.ndarray],
    params: dict[str, float | int | str],
) -> None:
    density = np.maximum(arrays["density"], RHO_FLOOR)
    pressure = np.maximum(arrays["pressure"], P_FLOOR)
    r = arrays["r"]
    theta = arrays["theta"]
    v_phi = arrays["v_phi"]

    fields["density"] = density
    fields["pressure"] = pressure
    fields["v_r"] = arrays["v_r"]
    fields["v_phi"] = v_phi
    if "specific_angular_momentum" in arrays:
        fields["specific_angular_momentum"] = arrays["specific_angular_momentum"]
    else:
        fields["specific_angular_momentum"] = v_phi * r * np.sin(theta)

    if "ang_mom_gradient_r" in arrays:
        fields["ang_mom_gradient_r"] = arrays["ang_mom_gradient_r"]
    else:
        r_axis = r[0, :]
        fields["ang_mom_gradient_r"] = np.gradient(
            fields["specific_angular_momentum"], r_axis, axis=1, edge_order=1
        )

    M = float(params.get("M_bh", 1.0))
    r_g = float(params.get("r_g", 2.0 * M))
    gravity = M / np.maximum((r - r_g) * (r - r_g), 1.0e-30)
    centrifugal = v_phi * v_phi / np.maximum(r, 1.0e-30)
    fields["centrifugal_support"] = centrifugal / np.maximum(gravity, 1.0e-30)
    fields["mass_flux"] = 4.0 * math.pi * r * r * density * arrays["v_r"]


def finite_values(values: np.ndarray) -> np.ndarray:
    finite = values[np.isfinite(values)]
    return finite if finite.size else np.array([], dtype=float)


def displayed_field(bundle: dict[str, Any], key: str) -> tuple[np.ndarray, str]:
    fields = bundle["fields"]
    values = fields.get(key)
    if values is None:
        values = bundle["arrays"].get(key)
    if values is None:
        return np.full_like(bundle["arrays"]["r"], np.nan), key

    label = FIELD_OPTIONS.get(key, {"label": key, "log": False})["label"]
    if FIELD_OPTIONS.get(key, {}).get("log", False):
        values = np.where(np.isfinite(values) & (values > 0.0), np.log10(values), np.nan)
        label = f"log10 {label}"
    return values, label


def radius_mask(bundle: dict[str, Any], radius_range: list[float] | tuple[float, float] | None) -> np.ndarray:
    r = bundle["arrays"]["r"]
    if not radius_range or len(radius_range) != 2:
        return np.ones_like(r, dtype=bool)
    lo, hi = sorted(float(v) for v in radius_range)
    return (r >= lo) & (r <= hi)


def theta_limits(bundle: dict[str, Any], mask: np.ndarray) -> tuple[float, float]:
    theta = bundle["arrays"]["theta"][mask]
    if theta.size == 0:
        theta = bundle["arrays"]["theta"].ravel()
    return float(np.nanmin(theta)), float(np.nanmax(theta))


def reference_radii(params: dict[str, float | int | str]) -> list[tuple[str, float]]:
    return [
        ("r_g", float(params.get("r_g", 2.0))),
        ("1.5 r_g", 1.5 * float(params.get("r_g", 2.0))),
        ("r_B", float(params.get("r_B", 100.0))),
    ]


def add_reference_radii(
    fig: go.Figure,
    params: dict[str, float | int | str],
    theta_range: tuple[float, float],
) -> None:
    theta = np.linspace(theta_range[0], theta_range[1], 240)
    for name, radius in reference_radii(params):
        if not np.isfinite(radius) or radius <= 0.0:
            continue
        fig.add_trace(
            go.Scatter(
                x=radius * np.sin(theta),
                y=radius * np.cos(theta),
                mode="lines",
                name=name,
                line={"width": 1, "dash": "dot"},
                hoverinfo="skip",
            )
        )


def interpolate_to_rz(
    bundle: dict[str, Any],
    values: np.ndarray,
    mask: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    if np.count_nonzero(mask) < 4:
        return None

    R = bundle["R"][mask]
    z = bundle["z"][mask]
    samples = values[mask]
    finite = np.isfinite(R) & np.isfinite(z) & np.isfinite(samples)
    if np.count_nonzero(finite) < 4:
        return None

    R = R[finite]
    z = z[finite]
    samples = samples[finite]
    x_min, x_max = float(np.nanmin(R)), float(np.nanmax(R))
    y_min, y_max = float(np.nanmin(z)), float(np.nanmax(z))
    x_span = max(x_max - x_min, 1.0e-12)
    y_span = max(y_max - y_min, 1.0e-12)
    nx = MAP_RESOLUTION
    ny = int(np.clip(MAP_RESOLUTION * y_span / x_span, 120, MAP_RESOLUTION))

    x_grid = np.linspace(x_min, x_max, nx)
    y_grid = np.linspace(y_min, y_max, ny)
    X, Y = np.meshgrid(x_grid, y_grid)
    points = np.column_stack((R, z))

    try:
        smooth = griddata(points, samples, (X, Y), method="linear")
        nearest = griddata(points, samples, (X, Y), method="nearest")
    except Exception:
        return None

    r_values = bundle["arrays"]["r"][mask]
    theta_values = bundle["arrays"]["theta"][mask]
    r_min, r_max = float(np.nanmin(r_values)), float(np.nanmax(r_values))
    theta_min, theta_max = float(np.nanmin(theta_values)), float(np.nanmax(theta_values))
    rr = np.sqrt(X * X + Y * Y)
    theta = np.arctan2(X, Y)
    domain = (
        (rr >= r_min)
        & (rr <= r_max)
        & (theta >= theta_min)
        & (theta <= theta_max)
    )
    Z = np.where(np.isfinite(smooth), smooth, nearest)
    Z = np.where(domain, Z, np.nan)
    return x_grid, y_grid, Z


def smooth_map_trace(
    bundle: dict[str, Any],
    values: np.ndarray,
    label: str,
    mask: np.ndarray,
    showscale: bool = True,
    cmin: float | None = None,
    cmax: float | None = None,
    name: str | None = None,
) -> go.BaseTraceType:
    interpolated = interpolate_to_rz(bundle, values, mask)
    if interpolated is not None:
        x_grid, y_grid, z_grid = interpolated
        return go.Contour(
            x=x_grid,
            y=y_grid,
            z=z_grid,
            name=name or label,
            colorscale="Turbo",
            zmin=cmin,
            zmax=cmax,
            ncontours=64,
            contours={"coloring": "heatmap", "showlines": False},
            line_smoothing=0.85,
            connectgaps=False,
            colorbar={"title": label},
            showscale=showscale,
            hovertemplate=(
                "R=%{x:.4g}<br>z=%{y:.4g}<br>"
                f"{label}=%{{z:.4g}}<extra></extra>"
            ),
        )

    return go.Scattergl(
        x=bundle["R"][mask],
        y=bundle["z"][mask],
        mode="markers",
        marker={
            "size": 4,
            "color": values[mask],
            "colorscale": "Turbo",
            "cmin": cmin,
            "cmax": cmax,
            "showscale": showscale,
            "colorbar": {"title": label},
        },
        name=name or label,
    )


def make_state_map(
    bundle: dict[str, Any] | None,
    field_key: str,
    radius_range: list[float] | None,
) -> go.Figure:
    if bundle is None:
        return empty_figure("No readable hydro snapshot selected")

    values, label = displayed_field(bundle, field_key)
    mask = bundle["mask"] & radius_mask(bundle, radius_range) & np.isfinite(values)
    if not np.any(mask):
        return empty_figure(f"No finite cells for {label}")

    fig = go.Figure()
    fig.add_trace(smooth_map_trace(bundle, values, label, mask))
    add_velocity_vectors(fig, bundle, mask)
    add_reference_radii(fig, bundle["params"], theta_limits(bundle, mask))
    cycle = cycle_from_path(bundle["path"])
    fig.update_layout(
        title=f"Live State - cycle {cycle:d}",
        xaxis_title="cylindrical R",
        yaxis_title="z",
    )
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    return _style_graph(fig)


def add_velocity_vectors(fig: go.Figure, bundle: dict[str, Any], mask: np.ndarray) -> None:
    arrays = bundle["arrays"]
    fields = bundle["fields"]
    R = bundle["R"]
    z = bundle["z"]
    n_theta, n_r = arrays["r"].shape
    theta_step = max(1, n_theta // 20)
    r_step = max(1, n_r // 28)
    sel = np.zeros_like(mask, dtype=bool)
    sel[::theta_step, ::r_step] = True
    sel &= mask
    if not np.any(sel):
        return

    u = fields["v_R"][sel]
    w = fields["v_z"][sel]
    norm = np.sqrt(u * u + w * w)
    finite = np.isfinite(norm) & (norm > 0.0)
    if not np.any(finite):
        return

    r_values = arrays["r"][mask]
    length = 0.035 * max(float(np.nanmax(r_values) - np.nanmin(r_values)), 1.0)
    x0 = R[sel][finite]
    y0 = z[sel][finite]
    x1 = x0 + length * u[finite] / norm[finite]
    y1 = y0 + length * w[finite] / norm[finite]

    xs: list[float | None] = []
    ys: list[float | None] = []
    for a, b, c, d in zip(x0, y0, x1, y1):
        xs.extend([float(a), float(c), None])
        ys.extend([float(b), float(d), None])
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines",
            name="poloidal velocity",
            line={"color": "rgba(15,23,42,0.52)", "width": 1},
            hoverinfo="skip",
        )
    )


def theta_indices(bundle: dict[str, Any], requested: int | float | None) -> tuple[int, int]:
    theta = bundle["arrays"]["theta"][:, 0]
    selected = int(requested or 0)
    selected = max(0, min(selected, len(theta) - 1))
    equator = int(np.argmin(np.abs(theta - 0.5 * math.pi)))
    return equator, selected


def sonic_radius(r: np.ndarray, mach: np.ndarray) -> float | None:
    finite = np.isfinite(r) & np.isfinite(mach)
    r = r[finite]
    mach = mach[finite]
    if r.size < 2:
        return None
    diff = mach - 1.0
    crossings = np.where(diff[:-1] * diff[1:] <= 0.0)[0]
    if crossings.size == 0:
        return None
    i = int(crossings[0])
    denom = diff[i + 1] - diff[i]
    if abs(denom) < 1.0e-30:
        return float(r[i])
    frac = -diff[i] / denom
    return float(r[i] + frac * (r[i + 1] - r[i]))


def make_profiles(
    bundle: dict[str, Any] | None,
    theta_index: int | float | None,
    radius_range: list[float] | None,
) -> go.Figure:
    if bundle is None:
        return empty_figure("No readable hydro snapshot selected")

    equator, selected = theta_indices(bundle, theta_index)
    arrays = bundle["arrays"]
    fields = bundle["fields"]
    r = arrays["r"][selected, :]
    eq_r = arrays["r"][equator, :]
    rsel = np.ones_like(r, dtype=bool)
    r_lo = float(np.nanmin(r))
    r_hi = float(np.nanmax(r))
    if radius_range and len(radius_range) == 2:
        lo, hi = sorted(float(v) for v in radius_range)
        r_lo = max(r_lo, lo)
        r_hi = min(r_hi, hi)
        rsel &= (r >= r_lo) & (r <= r_hi)
    if not np.any(rsel):
        rsel = np.ones_like(r, dtype=bool)
        r_lo = float(np.nanmin(r))
        r_hi = float(np.nanmax(r))
    x_log_range = [math.log10(max(r_lo, 1.0e-30)), math.log10(max(r_hi, r_lo * 1.0001))]

    labels = [
        ("density", "rho"),
        ("pressure", "P"),
        ("mach", "Mach"),
        ("temperature", "P/rho"),
        ("entropy", "entropy"),
        ("v_r", "v_r"),
        ("v_phi", "v_phi"),
        ("specific_angular_momentum", "l"),
        ("ang_mom_gradient_r", "dl/dr"),
        ("mass_flux", "4 pi r^2 rho v_r"),
    ]
    fig = make_subplots(
        rows=5,
        cols=2,
        subplot_titles=[label for _, label in labels],
        horizontal_spacing=0.08,
        vertical_spacing=0.08,
    )
    for idx, (key, label) in enumerate(labels):
        row = idx // 2 + 1
        col = idx % 2 + 1
        y = fields[key][selected, :]
        eq_y = fields[key][equator, :]
        fig.add_trace(
            go.Scatter(
                x=r[rsel],
                y=y[rsel],
                mode="lines",
                name=f"theta index {selected}",
                line={"color": ACCENT},
                showlegend=idx == 0,
            ),
            row=row,
            col=col,
        )
        fig.add_trace(
            go.Scatter(
                x=eq_r[rsel],
                y=eq_y[rsel],
                mode="lines",
                name="equator",
                line={"color": "#f59e0b", "dash": "dot"},
                showlegend=idx == 0,
            ),
            row=row,
            col=col,
        )
        if key in {"density", "pressure", "mach", "temperature", "entropy"}:
            fig.update_yaxes(type="log", row=row, col=col)

    selected_sonic = sonic_radius(r, fields["mach"][selected, :])
    for _, radius in reference_radii(bundle["params"]):
        if radius < r_lo or radius > r_hi:
            continue
        for row in range(1, 6):
            for col in range(1, 3):
                fig.add_vline(
                    x=radius,
                    line_width=1,
                    line_dash="dot",
                    line_color="rgba(15,23,42,0.28)",
                    row=row,
                    col=col,
                )
    if selected_sonic is not None:
        draw_sonic = r_lo <= selected_sonic <= r_hi
        for row in range(1, 6):
            for col in range(1, 3):
                if draw_sonic:
                    fig.add_vline(
                        x=selected_sonic,
                        line_width=1,
                        line_dash="dash",
                        line_color="#ef4444",
                        row=row,
                        col=col,
                    )

    fig.update_layout(title=None, margin={"l": 58, "r": 28, "t": 86, "b": 54})
    fig.update_xaxes(title_text="r", type="log", range=x_log_range)
    return _style_graph(fig)


def diagnostics_path(case_path: str | None) -> Path | None:
    if not case_path:
        return None
    return Path(case_path) / "diagnostics" / "hydro_diagnostics.csv"


def make_diagnostics(case_path: str | None) -> go.Figure:
    path = diagnostics_path(case_path)
    df = read_csv_if_exists(path) if path else None
    if df is None or df.empty:
        return empty_figure("No hydro diagnostics CSV found")
    if "cycle" not in df.columns:
        return empty_figure("Diagnostics file has no cycle column")

    panels = [
        ("dt", "timestep"),
        ("max_mach", "max Mach"),
        ("total_mass", "total mass"),
        ("inner_mass_flux", "inner mass flux"),
        ("outer_mass_flux", "outer mass flux"),
        ("min_density", "min density"),
        ("min_pressure", "min pressure"),
        ("floor_density_cells", "rho floor cells"),
        ("floor_pressure_cells", "P floor cells"),
        ("nonfinite_cells", "nonfinite cells"),
    ]
    present = [(col, label) for col, label in panels if col in df.columns]
    if not present:
        return empty_figure("No supported diagnostics columns found")

    rows = math.ceil(len(present) / 2)
    fig = make_subplots(
        rows=rows,
        cols=2,
        subplot_titles=[label for _, label in present],
        horizontal_spacing=0.08,
        vertical_spacing=0.1,
    )
    for idx, (col, label) in enumerate(present):
        row = idx // 2 + 1
        axis_col = idx % 2 + 1
        fig.add_trace(
            go.Scatter(
                x=df["cycle"],
                y=df[col],
                mode="lines",
                name=label,
                showlegend=False,
            ),
            row=row,
            col=axis_col,
        )
        if col in {"min_density", "min_pressure"}:
            fig.update_yaxes(type="log", row=row, col=axis_col)
    fig.update_xaxes(title_text="cycle")
    fig.update_layout(title="Hydro Diagnostics")
    return _style_graph(fig)


def warning_badges(case_path: str | None) -> list[Any]:
    path = diagnostics_path(case_path)
    df = read_csv_if_exists(path) if path else None
    if df is None or df.empty:
        return [badge("diagnostics missing", "muted")]

    latest = df.iloc[-1]
    badges: list[Any] = []
    if float(latest.get("nonfinite_cells", 0.0)) > 0.0:
        badges.append(badge(f"nonfinite cells: {int(latest.get('nonfinite_cells', 0))}", "bad"))
    floor_density = int(latest.get("floor_density_cells", 0))
    floor_pressure = int(latest.get("floor_pressure_cells", 0))
    if floor_density > 0:
        badges.append(badge(f"rho floor cells: {floor_density}", "warn"))
    if floor_pressure > 0:
        badges.append(badge(f"P floor cells: {floor_pressure}", "warn"))
    if not badges:
        badges.append(badge("diagnostics finite", "good"))
    return badges


def badge(text: str, tone: str) -> html.Span:
    colors = {
        "good": ("#dcfce7", TEXT),
        "warn": ("#fef3c7", TEXT),
        "bad": ("#fee2e2", TEXT),
        "muted": ("#e2e8f0", TEXT),
    }
    bg, fg = colors.get(tone, colors["muted"])
    return html.Span(
        text,
        style={
            "display": "inline-block",
            "padding": "4px 8px",
            "borderRadius": "4px",
            "background": bg,
            "color": fg,
            "border": f"1px solid {fg}55",
            "marginRight": "6px",
            "marginBottom": "6px",
            "fontSize": "12px",
        },
    )


def make_compare_map(
    case_paths: list[str] | None,
    field_key: str,
    radius_range: list[float] | None,
) -> go.Figure:
    if not case_paths:
        return empty_figure("Select study cases in the sidebar")
    selected_paths = case_paths[:MAX_COMPARE_CASES]
    bundles: list[dict[str, Any]] = []
    for case_path in selected_paths:
        snap = latest_readable_snapshot(case_path)
        bundle = load_bundle(str(snap)) if snap else None
        if bundle is not None:
            bundles.append(bundle)
    if not bundles:
        return empty_figure("No readable snapshots in selected cases")

    value_sets = []
    for bundle in bundles:
        values, _ = displayed_field(bundle, field_key)
        mask = bundle["mask"] & radius_mask(bundle, radius_range) & np.isfinite(values)
        value_sets.append(values[mask])
    nonempty_values = [v for v in value_sets if v.size]
    all_values = finite_values(np.concatenate(nonempty_values)) if nonempty_values else np.array([])
    cmin = float(np.nanpercentile(all_values, 2.0)) if all_values.size else None
    cmax = float(np.nanpercentile(all_values, 98.0)) if all_values.size else None
    _, label = displayed_field(bundles[0], field_key)

    fig = make_subplots(
        rows=1,
        cols=len(bundles),
        subplot_titles=[bundle["path"].parent.name for bundle in bundles],
        horizontal_spacing=0.03,
    )
    for idx, bundle in enumerate(bundles, start=1):
        values, _ = displayed_field(bundle, field_key)
        mask = bundle["mask"] & radius_mask(bundle, radius_range) & np.isfinite(values)
        fig.add_trace(
            smooth_map_trace(
                bundle,
                values,
                label,
                mask,
                showscale=idx == len(bundles),
                cmin=cmin,
                cmax=cmax,
                name=bundle["path"].parent.name,
            ),
            row=1,
            col=idx,
        )
        fig.update_yaxes(scaleanchor=f"x{idx}" if idx > 1 else "x", scaleratio=1, row=1, col=idx)
    fig.update_layout(title=f"Study Compare - {label}")
    return _style_graph(fig)


def make_compare_profiles(
    case_paths: list[str] | None,
    field_key: str,
    theta_index: int | float | None,
    radius_range: list[float] | None,
) -> go.Figure:
    if not case_paths:
        return empty_figure("Select study cases in the sidebar")
    fig = go.Figure()
    traces = 0
    label = FIELD_OPTIONS.get(field_key, {"label": field_key})["label"]
    for case_path in case_paths[:MAX_COMPARE_CASES]:
        snap = latest_readable_snapshot(case_path)
        bundle = load_bundle(str(snap)) if snap else None
        if bundle is None:
            continue
        _, selected = theta_indices(bundle, theta_index)
        values, label = displayed_field(bundle, field_key)
        r = bundle["arrays"]["r"][selected, :]
        mask = np.isfinite(values[selected, :])
        if radius_range and len(radius_range) == 2:
            lo, hi = sorted(float(v) for v in radius_range)
            mask &= (r >= lo) & (r <= hi)
        fig.add_trace(
            go.Scatter(
                x=r[mask],
                y=values[selected, :][mask],
                mode="lines",
                name=Path(case_path).name,
            )
        )
        traces += 1
    if traces == 0:
        return empty_figure("No finite profile data in selected cases")
    fig.update_layout(title=f"Overlaid Radial Profiles - {label}")
    fig.update_xaxes(title_text="r", type="log")
    fig.update_yaxes(title_text=label)
    return _style_graph(fig)


def evolution_paths(
    case_path: str | None,
    frame_count: int | float | None,
    stride: int | float | None,
) -> list[Path]:
    if not case_path:
        return []
    snapshots = find_snapshots(Path(case_path))
    if not snapshots:
        return []

    count = int(frame_count or 12)
    step = max(1, int(stride or 1))
    sampled = list(reversed(snapshots))[::step]
    return list(reversed(sampled[: max(1, min(count, 60))]))


def animation_timing(speed: int | float | None) -> tuple[int, int]:
    try:
        multiplier = float(speed or 1.0)
    except (TypeError, ValueError):
        multiplier = 1.0
    multiplier = max(0.25, min(multiplier, 8.0))
    frame_ms = max(60, int(round(450.0 / multiplier)))
    transition_ms = max(0, int(round(120.0 / multiplier)))
    return frame_ms, transition_ms


def make_evolution_figure(
    case_path: str | None,
    field_key: str,
    radius_range: list[float] | None,
    frame_count: int | float | None,
    stride: int | float | None,
    speed: int | float | None,
) -> go.Figure:
    paths = evolution_paths(case_path, frame_count, stride)
    if not paths:
        return empty_figure("No snapshots available for fluid evolution")

    frame_entries: list[tuple[Path, dict[str, Any], np.ndarray, np.ndarray]] = []
    value_sets: list[np.ndarray] = []
    label = FIELD_OPTIONS.get(field_key, {"label": field_key})["label"]
    for path in paths:
        bundle = load_bundle(str(path))
        if bundle is None:
            continue
        values, label = displayed_field(bundle, field_key)
        mask = bundle["mask"] & radius_mask(bundle, radius_range) & np.isfinite(values)
        if not np.any(mask):
            continue
        frame_entries.append((path, bundle, values, mask))
        value_sets.append(values[mask])

    if not frame_entries:
        return empty_figure("No finite frame data for selected evolution field")

    all_values = finite_values(np.concatenate(value_sets))
    cmin = float(np.nanpercentile(all_values, 2.0)) if all_values.size else None
    cmax = float(np.nanpercentile(all_values, 98.0)) if all_values.size else None
    latest_path, latest_bundle, latest_values, latest_mask = frame_entries[-1]

    base_trace = smooth_map_trace(
        latest_bundle,
        latest_values,
        label,
        latest_mask,
        showscale=True,
        cmin=cmin,
        cmax=cmax,
    )
    frames = []
    for path, bundle, values, mask in frame_entries:
        trace = smooth_map_trace(
            bundle,
            values,
            label,
            mask,
            showscale=True,
            cmin=cmin,
            cmax=cmax,
        )
        cycle = cycle_from_path(path)
        frames.append(go.Frame(data=[trace], name=str(cycle), traces=[0]))

    fig = go.Figure(data=[base_trace], frames=frames)
    add_reference_radii(fig, latest_bundle["params"], theta_limits(latest_bundle, latest_mask))
    cycle = cycle_from_path(latest_path)
    frame_ms, transition_ms = animation_timing(speed)
    fig.update_layout(
        title=f"Fluid Evolution - {label} - cycle {cycle}",
        xaxis_title="cylindrical R",
        yaxis_title="z",
        updatemenus=[
            {
                "type": "buttons",
                "direction": "left",
                "x": 1.0,
                "y": 1.17,
                "xanchor": "right",
                "yanchor": "top",
                "showactive": False,
                "buttons": [
                    {
                        "label": "Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {"duration": frame_ms, "redraw": True},
                                "transition": {"duration": transition_ms},
                                "fromcurrent": True,
                            },
                        ],
                    },
                    {
                        "label": "Pause",
                        "method": "animate",
                        "args": [
                            [None],
                            {
                                "frame": {"duration": 0, "redraw": False},
                                "mode": "immediate",
                                "transition": {"duration": 0},
                            },
                        ],
                    },
                ],
            }
        ],
        sliders=[
            {
                "active": len(frames) - 1,
                "currentvalue": {"prefix": "cycle "},
                "pad": {"t": 42},
                "steps": [
                    {
                        "label": frame.name,
                        "method": "animate",
                        "args": [
                            [frame.name],
                            {
                                "frame": {"duration": 0, "redraw": True},
                                "mode": "immediate",
                                "transition": {"duration": 0},
                            },
                        ],
                    }
                    for frame in frames
                ],
            }
        ],
    )
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    fig = _style_graph(fig)
    fig.update_layout(margin={"l": 58, "r": 28, "t": 108, "b": 82})
    return fig


def make_xray_summary(product_dir: str | None) -> list[Any]:
    if not product_dir:
        return [badge("no lag product selected", "muted")]
    path = Path(product_dir)
    events = read_csv_if_exists(path / "photon_events.csv")
    if events is None or events.empty:
        return [badge("photon events missing", "warn")]
    escaped = float(events.get("escaped", pd.Series(dtype=float)).sum())
    absorbed = float(events.get("absorbed", pd.Series(dtype=float)).sum())
    weight = float(events.get("weight", pd.Series(dtype=float)).sum())
    scatter_mean = float(events.get("scattering_count", pd.Series(dtype=float)).mean())
    cycle_text = path.name.replace("cycle_", "hydro cycle ")
    return [
        badge(f"product: {path.name}", "muted"),
        badge(cycle_text, "muted"),
        badge(f"escaped: {escaped:.0f}", "good"),
        badge(f"absorbed: {absorbed:.0f}", "warn" if absorbed else "muted"),
        badge(f"total weight: {weight:.3g}", "muted"),
        badge(f"mean scatter: {scatter_mean:.3g}", "muted"),
    ]


def make_xray_spectrum(product_dir: str | None) -> go.Figure:
    if not product_dir:
        return empty_figure("No X-ray lag product selected")
    df = read_csv_if_exists(Path(product_dir) / "spectrum.csv")
    if df is None or df.empty:
        return empty_figure("No spectrum.csv found")
    if {"energy_min_keV", "energy_max_keV", "counts"} - set(df.columns):
        return empty_figure("spectrum.csv has unsupported columns")
    center = np.sqrt(df["energy_min_keV"] * df["energy_max_keV"])
    fig = go.Figure()
    fig.add_trace(go.Bar(x=center, y=df["counts"], name="counts", marker_color=ACCENT))
    fig.update_layout(title="Escaped Photon Spectrum", xaxis_title="energy [keV]", yaxis_title="counts")
    fig.update_xaxes(type="log")
    return _style_graph(fig)


def make_xray_lightcurves(product_dir: str | None) -> go.Figure:
    if not product_dir:
        return empty_figure("No X-ray lag product selected")
    df = read_csv_if_exists(Path(product_dir) / "light_curves.csv")
    if df is None or df.empty:
        return empty_figure("No light_curves.csv found")
    time_col = "time_seconds" if "time_seconds" in df.columns else "time_code"
    if time_col not in df.columns:
        return empty_figure("light_curves.csv has no time column")
    fig = go.Figure()
    for col in df.columns:
        if col == time_col or not pd.api.types.is_numeric_dtype(df[col]):
            continue
        fig.add_trace(go.Scatter(x=df[time_col], y=df[col], mode="lines", name=col))
    fig.update_layout(title="Energy-binned Light Curves", xaxis_title=time_col, yaxis_title="weighted counts")
    return _style_graph(fig)


def make_lag_frequency(product_dir: str | None) -> go.Figure:
    if not product_dir:
        return empty_figure("No X-ray lag product selected")
    df = read_csv_if_exists(Path(product_dir) / "lag_frequency.csv")
    if df is None or df.empty:
        return empty_figure("No lag_frequency.csv found")
    freq_col = "frequency_hz" if "frequency_hz" in df.columns else "frequency_code"
    lag_col = "lag_seconds" if "lag_seconds" in df.columns else "lag_code"
    if {freq_col, lag_col} - set(df.columns):
        return empty_figure("lag_frequency.csv has unsupported columns")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df[freq_col], y=df[lag_col], mode="lines+markers", name="lag"))
    fig.update_layout(title="Lag-frequency Spectrum", xaxis_title=freq_col, yaxis_title=lag_col)
    fig.update_xaxes(type="log")
    return _style_graph(fig)


def make_lag_energy(product_dir: str | None) -> go.Figure:
    if not product_dir:
        return empty_figure("No X-ray lag product selected")
    df = read_csv_if_exists(Path(product_dir) / "lag_energy.csv")
    if df is None or df.empty:
        return empty_figure("No lag_energy.csv found")
    energy_col = "energy_center_keV"
    lag_col = "lag_seconds" if "lag_seconds" in df.columns else "lag_code"
    if {energy_col, lag_col} - set(df.columns):
        return empty_figure("lag_energy.csv has unsupported columns")
    fig = go.Figure()
    fig.add_trace(go.Bar(x=df[energy_col], y=df[lag_col], name="lag", marker_color="#f59e0b"))
    fig.update_layout(title="Lag-energy Spectrum", xaxis_title="energy [keV]", yaxis_title=lag_col)
    fig.update_xaxes(type="log")
    return _style_graph(fig)


def status_line(bundle: dict[str, Any] | None, case_path: str | None) -> str:
    if bundle is None:
        return "No readable snapshot selected"
    rel = bundle["path"].relative_to(PROJECT_ROOT).as_posix()
    cycle = cycle_from_path(bundle["path"])
    r = bundle["arrays"]["r"]
    theta = bundle["arrays"]["theta"]
    return (
        f"{rel} | cycle {cycle:d} | "
        f"grid {r.shape[1]} x {theta.shape[0]} | "
        f"case {Path(case_path).name if case_path else '-'}"
    )


def control_label(text: str) -> html.Div:
    return html.Div(text, className="control-label")


def sidebar_section(title: str, children: list[Any]) -> html.Div:
    return html.Div(
        [html.Div(title, className="section-title"), *children],
        className="sidebar-section",
    )


def make_layout() -> html.Div:
    field_options = [
        {"label": meta["label"], "value": key} for key, meta in FIELD_OPTIONS.items()
    ]
    return html.Div(
        [
            dcc.Interval(id="refresh", interval=2000, n_intervals=0),
            dcc.Store(id="applied-controls"),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div("XRDSpherical", className="sidebar-title"),
                            html.Div("Live CSV dashboard", className="sidebar-subtitle"),
                            html.Div("127.0.0.1:8050", className="sidebar-chip"),
                        ],
                        className="sidebar-header",
                    ),
                    html.Div(
                        [
                            sidebar_section(
                                "Source",
                                [
                                    control_label("Output directory"),
                                    dcc.Dropdown(
                                        id="case-dropdown",
                                        options=[],
                                        value=None,
                                        clearable=False,
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                    control_label("Cycle"),
                                    dcc.Dropdown(
                                        id="cycle-dropdown",
                                        options=[],
                                        value=None,
                                        clearable=False,
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                    dcc.Checklist(
                                        id="auto-refresh",
                                        options=[
                                            {
                                                "label": "Auto-refresh latest snapshot",
                                                "value": "auto",
                                            }
                                        ],
                                        value=["auto"],
                                        className="sidebar-checklist",
                                        inputStyle={"marginRight": "8px"},
                                        labelStyle={"display": "block"},
                                    ),
                                ],
                            ),
                            sidebar_section(
                                "View",
                                [
                                    control_label("Field"),
                                    dcc.Dropdown(
                                        id="field-dropdown",
                                        options=field_options,
                                        value="density",
                                        clearable=False,
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                    control_label("Radial range"),
                                    dcc.RangeSlider(
                                        id="radius-range",
                                        min=0,
                                        max=250,
                                        value=[3.1, 250],
                                        marks={},
                                        updatemode="mouseup",
                                        tooltip={
                                            "placement": "bottom",
                                            "always_visible": False,
                                        },
                                    ),
                                    control_label("Theta slice index"),
                                    dcc.Slider(
                                        id="theta-index",
                                        min=0,
                                        max=1,
                                        step=1,
                                        value=0,
                                        marks={0: "0"},
                                    ),
                                ],
                            ),
                            sidebar_section(
                                "Fluid evolution",
                                [
                                    control_label("Animation field"),
                                    dcc.Dropdown(
                                        id="animation-field",
                                        options=field_options,
                                        value="density",
                                        clearable=False,
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                    control_label("Frame window"),
                                    dcc.Dropdown(
                                        id="animation-frame-count",
                                        options=EVOLUTION_FRAME_OPTIONS,
                                        value=12,
                                        clearable=False,
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                    control_label("Frame stride"),
                                    dcc.Dropdown(
                                        id="animation-stride",
                                        options=EVOLUTION_STRIDE_OPTIONS,
                                        value=2,
                                        clearable=False,
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                    control_label("Playback speed"),
                                    dcc.Dropdown(
                                        id="animation-speed",
                                        options=EVOLUTION_SPEED_OPTIONS,
                                        value=1.0,
                                        clearable=False,
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                ],
                            ),
                            sidebar_section(
                                "Products",
                                [
                                    control_label("Study compare cases"),
                                    dcc.Dropdown(
                                        id="compare-cases",
                                        options=[],
                                        value=[],
                                        multi=True,
                                        placeholder="Select up to four cases",
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                    control_label("X-ray lag product"),
                                    dcc.Dropdown(
                                        id="xray-product-dropdown",
                                        options=[],
                                        value=None,
                                        clearable=True,
                                        className="control-dropdown",
                                        optionHeight=34,
                                    ),
                                ],
                            ),
                        ],
                        className="sidebar-content",
                    ),
                    html.Div(
                        [
                            html.Button(
                                "Apply view",
                                id="apply-controls",
                                n_clicks=0,
                                className="apply-button",
                            ),
                            html.Div(
                                "Edit controls, then apply.",
                                id="apply-state",
                                className="apply-state",
                            ),
                        ],
                        className="sidebar-actions",
                    ),
                ],
                className="sidebar",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(id="state-status", className="status-line"),
                            html.Div(id="warning-summary", style={"marginTop": "8px"}),
                        ],
                        style={
                            "padding": "12px 16px",
                            "borderBottom": f"1px solid {BORDER}",
                            "background": PAPER_BG,
                        },
                    ),
                    dcc.Tabs(
                        id="workspace-tabs",
                        value="live",
                        children=[
                            dcc.Tab(label="Live State", value="live", style=TAB_STYLE, selected_style=SELECTED_TAB_STYLE, children=[
                                html.Div(
                                    [
                                        dcc.Graph(id="state-map", style={"height": "78vh"}),
                                    ],
                                    style={"padding": "12px"},
                                )
                            ]),
                            dcc.Tab(label="Fluid Evolution", value="evolution", style=TAB_STYLE, selected_style=SELECTED_TAB_STYLE, children=[
                                html.Div(
                                    [
                                        dcc.Graph(id="evolution-figure", style={"height": "78vh"}),
                                    ],
                                    style={"padding": "12px"},
                                )
                            ]),
                            dcc.Tab(label="Radial Profiles", value="profiles", style=TAB_STYLE, selected_style=SELECTED_TAB_STYLE, children=[
                                html.Div(
                                    [dcc.Graph(id="profile-figure", style={"height": "96vh"})],
                                    style={"padding": "12px"},
                                )
                            ]),
                            dcc.Tab(label="Diagnostics", value="diagnostics", style=TAB_STYLE, selected_style=SELECTED_TAB_STYLE, children=[
                                html.Div(
                                    [dcc.Graph(id="diagnostic-figure", style={"height": "92vh"})],
                                    style={"padding": "12px"},
                                )
                            ]),
                            dcc.Tab(label="Study Compare", value="study", style=TAB_STYLE, selected_style=SELECTED_TAB_STYLE, children=[
                                html.Div(
                                    [
                                        dcc.Graph(id="compare-map", style={"height": "48vh"}),
                                        dcc.Graph(id="compare-profile", style={"height": "42vh"}),
                                    ],
                                    style={"padding": "12px"},
                                )
                            ]),
                            dcc.Tab(label="X-ray Lags", value="xray", style=TAB_STYLE, selected_style=SELECTED_TAB_STYLE, children=[
                                html.Div(
                                    [
                                        html.Div(id="xray-summary", style={"marginBottom": "8px"}),
                                        dcc.Graph(id="xray-spectrum", style={"height": "34vh"}),
                                        dcc.Graph(id="xray-lightcurve", style={"height": "34vh"}),
                                        dcc.Graph(id="xray-lag-frequency", style={"height": "34vh"}),
                                        dcc.Graph(id="xray-lag-energy", style={"height": "34vh"}),
                                    ],
                                    style={"padding": "12px"},
                                )
                            ]),
                        ],
                        colors={"border": BORDER, "primary": ACCENT, "background": PANEL},
                    ),
                ],
                style={"flex": "1", "height": "100vh", "overflowY": "auto", "background": PAPER_BG},
            ),
        ],
        className="dashboard-root",
        style={
            "display": "flex",
            "minHeight": "100vh",
            "background": PAPER_BG,
            "color": TEXT,
            "fontFamily": FONT_FAMILY,
        },
    )


app = Dash(
    __name__,
    title="XRDSpherical Dashboard",
    suppress_callback_exceptions=True,
    assets_folder=str(Path(__file__).resolve().parent / "assets"),
)
app.layout = make_layout


@app.callback(
    Output("case-dropdown", "options"),
    Output("case-dropdown", "value"),
    Output("compare-cases", "options"),
    Input("refresh", "n_intervals"),
    State("case-dropdown", "value"),
)
def update_cases(_: int, current_value: str | None) -> tuple[list[dict[str, str]], str | None, list[dict[str, str]]]:
    options = discover_cases()
    values = {option["value"] for option in options}
    value = current_value if current_value in values else (options[0]["value"] if options else None)
    return options, value, options


@app.callback(
    Output("xray-product-dropdown", "options"),
    Output("xray-product-dropdown", "value"),
    Input("refresh", "n_intervals"),
    State("xray-product-dropdown", "value"),
)
def update_xray_products(_: int, current_value: str | None) -> tuple[list[dict[str, str]], str | None]:
    options = discover_xray_products()
    values = {option["value"] for option in options}
    value = current_value if current_value in values else (options[0]["value"] if options else None)
    return options, value


@app.callback(
    Output("cycle-dropdown", "options"),
    Output("cycle-dropdown", "value"),
    Output("theta-index", "max"),
    Output("theta-index", "marks"),
    Output("radius-range", "min"),
    Output("radius-range", "max"),
    Output("radius-range", "marks"),
    Output("radius-range", "value"),
    Input("case-dropdown", "value"),
    Input("refresh", "n_intervals"),
    Input("auto-refresh", "value"),
    State("cycle-dropdown", "value"),
    State("radius-range", "value"),
)
def update_snapshot_controls(
    case_path: str | None,
    _: int,
    auto_value: list[str] | None,
    current_cycle: str | None,
    current_radius: list[float] | None,
) -> tuple[
    list[dict[str, str]],
    str | None,
    int,
    dict[int, str],
    float,
    float,
    dict[float, str],
    list[float],
]:
    options = snapshot_options(case_path)
    values = {option["value"] for option in options}
    latest_path = latest_readable_snapshot(case_path)
    latest = str(latest_path) if latest_path is not None else (options[0]["value"] if options else None)
    if auto_value and "auto" in auto_value:
        selected = str(latest) if latest is not None else None
    else:
        selected = current_cycle if current_cycle in values else (str(latest) if latest else None)

    bundle = load_bundle(selected)
    if bundle is None:
        return options, selected, 1, {0: "0"}, 0.0, 1.0, {}, [0.0, 1.0]

    theta_count, _ = bundle["arrays"]["r"].shape
    max_theta = max(0, theta_count - 1)
    marks = {
        0: "0",
        max_theta // 2: "eq",
        max_theta: str(max_theta),
    }
    r = bundle["arrays"]["r"]
    rmin = float(np.nanmin(r))
    rmax = float(np.nanmax(r))
    rmid = 0.5 * (rmin + rmax)
    radius_marks = {
        rmin: f"{rmin:.3g}",
        rmid: f"{rmid:.3g}",
        rmax: f"{rmax:.3g}",
    }
    if current_radius and len(current_radius) == 2:
        lo = max(rmin, min(float(current_radius[0]), rmax))
        hi = max(rmin, min(float(current_radius[1]), rmax))
        radius_value = [min(lo, hi), max(lo, hi)]
    else:
        radius_value = [rmin, rmax]
    return options, selected, max_theta, marks, rmin, rmax, radius_marks, radius_value


@app.callback(
    Output("applied-controls", "data"),
    Output("apply-state", "children"),
    Input("apply-controls", "n_clicks"),
    State("case-dropdown", "value"),
    State("cycle-dropdown", "value"),
    State("auto-refresh", "value"),
    State("field-dropdown", "value"),
    State("theta-index", "value"),
    State("radius-range", "value"),
    State("animation-field", "value"),
    State("animation-frame-count", "value"),
    State("animation-stride", "value"),
    State("animation-speed", "value"),
    State("compare-cases", "value"),
    State("xray-product-dropdown", "value"),
    prevent_initial_call=True,
)
def apply_controls(
    n_clicks: int,
    case_path: str | None,
    snapshot_path: str | None,
    auto_value: list[str] | None,
    field_key: str,
    theta_index: int | float | None,
    radius_range: list[float] | None,
    animation_field: str,
    animation_frame_count: int | float | None,
    animation_stride: int | float | None,
    animation_speed: int | float | None,
    compare_cases: list[str] | None,
    xray_product: str | None,
) -> tuple[dict[str, Any], str]:
    auto_enabled = bool(auto_value and "auto" in auto_value)
    applied_snapshot = snapshot_path
    if auto_enabled and case_path:
        latest = latest_readable_snapshot(case_path)
        if latest is not None:
            applied_snapshot = str(latest)
    elif not applied_snapshot and case_path:
        latest = latest_readable_snapshot(case_path)
        applied_snapshot = str(latest) if latest is not None else None

    controls = {
        "case_path": case_path,
        "snapshot_path": applied_snapshot,
        "auto": auto_enabled,
        "field_key": field_key,
        "theta_index": theta_index,
        "radius_range": radius_range,
        "animation_field": animation_field,
        "animation_frame_count": animation_frame_count,
        "animation_stride": animation_stride,
        "animation_speed": animation_speed,
        "compare_cases": compare_cases or [],
        "xray_product": xray_product,
    }
    field_label = FIELD_OPTIONS.get(field_key, {"label": field_key})["label"]
    return controls, f"Applied {field_label} view ({n_clicks})."


def selected_controls(
    applied: dict[str, Any] | None,
    raw_case_path: str | None,
    raw_snapshot_path: str | None,
    raw_auto_value: list[str] | None,
    raw_field_key: str,
    raw_theta_index: int | float | None,
    raw_radius_range: list[float] | None,
    raw_animation_field: str,
    raw_animation_frame_count: int | float | None,
    raw_animation_stride: int | float | None,
    raw_animation_speed: int | float | None,
    raw_compare_cases: list[str] | None,
    raw_xray_product: str | None,
) -> tuple[
    str | None,
    str | None,
    str,
    int | float | None,
    list[float] | None,
    str,
    int | float | None,
    int | float | None,
    int | float | None,
    list[str],
    str | None,
]:
    if applied and applied.get("case_path"):
        case_path = applied.get("case_path")
        snapshot_path = applied.get("snapshot_path")
        auto_enabled = bool(applied.get("auto"))
        field_key = str(applied.get("field_key", raw_field_key))
        theta_index = applied.get("theta_index", raw_theta_index)
        radius_range = applied.get("radius_range", raw_radius_range)
        animation_field = str(applied.get("animation_field", raw_animation_field))
        animation_frame_count = applied.get(
            "animation_frame_count", raw_animation_frame_count
        )
        animation_stride = applied.get("animation_stride", raw_animation_stride)
        animation_speed = applied.get("animation_speed", raw_animation_speed)
        compare_cases = list(applied.get("compare_cases", raw_compare_cases or []))
        xray_product = applied.get("xray_product", raw_xray_product)
    else:
        case_path = raw_case_path
        snapshot_path = raw_snapshot_path
        auto_enabled = bool(raw_auto_value and "auto" in raw_auto_value)
        field_key = raw_field_key
        theta_index = raw_theta_index
        radius_range = raw_radius_range
        animation_field = raw_animation_field
        animation_frame_count = raw_animation_frame_count
        animation_stride = raw_animation_stride
        animation_speed = raw_animation_speed
        compare_cases = raw_compare_cases or []
        xray_product = raw_xray_product

    if auto_enabled and case_path:
        latest = latest_readable_snapshot(case_path)
        if latest is not None:
            snapshot_path = str(latest)
    field_key = field_key or "density"
    animation_field = animation_field or field_key
    return (
        case_path,
        snapshot_path,
        field_key,
        theta_index,
        radius_range,
        animation_field,
        animation_frame_count,
        animation_stride,
        animation_speed,
        compare_cases,
        xray_product,
    )


@app.callback(
    Output("state-status", "children"),
    Output("warning-summary", "children"),
    Output("state-map", "figure"),
    Output("evolution-figure", "figure"),
    Output("profile-figure", "figure"),
    Output("diagnostic-figure", "figure"),
    Output("compare-map", "figure"),
    Output("compare-profile", "figure"),
    Output("xray-summary", "children"),
    Output("xray-spectrum", "figure"),
    Output("xray-lightcurve", "figure"),
    Output("xray-lag-frequency", "figure"),
    Output("xray-lag-energy", "figure"),
    Input("applied-controls", "data"),
    Input("refresh", "n_intervals"),
    State("cycle-dropdown", "value"),
    State("case-dropdown", "value"),
    State("auto-refresh", "value"),
    State("field-dropdown", "value"),
    State("theta-index", "value"),
    State("radius-range", "value"),
    State("animation-field", "value"),
    State("animation-frame-count", "value"),
    State("animation-stride", "value"),
    State("animation-speed", "value"),
    State("compare-cases", "value"),
    State("xray-product-dropdown", "value"),
)
def update_workspace(
    applied: dict[str, Any] | None,
    _: int,
    raw_snapshot_path: str | None,
    raw_case_path: str | None,
    raw_auto_value: list[str] | None,
    raw_field_key: str,
    raw_theta_index: int | float | None,
    raw_radius_range: list[float] | None,
    raw_animation_field: str,
    raw_animation_frame_count: int | float | None,
    raw_animation_stride: int | float | None,
    raw_animation_speed: int | float | None,
    raw_compare_cases: list[str] | None,
    raw_xray_product: str | None,
) -> tuple[Any, ...]:
    (
        case_path,
        snapshot_path,
        field_key,
        theta_index,
        radius_range,
        animation_field,
        animation_frame_count,
        animation_stride,
        animation_speed,
        compare_cases,
        xray_product,
    ) = selected_controls(
        applied,
        raw_case_path,
        raw_snapshot_path,
        raw_auto_value,
        raw_field_key,
        raw_theta_index,
        raw_radius_range,
        raw_animation_field,
        raw_animation_frame_count,
        raw_animation_stride,
        raw_animation_speed,
        raw_compare_cases,
        raw_xray_product,
    )
    bundle = load_bundle(snapshot_path)
    return (
        status_line(bundle, case_path),
        warning_badges(case_path),
        make_state_map(bundle, field_key, radius_range),
        make_evolution_figure(
            case_path,
            animation_field,
            radius_range,
            animation_frame_count,
            animation_stride,
            animation_speed,
        ),
        make_profiles(bundle, theta_index, radius_range),
        make_diagnostics(case_path),
        make_compare_map(compare_cases, field_key, radius_range),
        make_compare_profiles(compare_cases, field_key, theta_index, radius_range),
        make_xray_summary(xray_product),
        make_xray_spectrum(xray_product),
        make_xray_lightcurves(xray_product),
        make_lag_frequency(xray_product),
        make_lag_energy(xray_product),
    )


def main() -> None:
    host = os.environ.get("DASH_HOST", "127.0.0.1")
    port = int(os.environ.get("DASH_PORT", "8050"))
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    main()
