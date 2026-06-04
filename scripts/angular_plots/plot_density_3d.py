"""
3D Surface Plot of log10(Density) — First Quadrant Only (R >= 0, z >= 0)
Reads the latest grid_cycle CSV and plots density as a 3D surface
over the meridional (R, z) plane.
"""
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib import cm
from matplotlib.colors import Normalize
import numpy as np
import glob
import os

# ── Locate data ──────────────────────────────────────────────
data_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'build', 'output')
files = glob.glob(os.path.join(data_dir, 'grid_cycle_*.csv'))
files.sort(key=lambda x: int(os.path.basename(x).split('_')[2].split('.')[0]))

if not files:
    print("No grid_cycle CSV files found!")
    exit()

# Use the latest snapshot (change index for earlier ones, e.g. files[0])
file = files[-1]
cycle_num = os.path.basename(file).split('_')[2].split('.')[0]
print(f"Plotting cycle {cycle_num}: {file}")

# ── Read and reshape ─────────────────────────────────────────
df = pd.read_csv(file)
N_r = len(df['r'].unique())
N_theta = len(df['theta'].unique())

r = df['r'].values.reshape((N_theta, N_r))
theta = df['theta'].values.reshape((N_theta, N_r))
density = df['density'].values.reshape((N_theta, N_r))

# First-quadrant Cartesian projection
R = r * np.sin(theta)   # cylindrical radius  (x-axis, >= 0)
Z = r * np.cos(theta)   # height along pole   (y-axis, >= 0)

# Mask out floor values for cleaner visuals
physical = density > 5.0e-6
log_rho = np.where(physical, np.log10(density), np.nan)

# ── 3D Surface Plot ──────────────────────────────────────────
fig = plt.figure(figsize=(14, 10))
ax = fig.add_subplot(111, projection='3d')

# Color normalisation
vmin, vmax = -1.0, 2.5
norm = Normalize(vmin=vmin, vmax=vmax)

surf = ax.plot_surface(
    R, Z, log_rho,
    cmap='inferno',
    norm=norm,
    edgecolor='none',
    alpha=0.92,
    rstride=1,
    cstride=1,
    antialiased=True,
)

# Colorbar
cbar = fig.colorbar(surf, ax=ax, shrink=0.55, aspect=15, pad=0.08)
cbar.set_label(r'$\log_{10}(\rho)$', fontsize=14)

# Labels and title
ax.set_xlabel('R = r sin θ', fontsize=12, labelpad=10)
ax.set_ylabel('z = r cos θ', fontsize=12, labelpad=10)
ax.set_zlabel(r'$\log_{10}(\rho)$', fontsize=12, labelpad=10)
ax.set_title(f'3D Density Surface — Cycle {cycle_num}  (1st Quadrant)', fontsize=15)

# Viewing angle (elevation, azimuth) — tweak to taste
ax.view_init(elev=30, azim=-55)

ax.set_xlim(0, 250)
ax.set_ylim(0, 250)

plt.tight_layout()

out_path = os.path.join(os.path.dirname(__file__), f'density_3d_cycle_{cycle_num}.png')
plt.savefig(out_path, dpi=150, bbox_inches='tight')
print(f"Saved to {out_path}")
plt.show()
