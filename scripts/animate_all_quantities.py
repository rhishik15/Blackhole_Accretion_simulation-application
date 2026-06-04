#!/usr/bin/env python3
"""
animate_all_quantities.py
Comprehensive 6-panel animation of all physical quantities in log scale.
Panels: Density, Pressure, |Velocity|, Mach Number, Temperature, Entropy
All in log10 scale with proper masking of non-physical floor cells.
"""

import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np
import glob
import os
import imageio.v2 as imageio

# ── Configuration ──
gamma = 4.0 / 3.0
gamma_m1 = gamma - 1.0
RHO_FLOOR = 1.0e-6
P_FLOOR = 1.0e-6

# ── Locate CSV files ──
data_dir = os.path.join(os.path.dirname(__file__), '..', 'build', 'output')
files = glob.glob(os.path.join(data_dir, 'grid_cycle_*.csv'))
files.sort(key=lambda x: int(os.path.basename(x).split('_')[2].split('.')[0]))

if not files:
    print(f"No grid_cycle CSV files found in {data_dir}")
    exit()

frames = []
temp_dir = "temp_frames_all"
os.makedirs(temp_dir, exist_ok=True)

print(f"Found {len(files)} CSV files. Generating 6-panel frames...")

# ── Read params for Bondi radius ──
cs_inf = 0.1  # default
params_path = os.path.join(os.path.dirname(__file__), '..', 'params.txt')
try:
    with open(params_path) as f:
        for line in f:
            if line.startswith("cs_inf"):
                cs_inf = float(line.split()[1])
except:
    pass
r_B = 1.0 / (cs_inf**2)

for i, file in enumerate(files):
    df = pd.read_csv(file)

    N_r = len(df['r'].unique())
    N_theta = len(df['theta'].unique())

    r = df['r'].values.reshape((N_theta, N_r))
    theta = df['theta'].values.reshape((N_theta, N_r))
    density = df['density'].values.reshape((N_theta, N_r))
    vr = df['v_r'].values.reshape((N_theta, N_r))
    vt = df['v_theta'].values.reshape((N_theta, N_r))
    pressure = df['pressure'].values.reshape((N_theta, N_r))
    vphi = df['v_phi'].values.reshape((N_theta, N_r))
    
    # Optional columns handle gracefully if older CSVs mixed in
    if 'specific_angular_momentum' in df.columns:
        specific_l = df['specific_angular_momentum'].values.reshape((N_theta, N_r))
    else:
        specific_l = np.zeros_like(density)
        
    if 'ang_mom_gradient_r' in df.columns:
        grad_l = df['ang_mom_gradient_r'].values.reshape((N_theta, N_r))
    else:
        grad_l = np.zeros_like(density)

    # ── Computed quantities ──
    v_total = np.sqrt(vr**2 + vt**2 + vphi**2)

    # Sound speed: cs = sqrt(gamma * P / rho)
    cs = np.sqrt(gamma * np.maximum(pressure, P_FLOOR) / np.maximum(density, RHO_FLOOR))

    # Mach number: M = |v| / cs
    mach = v_total / np.maximum(cs, 1.0e-30)

    # Temperature proxy: T ~ P / rho  (dimensionless, proportional to kT/mc^2)
    temperature = pressure / np.maximum(density, RHO_FLOOR)

    # Entropy: s ~ P / rho^gamma (adiabatic invariant)
    entropy = pressure / np.maximum(density, RHO_FLOOR)**gamma

    # ── Mask floor cells ──
    # Cells with floor density are non-physical (boundary/ghost zone artifacts)
    physical = density > 5.0 * RHO_FLOOR

    # Apply mask: set non-physical cells to NaN so they appear transparent
    density_plot = np.where(physical, density, np.nan)
    pressure_plot = np.where(physical, pressure, np.nan)
    v_total_plot = np.where(physical, v_total, np.nan)
    mach_plot = np.where(physical, mach, np.nan)
    temp_plot = np.where(physical, temperature, np.nan)
    entropy_plot = np.where(physical, entropy, np.nan)
    specific_l_plot = np.where(physical, specific_l, np.nan)
    grad_l_plot = np.where(physical, grad_l, np.nan)

    # Convert to Cartesian for plotting (poloidal plane: R, z)
    X = r * np.sin(theta)
    Y = r * np.cos(theta)

    # ── 8-panel figure ──
    fig, axes = plt.subplots(2, 4, figsize=(25, 12))
    cycle_num = os.path.basename(file).split('_')[2].split('.')[0]
    fig.suptitle(f'Spherical Bondi Accretion — Cycle {cycle_num}', fontsize=16, fontweight='bold')

    # Panel configs: (data, label, cmap, vmin, vmax)
    panels = [
        (np.log10(density_plot),  r'$\log_{10}(\rho)$',  'inferno',   -0.5, 2.5),
        (np.log10(pressure_plot), r'$\log_{10}(P)$',     'magma',     -2.5, 1.0),
        (np.log10(v_total_plot),  r'$\log_{10}(|v|)$',   'viridis',   -2.0, 1.0),
        (np.log10(mach_plot),     r'$\log_{10}(M)$',     'RdBu_r',    -2.0, 2.0),
        (np.log10(temp_plot),     r'$\log_{10}(T \propto P/\rho)$', 'hot',  -2.5, -1.0),
        (np.log10(entropy_plot),  r'$\log_{10}(s \propto P/\rho^\gamma)$', 'coolwarm', -2.2, -2.0),
        (specific_l_plot,         r'Spec. Ang. Mom. ($l$)', 'cubehelix', 0.0, 1.0),
        (grad_l_plot,             r'$\nabla_r l$',       'PiYG',      -0.05, 0.05),
    ]

    for ax, (data, label, cmap, vmin, vmax) in zip(axes.flatten(), panels):
        cf = ax.contourf(X, Y, data, levels=50, cmap=cmap, vmin=vmin, vmax=vmax,
                         extend='both')
        plt.colorbar(cf, ax=ax, label=label, shrink=0.85)

        # Bondi radius arc
        angles = np.linspace(0, np.pi/2, 100)
        ax.plot(r_B * np.sin(angles), r_B * np.cos(angles), 'w--',
                linewidth=1.0, alpha=0.6)

        # Sonic point indicator (M=1 contour on Mach panel)
        if 'M' in label:
            try:
                ax.contour(X, Y, np.log10(mach_plot), levels=[0.0],
                          colors='black', linewidths=1.5, linestyles='-')
            except:
                pass

        ax.set_xlabel('R = r sin θ')
        ax.set_ylabel('z = r cos θ')
        ax.set_xlim(0, 250)
        ax.set_ylim(0, 250)
        ax.set_aspect('equal')

    plt.tight_layout(rect=[0, 0, 1, 0.96])

    frame_path = os.path.join(temp_dir, f"frame_{i:04d}.png")
    plt.savefig(frame_path, dpi=120)
    plt.close(fig)

    frames.append(imageio.imread(frame_path))

    if (i + 1) % 5 == 0 or i == 0:
        print(f"  [{i+1:3d}/{len(files)}] Cycle {cycle_num}")

# ── Stitch into GIF ──
gif_path = 'all_quantities_animation.gif'
print(f"\nStitching {len(frames)} frames into GIF...")
imageio.mimsave(gif_path, frames, fps=5)
print(f"✅ Saved: {gif_path}")

# Cleanup
for f in glob.glob(os.path.join(temp_dir, "*.png")):
    os.remove(f)
os.rmdir(temp_dir)
