import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import glob
import os
import imageio.v2 as imageio

# 1. Find all grid_cycle_*.csv files and sort numerically
data_dir = os.path.join(os.path.dirname(__file__), '..', 'build', 'output')
files = glob.glob(os.path.join(data_dir, 'grid_cycle_*.csv'))
files.sort(key=lambda x: int(os.path.basename(x).split('_')[2].split('.')[0]))

if not files:
    print("No grid_cycle CSV files found!")
    exit()

frames = []
temp_dir = "temp_frames"
os.makedirs(temp_dir, exist_ok=True)

print(f"Found {len(files)} CSV files. Generating frames...")

# 2. Generate frames from spherical data
for i, file in enumerate(files):
    df = pd.read_csv(file)

    N_r = len(df['r'].unique())
    N_theta = len(df['theta'].unique())

    r = df['r'].values.reshape((N_theta, N_r))
    theta = df['theta'].values.reshape((N_theta, N_r))
    density = df['density'].values.reshape((N_theta, N_r))

    # Convert to Cartesian for plotting
    X = r * np.sin(theta)
    Y = r * np.cos(theta)

    plt.figure(figsize=(10, 8))
    plt.contourf(X, Y, np.log10(density), levels=50, cmap='inferno', vmin=-1.0, vmax=4.0)
    plt.colorbar(label='Log₁₀(Density)')

    cycle_num = file.split('_')[2].split('.')[0]
    plt.title(f'Spherical Bondi Accretion: Cycle {cycle_num}')
    plt.xlabel('R (= r sin θ)')
    plt.ylabel('z (= r cos θ)')
    plt.axis('equal')

    plt.xlim(0, 250)
    plt.ylim(0, 250)

    frame_path = os.path.join(temp_dir, f"frame_{i:04d}.png")
    # Draw Bondi radius as a quarter-circle
    angles = np.linspace(0, np.pi/2, 100)
    r_B = 1/(0.1)**2
    plt.plot(r_B * np.sin(angles), r_B * np.cos(angles), 'w--', linewidth=1.5, label=f'$r_B = {r_B:.0f}$')
    plt.legend(loc='upper right')

    plt.savefig(frame_path, dpi=100)
    plt.close()

    frames.append(imageio.imread(frame_path))

    if (i + 1) % 10 == 0:
        print(f"Processed {i + 1}/{len(files)} frames...")

# 3. Stitch frames into GIF
gif_path = 'accretion_animation_spherical.gif'
print(f"Stitching {len(frames)} frames into GIF...")
imageio.mimsave(gif_path, frames, fps=15)
print(f"\nSuccess! Saved animation to {gif_path}")

# 4. Cleanup
for f in glob.glob(os.path.join(temp_dir, "*.png")):
    os.remove(f)
os.rmdir(temp_dir)
