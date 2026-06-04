import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import glob
import os
import imageio.v2 as imageio

data_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'build', 'output')
files = glob.glob(os.path.join(data_dir, 'grid_cycle_*.csv'))
files.sort(key=lambda x: int(os.path.basename(x).split('_')[2].split('.')[0]))

if not files:
    print("No grid_cycle CSV files found!")
    exit()

frames = []
temp_dir = "temp_frames_mach"
os.makedirs(temp_dir, exist_ok=True)

print(f"Found {len(files)} CSV files. Generating Mach number frames...")

gamma = 4.0 / 3.0
RHO_FLOOR = 1.0e-6

for i, file in enumerate(files):
    df = pd.read_csv(file)

    N_r = len(df['r'].unique())
    N_theta = len(df['theta'].unique())

    r = df['r'].values.reshape((N_theta, N_r))
    theta = df['theta'].values.reshape((N_theta, N_r))
    density = df['density'].values.reshape((N_theta, N_r))
    vr = df['v_r'].values.reshape((N_theta, N_r))
    vt = df['v_theta'].values.reshape((N_theta, N_r))
    
    # Handle optional vphi gracefully
    if 'v_phi' in df:
        vphi = df['v_phi'].values.reshape((N_theta, N_r))
    else:
        vphi = np.zeros_like(vr)
        
    pressure = df['pressure'].values.reshape((N_theta, N_r))

    v_total = np.sqrt(vr**2 + vt**2 + vphi**2)
    cs = np.sqrt(gamma * np.maximum(pressure, 1e-30) / np.maximum(density, 1e-30))
    mach = v_total / np.maximum(cs, 1e-30)

    physical = density > 5.0 * RHO_FLOOR
    mach_plot = np.where(physical, mach, np.nan)

    X = r * np.sin(theta)
    Y = r * np.cos(theta)

    plt.figure(figsize=(10, 8))
    plt.contourf(X, Y, np.log10(mach_plot), levels=50, cmap='RdBu_r',
                 vmin=-2, vmax=2, extend='both')
    plt.colorbar(label=r'$\log_{10}$(Mach Number)')

    try:
        plt.contour(X, Y, np.log10(mach_plot), levels=[0.0],
                   colors='black', linewidths=2, linestyles='-')
    except:
        pass

    cycle_num = os.path.basename(file).split('_')[2].split('.')[0]
    plt.title(f'Mach Number — Cycle {cycle_num}  (black = sonic surface)')
    plt.xlabel('R (= r sin θ)')
    plt.ylabel('z (= r cos θ)')
    plt.xlim(0, 250)
    plt.ylim(0, 250)

    frame_path = os.path.join(temp_dir, f"frame_{i:04d}.png")
    plt.savefig(frame_path, dpi=100)
    plt.close()

    frames.append(imageio.imread(frame_path))
    
    if (i + 1) % 10 == 0:
        print(f"Processed {i + 1}/{len(files)}")

gif_path = 'mach_animation.gif'
imageio.mimsave(gif_path, frames, fps=5)
print(f"Saved animation to {gif_path}")

for f in glob.glob(os.path.join(temp_dir, "*.png")): os.remove(f)
os.rmdir(temp_dir)
