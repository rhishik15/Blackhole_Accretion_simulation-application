"""
Animated 3D Mach Number — Cutaway Revolution View
Same structure as animate_density_3d.py but colored by log10(Mach number).
Mach = |v| / cs, where |v| = sqrt(vr² + vθ² + vφ²), cs = sqrt(γ P / ρ).
"""
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
import numpy as np
import glob
import os
import imageio.v2 as imageio

# ── Locate data ──────────────────────────────────────────────
data_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'build', 'output')
files = glob.glob(os.path.join(data_dir, 'grid_cycle_*.csv'))
files.sort(key=lambda x: int(os.path.basename(x).split('_')[2].split('.')[0]))

if not files:
    print("No grid_cycle CSV files found!")
    exit()

# ── Sample for animation ────────────────────────────────────
step = max(1, len(files) // 100)
sampled_files = files[::step]
print(f"Found {len(files)} CSVs. Sampling every {step} → {len(sampled_files)} frames.")

# ── Temp directory ───────────────────────────────────────────
temp_dir = os.path.join(os.path.dirname(__file__), f"temp_3d_mach_{os.getpid()}")
os.makedirs(temp_dir, exist_ok=True)

# ── Physics constants ────────────────────────────────────────
gamma = 4.0 / 3.0
RHO_FLOOR = 1.0e-6

# ── Color range for log10(Mach) ──────────────────────────────
vmin, vmax = -2.0, 2.0
norm = Normalize(vmin=vmin, vmax=vmax)
r_plot_max = 150

frames = []

for fi, file in enumerate(sampled_files):
    cycle_num = os.path.basename(file).split('_')[2].split('.')[0]

    df = pd.read_csv(file)
    N_r = len(df['r'].unique())
    N_theta = len(df['theta'].unique())

    r_1d = df['r'].unique()
    theta_1d = df['theta'].unique()
    r2d = df['r'].values.reshape((N_theta, N_r))
    theta2d = df['theta'].values.reshape((N_theta, N_r))
    density = df['density'].values.reshape((N_theta, N_r))
    vr = df['v_r'].values.reshape((N_theta, N_r))
    vt = df['v_theta'].values.reshape((N_theta, N_r))
    vphi = df['v_phi'].values.reshape((N_theta, N_r)) if 'v_phi' in df.columns else np.zeros_like(vr)
    pressure = df['pressure'].values.reshape((N_theta, N_r))

    # ── Compute Mach number ──────────────────────────────────
    v_total = np.sqrt(vr**2 + vt**2 + vphi**2)
    cs = np.sqrt(gamma * np.maximum(pressure, 1e-30) / np.maximum(density, 1e-30))
    mach = v_total / np.maximum(cs, 1e-30)

    physical = density > 5.0 * RHO_FLOOR
    log_mach = np.where(physical, np.log10(np.maximum(mach, 1e-30)), np.nan)
    log_mach_clipped = np.clip(log_mach, vmin, vmax)

    # ── Build figure ─────────────────────────────────────────
    fig = plt.figure(figsize=(12, 9))
    ax = fig.add_subplot(111, projection='3d')

    # ── 1) OUTER SHELL at r_plot_max swept through 270° ──────
    r_cut_idx = np.searchsorted(r_1d, r_plot_max) - 1
    if r_cut_idx < 0:
        r_cut_idx = N_r - 1

    phi_shell = np.linspace(0, 1.5 * np.pi, 60)
    THETA_shell, PHI_shell = np.meshgrid(theta_1d, phi_shell)

    r_outer = r_1d[r_cut_idx]
    X_shell = r_outer * np.sin(THETA_shell) * np.cos(PHI_shell)
    Y_shell = r_outer * np.sin(THETA_shell) * np.sin(PHI_shell)
    Z_shell = r_outer * np.cos(THETA_shell)

    mach_outer = log_mach_clipped[:, r_cut_idx]
    mach_shell_colors = np.tile(mach_outer, (len(phi_shell), 1))
    facecolors_shell = plt.cm.RdBu_r(norm(mach_shell_colors))

    ax.plot_surface(
        X_shell, Y_shell, Z_shell,
        facecolors=facecolors_shell,
        edgecolor='none', alpha=0.5, shade=False,
        rstride=1, cstride=1,
    )

    # ── 2) EQUATORIAL DISK at θ = π/2 ───────────────────────
    PHI_eq, R_eq = np.meshgrid(phi_shell, r_1d[r_1d <= r_plot_max])
    theta_eq_idx = N_theta - 1

    X_eq = R_eq * np.cos(PHI_eq)
    Y_eq = R_eq * np.sin(PHI_eq)
    Z_eq = np.zeros_like(X_eq)

    mach_equator = log_mach_clipped[theta_eq_idx, :len(R_eq[:, 0])]
    mach_eq_colors = np.tile(mach_equator, (len(phi_shell), 1)).T
    facecolors_eq = plt.cm.RdBu_r(norm(mach_eq_colors))

    ax.plot_surface(
        X_eq, Y_eq, Z_eq,
        facecolors=facecolors_eq,
        edgecolor='none', alpha=0.7, shade=False,
        rstride=1, cstride=1,
    )

    # ── 3) CROSS-SECTION FACE at φ = 0 ──────────────────────
    r_mask = r2d[0, :] <= r_plot_max
    r_face = r2d[:, r_mask]
    theta_face = theta2d[:, r_mask]
    log_mach_face = log_mach_clipped[:, r_mask]

    X_face = r_face * np.sin(theta_face)
    Y_face = np.zeros_like(X_face)
    Z_face = r_face * np.cos(theta_face)

    facecolors_face = plt.cm.RdBu_r(norm(log_mach_face))
    ax.plot_surface(
        X_face, Y_face, Z_face,
        facecolors=facecolors_face,
        edgecolor='none', alpha=1.0, shade=False,
        rstride=1, cstride=1,
    )

    # ── 4) CROSS-SECTION FACE at φ = 270° ───────────────────
    phi2 = 1.5 * np.pi
    X_face2 = r_face * np.sin(theta_face) * np.cos(phi2)
    Y_face2 = r_face * np.sin(theta_face) * np.sin(phi2)
    Z_face2 = r_face * np.cos(theta_face)

    ax.plot_surface(
        X_face2, Y_face2, Z_face2,
        facecolors=facecolors_face,
        edgecolor='none', alpha=1.0, shade=False,
        rstride=1, cstride=1,
    )

    # ── Colorbar ─────────────────────────────────────────────
    sm = plt.cm.ScalarMappable(cmap='RdBu_r', norm=norm)
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=ax, shrink=0.5, aspect=15, pad=0.06)
    cbar.set_label(r'$\log_{10}$(Mach)', fontsize=13)

    ax.set_xlabel('x', fontsize=11, labelpad=6)
    ax.set_ylabel('y', fontsize=11, labelpad=6)
    ax.set_zlabel('z (polar axis)', fontsize=11, labelpad=6)
    ax.set_title(f'Mach Number Cutaway — Cycle {cycle_num}', fontsize=14, fontweight='bold')

    lim = r_plot_max
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_zlim(0, lim)
    ax.view_init(elev=25, azim=-50)

    os.makedirs(temp_dir, exist_ok=True)
    frame_path = os.path.join(temp_dir, f"frame_{fi:04d}.png")
    plt.savefig(frame_path, dpi=100, bbox_inches='tight')
    plt.close(fig)

    frames.append(imageio.imread(frame_path))

    if (fi + 1) % 10 == 0 or fi == 0:
        print(f"  [{fi+1}/{len(sampled_files)}] cycle {cycle_num}")

# ── Save GIF ─────────────────────────────────────────────────
gif_path = os.path.join(os.path.dirname(__file__), 'mach_3d_evolution.gif')
imageio.mimsave(gif_path, frames, fps=8)
print(f"\nSaved animation → {gif_path}")

for f in glob.glob(os.path.join(temp_dir, "*.png")):
    os.remove(f)
os.rmdir(temp_dir)
print("Done.")
