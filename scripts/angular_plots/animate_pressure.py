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
temp_dir = "temp_frames_pressure"
os.makedirs(temp_dir, exist_ok=True)

print(f"Found {len(files)} CSV files. Generating Pressure frames...")

for i, file in enumerate(files):
    df = pd.read_csv(file)
    N_r = len(df['r'].unique())
    N_theta = len(df['theta'].unique())
    r = df['r'].values.reshape((N_theta, N_r))
    theta = df['theta'].values.reshape((N_theta, N_r))
    density = df['density'].values.reshape((N_theta, N_r))
    pressure = df['pressure'].values.reshape((N_theta, N_r))
    
    physical = density > 5.0e-6
    plot_data = np.where(physical, pressure, np.nan)
    X = r * np.sin(theta)
    Y = r * np.cos(theta)

    plt.figure(figsize=(10, 8))
    plt.contourf(X, Y, np.log10(plot_data), levels=50, cmap='magma', vmin=-2.5, vmax=1.5, extend='both')
    plt.colorbar(label=r'$\log_{10}$(Pressure)')
    cycle_num = os.path.basename(file).split('_')[2].split('.')[0]
    plt.title(f'Pressure — Cycle {cycle_num}')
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

gif_path = 'pressure_animation.gif'
imageio.mimsave(gif_path, frames, fps=5)
print(f"Saved animation to {gif_path}")

for f in glob.glob(os.path.join(temp_dir, "*.png")): os.remove(f)
os.rmdir(temp_dir)
