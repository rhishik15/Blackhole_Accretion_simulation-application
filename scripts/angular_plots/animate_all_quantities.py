#!/usr/bin/env python3
"""
animate_all_quantities.py
Comprehensive 8-panel animation featuring advanced thermodynamic, hydrodynamic, 
velocity vectors, and SymLogNorm visualizations.
"""

import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.colors as colors
import numpy as np
import glob
import os
import imageio.v2 as imageio
from matplotlib.colors import SymLogNorm

# ── Configuration ──
gamma = 4.0 / 3.0
gamma_m1 = gamma - 1.0
RHO_FLOOR = 1.0e-6
P_FLOOR = 1.0e-6

# ── Locate CSV files ──
data_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'build', 'output')
files = glob.glob(os.path.join(data_dir, 'grid_cycle_*.csv'))
files.sort(key=lambda x: int(os.path.basename(x).split('_')[2].split('.')[0]))

if not files:
    print(f"No grid_cycle CSV files found in {data_dir}")
    exit()

frames = []
temp_dir = "temp_frames_all"
os.makedirs(temp_dir, exist_ok=True)

print(f"Found {len(files)} CSV files. Generating Advanced 8-panel frames...")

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
    
    vphi = df['v_phi'].values.reshape((N_theta, N_r)) if 'v_phi' in df.columns else np.zeros_like(vr)
    specific_l = df['specific_angular_momentum'].values.reshape((N_theta, N_r)) if 'specific_angular_momentum' in df.columns else np.zeros_like(density)
    grad_l = df['ang_mom_gradient_r'].values.reshape((N_theta, N_r)) if 'ang_mom_gradient_r' in df.columns else np.zeros_like(density)

    # Convert to Cartesian
    X = r * np.sin(theta)
    Y = r * np.cos(theta)
    
    # We need Cartesian velocity components for vector fields.
    # v_R = v_r sin(theta) + v_theta cos(theta)
    # v_z = v_r cos(theta) - v_theta sin(theta)
    v_R_cart = vr * np.sin(theta) + vt * np.cos(theta)
    v_z_cart = vr * np.cos(theta) - vt * np.sin(theta)

    v_total = np.sqrt(vr**2 + vt**2 + vphi**2)
    cs = np.sqrt(gamma * np.maximum(pressure, P_FLOOR) / np.maximum(density, RHO_FLOOR))
    mach = v_total / np.maximum(cs, 1.0e-30)
    temperature = pressure / np.maximum(density, RHO_FLOOR)
    entropy = pressure / np.maximum(density, RHO_FLOOR)**gamma

    physical = density > 5.0 * RHO_FLOOR

    density_plot = np.where(physical, density, np.nan)
    pressure_plot = np.where(physical, pressure, np.nan)
    vr_plot = np.where(physical, vr, np.nan)
    mach_plot = np.where(physical, mach, np.nan)
    temp_plot = np.where(physical, temperature, np.nan)
    entropy_plot = np.where(physical, entropy, np.nan)
    specific_l_plot = np.where(physical, specific_l, np.nan)
    grad_l_plot = np.where(physical, grad_l, np.nan)

    fig, axes = plt.subplots(2, 4, figsize=(28, 14))
    cycle_num = os.path.basename(file).split('_')[2].split('.')[0]
    fig.suptitle(f'Advanced Hydro & Thermodynamics — Cycle {cycle_num}', fontsize=20, fontweight='bold')

    ax_arr = axes.flatten()

    # Quiver skip parameters to prevent overcrowding
    skip_global = (slice(None, None, 4), slice(None, None, 6))
    skip_zoom = (slice(None, None, 2), slice(None, None, 2))

    # -----------------------------------------------------
    # PANEL 0: Global Density + Velocity Vectors
    # -----------------------------------------------------
    ax = ax_arr[0]
    cf = ax.contourf(X, Y, np.log10(density_plot), levels=50, cmap='inferno', vmin=-1.0, vmax=2.5, extend='both')
    plt.colorbar(cf, ax=ax, label=r'$\log_{10}(\rho)$ Global')
    ax.quiver(X[skip_global], Y[skip_global], v_R_cart[skip_global], v_z_cart[skip_global], 
              color='white', alpha=0.6, scale=5.0)
    ax.set_title("Global Density w/ Velocity Vectors", fontsize=14)
    ax.set_xlim(0, 250); ax.set_ylim(0, 250)

    # -----------------------------------------------------
    # PANEL 1: Zoomed Density + Velocity Vectors (Inner torus region)
    # -----------------------------------------------------
    ax = ax_arr[1]
    cf = ax.contourf(X, Y, np.log10(density_plot), levels=50, cmap='inferno', vmin=-1.0, vmax=2.5, extend='both')
    plt.colorbar(cf, ax=ax, label=r'$\log_{10}(\rho)$ Zoomed')
    ax.quiver(X[skip_zoom], Y[skip_zoom], v_R_cart[skip_zoom], v_z_cart[skip_zoom], 
              color='cyan', alpha=0.9, scale=2.0)
    ax.set_title("Torus Zoom-In (Density & Motion)", fontsize=14)
    ax.set_xlim(0, 40); ax.set_ylim(0, 40) # Zoomed to inner 40 r_g

    # -----------------------------------------------------
    # PANEL 2: Radial Velocity (SymLogNorm Divergent)
    # -----------------------------------------------------
    ax = ax_arr[2]
    symnorm = SymLogNorm(linthresh=0.01, linscale=0.5, vmin=-1.0, vmax=1.0, base=10)
    cf = ax.contourf(X, Y, vr_plot, levels=100, cmap='seismic', norm=symnorm, extend='both')
    plt.colorbar(cf, ax=ax, label=r'Radial Velocity $v_r$ (SymLog)')
    ax.set_title("Inflow (Blue) vs Outflow Jet (Red)", fontsize=14)
    ax.set_xlim(0, 250); ax.set_ylim(0, 250)

    # -----------------------------------------------------
    # PANEL 3: Mach Number w/ Sonic Contours
    # -----------------------------------------------------
    ax = ax_arr[3]
    cf = ax.contourf(X, Y, np.log10(mach_plot), levels=50, cmap='RdBu_r', vmin=-2.0, vmax=2.0, extend='both')
    plt.colorbar(cf, ax=ax, label=r'$\log_{10}(M)$')
    try:
        ax.contour(X, Y, np.log10(mach_plot), levels=[0.0], colors='black', linewidths=2.0, linestyles='-')
    except: pass
    ax.set_title("Mach Number (Black Line=Sonic Surface)", fontsize=14)
    ax.set_xlim(0, 250); ax.set_ylim(0, 250)

    # -----------------------------------------------------
    # PANEL 4: Thermodynamic Zoom: Temperature + Pressure Contours
    # -----------------------------------------------------
    ax = ax_arr[4]
    cf = ax.contourf(X, Y, np.log10(temp_plot), levels=50, cmap='hot', vmin=-2.5, vmax=-0.5, extend='both')
    plt.colorbar(cf, ax=ax, label=r'Temperature / Shock Heat $\propto P/\rho$')
    try:
        # Overlay Pressure contours to define the exact shock compression surfaces
        ax.contour(X, Y, np.log10(pressure_plot), levels=15, colors='cyan', linewidths=1.0, alpha=0.5)
    except: pass
    ax.set_title("Shock Constriction Zoom (Temp + P Contours)", fontsize=14)
    ax.set_xlim(0, 40); ax.set_ylim(0, 40)

    # -----------------------------------------------------
    # PANEL 5: Entropy (Funnel definition)
    # -----------------------------------------------------
    ax = ax_arr[5]
    cf = ax.contourf(X, Y, np.log10(entropy_plot), levels=50, cmap='coolwarm', vmin=-2.2, vmax=-1.5, extend='both')
    plt.colorbar(cf, ax=ax, label=r'Entropy $s \propto P/\rho^\gamma$')
    ax.set_title("Entropy Dist. (Polar Funnel Outflow)", fontsize=14)
    ax.set_xlim(0, 250); ax.set_ylim(0, 250)

    # -----------------------------------------------------
    # PANEL 6: Zoomed Specific Angular Momentum 
    # -----------------------------------------------------
    ax = ax_arr[6]
    cf = ax.contourf(X, Y, specific_l_plot, levels=50, cmap='cubehelix', vmin=0.0, vmax=5.0, extend='max')
    plt.colorbar(cf, ax=ax, label=r'Specific Angular Mom ($l$)')
    ax.set_title("Zoomed Keplerian Support", fontsize=14)
    ax.set_xlim(0, 40); ax.set_ylim(0, 40)

    # -----------------------------------------------------
    # PANEL 7: Gradient of L (SymLogNorm to reveal noise/diffusion)
    # -----------------------------------------------------
    ax = ax_arr[7]
    symnorm_grad = SymLogNorm(linthresh=0.001, linscale=0.5, vmin=-0.05, vmax=0.05, base=10)
    cf = ax.contourf(X, Y, grad_l_plot, levels=100, cmap='PiYG', norm=symnorm_grad, extend='both')
    plt.colorbar(cf, ax=ax, label=r'$\nabla_r l$')
    ax.set_title("Conservation Error / $\\nabla_r l$", fontsize=14)
    ax.set_xlim(0, 40); ax.set_ylim(0, 40)

    for ax in ax_arr:
        ax.set_aspect('equal')
        ax.set_xlabel('R = r sin θ', fontsize=12)
        ax.set_ylabel('z = r cos θ', fontsize=12)

    plt.tight_layout(rect=[0, 0, 1, 0.96])

    frame_path = os.path.join(temp_dir, f"frame_{i:04d}.png")
    plt.savefig(frame_path, dpi=100)
    plt.close(fig)

    frames.append(imageio.imread(frame_path))

    if (i + 1) % 5 == 0 or i == 0:
        print(f"  [{i+1:3d}/{len(files)}] Cycle {cycle_num}")

# ── Stitch into GIF ──
gif_path = 'advanced_quantities_animation.gif'
print(f"\nStitching {len(frames)} frames into Advanced GIF...")
imageio.mimsave(gif_path, frames, fps=5)
print(f"✅ Saved: {gif_path}")

# Cleanup
for f in glob.glob(os.path.join(temp_dir, "*.png")):
    os.remove(f)
os.rmdir(temp_dir)
