import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import sys
import os
import glob

# =====================================================
# Load simulation file
# =====================================================

data_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'build', 'output')

# Find the latest file if not provided as argument
if len(sys.argv) > 1:
    filename = sys.argv[1]
else:
    files = glob.glob(os.path.join(data_dir, 'grid_cycle_*.csv'))
    if not files:
        print("No simulation files found.")
        sys.exit()
    files.sort(key=lambda x: int(os.path.basename(x).split('_')[2].split('.')[0]))
    filename = files[-1]

if not os.path.exists(filename):
    print("Simulation file not found:", filename)
    sys.exit()

df = pd.read_csv(filename)

# We want the equatorial profile (theta ~ pi/2)
theta_max = df["theta"].max()
slice_1d = df[df["theta"] == theta_max].sort_values("r")

r_sim = slice_1d["r"].values
if 'v_phi' in slice_1d.columns:
    v_phi = slice_1d["v_phi"].values
else:
    v_phi = np.zeros_like(r_sim)

if "specific_angular_momentum" in slice_1d.columns:
    l_sim = slice_1d["specific_angular_momentum"].values
else:
    l_sim = np.zeros_like(r_sim)

if "ang_mom_gradient_r" in slice_1d.columns:
    grad_l_sim = slice_1d["ang_mom_gradient_r"].values
else:
    grad_l_sim = np.zeros_like(r_sim)

# =====================================================
# Plotting
# =====================================================

fig, axs = plt.subplots(1, 3, figsize=(20, 6))
plt.subplots_adjust(wspace=0.3)

# 1. Plot Azimuthal Velocity v_phi
axs[0].plot(r_sim, v_phi, 'go-', markersize=3, label=r"$v_\phi$")
axs[0].set_xscale("log")
axs[0].set_yscale("log")
axs[0].set_ylabel(r"Azimuthal Velocity ($v_\phi$)")
axs[0].set_xlabel("Radius r")
axs[0].grid(True, which="both", ls="--")
axs[0].legend()

# 2. Plot Specific Angular momentum
axs[1].plot(r_sim, l_sim, 'bo-', markersize=3, label="Simulated l(r)")
if len(l_sim) > 0 and max(l_sim) > 0:
    axs[1].axhline(l_sim[-1], color="r", linestyle="--", label="Injected Boundary l")
axs[1].set_xscale("log")
axs[1].set_ylabel(r"Specific Angular Momentum ($l$)")
axs[1].set_xlabel("Radius r")
axs[1].grid(True, which="both", ls="--")
axs[1].legend()

# 3. Plot Gradient
axs[2].plot(r_sim, grad_l_sim, 'ro-', markersize=3, label=r"$\nabla_r l$")
axs[2].set_xscale("log")
axs[2].axhline(0, color="k", linestyle="--")
if np.max(np.abs(grad_l_sim)) > 0:
    # Scale symmetrically around 0
    limit = max(np.max(np.abs(grad_l_sim)), 0.01)
    axs[2].set_ylim(-limit*1.2, limit*1.2)
axs[2].set_ylabel(r"Radial Gradient ($\nabla_r l$)")
axs[2].set_xlabel("Radius r")
axs[2].grid(True, which="both", ls="--")
axs[2].legend()

cycle_num = os.path.basename(filename).split("_")[2].split(".")[0]
plt.suptitle(f"Equatorial Angular Momentum Profile (Cycle {cycle_num})", fontsize=16)

out = f"plots_done_{cycle_num}.png"
plt.savefig(out, dpi=300, bbox_inches="tight")
print(f"Saved figure: {out}")
