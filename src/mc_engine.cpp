// mc_engine.cpp
// Monte Carlo radiative transfer engine with spherical grid support
#include "mc_engine.h"
#include "constants.h"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>

using namespace PhysConst;

MonteCarloEngine::MonteCarloEngine(int seed)
    : rng(seed), uniform_dist(0.0, 1.0) {}

// ============================================================
// DISK TEMPERATURE (Shakura-Sunyaev SS73)
// ============================================================
double MonteCarloEngine::calculate_disk_temperature(double r, double M_bh,
                                                    double m_dot_d) {
  if (r <= 3.0)
    return 0.0; // Inside marginally stable orbit

  double term1 = 5.0e7 * std::pow(M_bh, -0.5) * std::pow(m_dot_d, 0.25);
  double term2 = std::pow(2.0 * r, -0.75);
  double term3 = std::pow(1.0 - std::sqrt(3.0 / r), 0.25);

  return term1 * term2 * term3;
}

// ============================================================
// PLANCK SPECTRUM SAMPLING (rejection method)
// ============================================================
double MonteCarloEngine::sample_planck_energy(double T) {
  double kT = K_B * T;
  if (kT <= 0.0)
    return 0.0;

  double E, p, p_test;
  do {
    E = uniform_dist(rng) * 15.0 * kT;
    p = (E * E) / (std::exp(E / kT) - 1.0);
    p_test = uniform_dist(rng) * (1.2 * kT * kT);
  } while (p_test > p);

  return E;
}

// ============================================================
// SPAWN PHOTONS from accretion disk (now in 3D Cartesian)
// ============================================================
void MonteCarloEngine::spawn_photons(std::vector<PhotonBundle> &photons,
                                     int num_bundles, double M_bh,
                                     double m_dot_d, double R_ms,
                                     double R_out) {
  photons.clear();
  photons.reserve(num_bundles);

  for (int i = 0; i < num_bundles; ++i) {
    PhotonBundle bundle;
    bundle.active = true;
    bundle.escaped = false;
    bundle.time = 0.0;
    bundle.emission_time = 0.0;
    bundle.escape_time = -1.0;
    bundle.scattering_count = 0;

    // Spawn on the disk (equatorial plane, z=0)
    // Random azimuthal angle for 3D position
    double r_disk = R_ms + uniform_dist(rng) * (R_out - R_ms);
    double phi_pos = uniform_dist(rng) * 2.0 * PI;

    bundle.x = r_disk * std::cos(phi_pos);
    bundle.y = r_disk * std::sin(phi_pos);
    bundle.z = 0.0;
    bundle.r = r_disk; // Legacy

    double T_local = calculate_disk_temperature(r_disk, M_bh, m_dot_d);
    bundle.energy = sample_planck_energy(T_local);
    bundle.initial_energy = bundle.energy;
    bundle.weight = 1.0;

    // Random direction — biased upward from disk
    double costheta = uniform_dist(rng); // 0 to 1 (upward hemisphere)
    double sintheta = std::sqrt(1.0 - costheta * costheta);
    double phi_dir = uniform_dist(rng) * 2.0 * PI;

    bundle.dir_x = sintheta * std::cos(phi_dir);
    bundle.dir_y = sintheta * std::sin(phi_dir);
    bundle.dir_z = costheta;

    photons.push_back(bundle);
  }
}

void MonteCarloEngine::spawn_lamp_post_photons(
    std::vector<PhotonBundle> &photons, int num_bundles, double lamp_height,
    double energy_min_keV, double energy_max_keV, double power_law_index,
    double emission_start, double emission_duration) {
  photons.clear();
  photons.reserve(num_bundles);

  energy_min_keV = std::max(energy_min_keV, 1.0e-6);
  energy_max_keV = std::max(energy_max_keV, energy_min_keV);

  for (int i = 0; i < num_bundles; ++i) {
    PhotonBundle bundle;
    bundle.x = 0.0;
    bundle.y = 0.0;
    bundle.z = lamp_height;
    bundle.r = 0.0;
    bundle.active = true;
    bundle.escaped = false;
    bundle.weight = 1.0;
    bundle.emission_time =
        emission_start + emission_duration * uniform_dist(rng);
    bundle.time = bundle.emission_time;
    bundle.escape_time = -1.0;
    bundle.scattering_count = 0;

    if (std::abs(power_law_index - 1.0) < 1.0e-12) {
      double ratio = energy_max_keV / energy_min_keV;
      bundle.energy = energy_min_keV * std::pow(ratio, uniform_dist(rng));
    } else {
      double exponent = 1.0 - power_law_index;
      double lo = std::pow(energy_min_keV, exponent);
      double hi = std::pow(energy_max_keV, exponent);
      bundle.energy =
          std::pow(lo + (hi - lo) * uniform_dist(rng), 1.0 / exponent);
    }
    bundle.initial_energy = bundle.energy;

    double costheta = 1.0 - 2.0 * uniform_dist(rng);
    double sintheta = std::sqrt(std::max(0.0, 1.0 - costheta * costheta));
    double phi = 2.0 * PI * uniform_dist(rng);
    bundle.dir_x = sintheta * std::cos(phi);
    bundle.dir_y = sintheta * std::sin(phi);
    bundle.dir_z = costheta;

    photons.push_back(bundle);
  }
}

// ============================================================
// BINARY SEARCH: Find radial cell index from spherical r
// ============================================================
int MonteCarloEngine::find_radial_cell(double r_sph,
                                       const std::vector<double> &r_faces,
                                       int N_r) {
  // r_faces has N_r + 1 elements: [r_face[0], r_face[1], ..., r_face[N_r]]
  // We want to find i such that r_face[i] <= r_sph < r_face[i+1]

  if (r_sph < r_faces[0] || r_sph >= r_faces[N_r]) {
    return -1; // Out of grid
  }

  // Binary search
  int lo = 0, hi = N_r - 1;
  while (lo < hi) {
    int mid = (lo + hi) / 2;
    if (r_sph < r_faces[mid + 1]) {
      hi = mid;
    } else {
      lo = mid + 1;
    }
  }
  return lo;
}

// ============================================================
// SPHERICAL GRID DENSITY LOOKUP
// ============================================================
double MonteCarloEngine::get_density_spherical(
    double x, double y, double z,
    const std::vector<double> &density,
    const std::vector<double> &r_faces,
    int N_r, int N_theta, double dtheta) {

  // Compute spherical coordinates from Cartesian
  double r_sph = std::sqrt(x * x + y * y + z * z);
  double theta = std::acos(std::abs(z) / (r_sph + 1.0e-30)); // 0 at pole, pi/2 at equator

  // Exploit axisymmetry: we only simulate 0 <= θ <= π/2
  // Map the full sphere into the first quadrant
  if (theta > PI / 2.0) {
    theta = PI - theta; // Reflection symmetry
  }

  // Find radial cell
  int i_r = find_radial_cell(r_sph, r_faces, N_r);
  if (i_r < 0) return RHO_FLOOR; // Outside grid

  // Find angular cell (uniform θ spacing)
  int i_theta = static_cast<int>(theta / dtheta);
  if (i_theta < 0) i_theta = 0;
  if (i_theta >= N_theta) i_theta = N_theta - 1;

  int idx = i_theta * N_r + i_r;
  return density[idx];
}

// ============================================================
// ELECTRON TEMPERATURE from hydro state
// ============================================================
double MonteCarloEngine::compute_electron_temperature(double rho,
                                                      double pressure) {
  // For a single-temperature fluid:
  // T = P / (rho * k_B) in code units
  // But we need T in Kelvin for the scattering physics.
  //
  // In our geometric units (G=c=1), the temperature in energy units is:
  //   kT = (P / rho) * m_p * c^2
  // where m_p c^2 ~ 938 MeV = 938000 keV
  //
  // So T_e (in Kelvin) = (P / rho) * m_p_c2 / k_B
  //
  // For electron temperature specifically, in a two-temperature plasma
  // ions are hotter by a factor of m_p/m_e ~ 1836.
  // We assume T_e ~ T_i / 10 as a common approximation for RIAFs.

  if (rho < RHO_FLOOR) return 1.0e6; // Cold floor

  const double m_p_c2_keV = 938272.0; // Proton rest mass in keV
  double kT_code = pressure / rho;    // In code units (c=1, so this is v^2)

  // Convert to Kelvin: kT [keV] = kT_code * m_p_c2 [keV]
  // Then T [K] = kT [keV] / k_B [keV/K]
  double kT_keV = kT_code * m_p_c2_keV;
  double T_ion = kT_keV / K_B; // Ion temperature in Kelvin

  // Electron temperature (RIAF approximation: T_e ~ T_i / 10)
  double T_e = T_ion / 10.0;

  // Clamp to physical range
  T_e = std::max(T_e, 1.0e6);   // Min 10^6 K
  T_e = std::min(T_e, 1.0e12);  // Max 10^12 K

  return T_e;
}

// ============================================================
// SPHERICAL GRID PHOTON PROPAGATION (the main new function)
// ============================================================
void MonteCarloEngine::propagate_photons_spherical(
    std::vector<PhotonBundle> &photons,
    const std::vector<double> &density,
    const std::vector<double> &pressure,
    std::vector<double> &delta_E_grid,
    const std::vector<double> &r_faces,
    int N_r, int N_theta, double dtheta,
    double r_g, double R_out) {

  // Step size: fraction of the smallest cell
  double dr_min = r_faces[1] - r_faces[0]; // Innermost cell width
  double dl = dr_min * 0.5;                // Half the smallest cell
  double r_absorb = 1.5 * r_g;

  int completed = 0;
  int total = static_cast<int>(photons.size());

  for (auto &photon : photons) {
    if (!photon.active) {
      completed++;
      continue;
    }

    // Sample optical depth to next scattering
    double tau_target = -std::log(1.0 - uniform_dist(rng));
    double tau_current = 0.0;

    // Maximum steps to prevent infinite loops
    int max_steps = 100000;
    int step_count = 0;

    while (tau_current < tau_target && step_count < max_steps) {
      step_count++;

      // Advance photon position
      photon.x += photon.dir_x * dl;
      photon.y += photon.dir_y * dl;
      photon.z += photon.dir_z * dl;
      photon.time += dl;

      // Check boundaries
      double r_sph = std::sqrt(photon.x * photon.x +
                               photon.y * photon.y +
                               photon.z * photon.z);

      if (r_sph > R_out) {
        photon.active = false; // Escaped
        photon.escaped = true;
        photon.escape_time = photon.time;
        break;
      }
      if (r_sph < r_absorb) {
        photon.active = false; // Absorbed by BH
        photon.escaped = false;
        photon.escape_time = -1.0;
        break;
      }

      // Look up local density on the spherical grid
      double rho_local = get_density_spherical(
          photon.x, photon.y, photon.z,
          density, r_faces, N_r, N_theta, dtheta);

      // Compute opacity
      double sigma = klein_nishina_cross_section(photon.energy, 1.0, 0.0, 0.0);

      // Accumulate optical depth
      // n_e ≈ rho / m_p (number density), so tau = n_e * sigma * dl
      // We use (rho * 10.0) as the opacity scaling factor (consistent with
      // original)
      tau_current += (rho_local * 10.0) * sigma * dl;
    }

    // Scattering event
    if (photon.active && tau_current >= tau_target) {
      // Find the cell this photon is in
      double r_sph = std::sqrt(photon.x * photon.x +
                               photon.y * photon.y +
                               photon.z * photon.z);
      double theta = std::acos(std::abs(photon.z) / (r_sph + 1.0e-30));
      if (theta > PI / 2.0) theta = PI - theta;

      int i_r = find_radial_cell(r_sph, r_faces, N_r);
      int i_theta = static_cast<int>(theta / dtheta);
      if (i_theta >= N_theta) i_theta = N_theta - 1;
      if (i_theta < 0) i_theta = 0;

      if (i_r >= 0 && i_r < N_r) {
        int idx = i_theta * N_r + i_r;

        // Compute electron temperature from hydro state
        double Te_local = compute_electron_temperature(density[idx],
                                                       pressure[idx]);

        // Perform Compton scattering
        double energy_change = perform_3d_scattering(photon, Te_local);
        photon.scattering_count++;

        // Deposit energy exchange into the grid
        delta_E_grid[idx] += energy_change * photon.weight;
      }
    }

    completed++;
    if (completed % 1000 == 0 || completed == total) {
      std::cout << "\rPhoton transport: " << completed << " / " << total
                << " (" << (completed * 100 / total) << "%)" << std::flush;
    }
  }
  std::cout << std::endl;
}

// ============================================================
// KLEIN-NISHINA CROSS SECTION
// ============================================================
double MonteCarloEngine::klein_nishina_cross_section(double E_photon,
                                                     double gamma_e,
                                                     double mu,
                                                     double v_e) {
  double x = (2.0 * E_photon / M_E_C2) * gamma_e * (1.0 - mu * v_e);

  if (x < 1e-4) {
    return 1.0; // Thomson limit
  }

  double term1 = (1.0 - (4.0 / x) - (8.0 / (x * x))) * std::log(1.0 + x);
  double term2 = 0.5 + (8.0 / x) - (0.5 / ((1.0 + x) * (1.0 + x)));

  return (0.75 / x) * (term1 + term2);
}

// ============================================================
// MAXWELL-JUTTNER ELECTRON SAMPLING
// ============================================================
double MonteCarloEngine::sample_electron_gamma(double T_e) {
  double theta = (K_B * T_e) / M_E_C2;

  if (theta < 1e-4)
    return 1.0;

  double gamma_val, p, p_test;
  do {
    gamma_val = 1.0 + uniform_dist(rng) * 20.0 * theta;
    double beta = std::sqrt(1.0 - 1.0 / (gamma_val * gamma_val));
    p = gamma_val * beta * std::exp(-gamma_val / theta);
    p_test = uniform_dist(rng) * (theta * std::exp(-1.0));
  } while (p_test > p);

  return gamma_val;
}

// ============================================================
// 3D COMPTON SCATTERING
// ============================================================
double MonteCarloEngine::perform_3d_scattering(PhotonBundle &photon,
                                               double Te_local) {
  double E_initial = photon.energy;

  // Sample a thermal electron Lorentz factor
  double gamma_e = sample_electron_gamma(Te_local);
  double theta = (K_B * Te_local) / M_E_C2;

  // Energy exchange includes thermal boost from electron
  double delta_E = E_initial * (4.0 * theta * gamma_e - (E_initial / M_E_C2));

  photon.energy += delta_E;
  if (photon.energy < 1.0e-6) photon.energy = 1.0e-6; // Floor

  // Isotropic redistribution in the electron rest frame
  double costh = 1.0 - 2.0 * uniform_dist(rng);
  double sinth = std::sqrt(std::max(0.0, 1.0 - costh * costh));
  double phi = 2.0 * PI * uniform_dist(rng);

  photon.dir_x = sinth * std::cos(phi);
  photon.dir_y = sinth * std::sin(phi);
  photon.dir_z = costh;

  return delta_E;
}

// ============================================================
// LEGACY CYLINDRICAL PROPAGATION (kept for backward compat)
// ============================================================
double
MonteCarloEngine::get_local_density(double r, double z,
                                    const std::vector<double> &density_grid,
                                    int N_R, int N_z, double cell_size) {
  int i_R = static_cast<int>(std::abs(r) / cell_size);
  int i_z = static_cast<int>(std::abs(z) / cell_size);

  if (i_R >= N_R || i_z >= N_z)
    return RHO_FLOOR;

  int idx = (i_z * N_R) + i_R;
  return density_grid[idx];
}

void MonteCarloEngine::propagate_photons(
    std::vector<PhotonBundle> &photons, const std::vector<double> &density_grid,
    std::vector<double> &delta_E_grid, int N_R, int N_z, double cell_size,
    double r_g, double R_out) {

  double dl = cell_size * 0.1;
  double r_absorb = 1.5 * r_g;
  int completed_photons = 0;
  int total_photons = static_cast<int>(photons.size());

  for (auto &photon : photons) {
    if (!photon.active)
      continue;

    double tau_target = -std::log(1.0 - uniform_dist(rng));
    double tau_current = 0.0;

    while (tau_current < tau_target) {
      photon.r += photon.dir_x * dl; // Legacy: dir_x maps to old dir_r
      photon.z += photon.dir_z * dl;
      photon.time += dl;

      double r_spherical =
          std::sqrt(photon.r * photon.r + photon.z * photon.z);
      if (r_spherical > R_out || std::abs(photon.z) > R_out) {
        photon.active = false;
        photon.escaped = true;
        photon.escape_time = photon.time;
        break;
      }
      if (r_spherical < r_absorb) {
        photon.active = false;
        photon.escaped = false;
        photon.escape_time = -1.0;
        break;
      }

      double rho_local = get_local_density(photon.r, photon.z, density_grid,
                                           N_R, N_z, cell_size);
      double sigma = klein_nishina_cross_section(photon.energy, 1.0, 0.0, 0.0);

      tau_current += (rho_local * 10.0) * sigma * dl;
    }

    if (photon.active && tau_current >= tau_target) {
      double Te_local = 1e9;
      double energy_change = perform_3d_scattering(photon, Te_local);
      photon.scattering_count++;

      int i_R = static_cast<int>(std::abs(photon.r) / cell_size);
      int i_z = static_cast<int>(std::abs(photon.z) / cell_size);
      if (i_R < N_R && i_z < N_z) {
        int idx = (i_z * N_R) + i_R;
        delta_E_grid[idx] += energy_change * photon.weight;
      }
    }

    completed_photons++;
    if (completed_photons % 1000 == 0 || completed_photons == total_photons) {
      std::cout << "\rPhoton transport (legacy): " << completed_photons << " / "
                << total_photons << " ("
                << (completed_photons * 100 / total_photons) << "%)"
                << std::flush;
    }
  }
  std::cout << std::endl;
}

// ============================================================
// SAVE SPECTRUM
// ============================================================
void MonteCarloEngine::save_spectrum(const std::vector<PhotonBundle> &photons,
                                     const std::string &filename,
                                     double R_out) {
  std::ofstream file(filename);
  file << "Energy_keV,Time_rg_c,Weight\n";

  int count = 0;
  for (const auto &p : photons) {
    double r_sph = std::sqrt(p.x * p.x + p.y * p.y + p.z * p.z);
    if (!p.active && r_sph >= R_out * 0.98) {
      file << p.energy << "," << p.time << "," << p.weight << "\n";
      count++;
    }
  }
  file.close();
  std::cout << "Spectrum saved: " << filename
            << " (" << count << " escaped photons)" << std::endl;
}

void MonteCarloEngine::save_photon_events(
    const std::vector<PhotonBundle> &photons, const std::string &filename) {
  std::ofstream file(filename);
  file << "photon_id,emission_time,escape_time,travel_time,initial_energy_keV,"
          "final_energy_keV,weight,scattering_count,escaped,x,y,z\n";

  for (std::size_t i = 0; i < photons.size(); ++i) {
    const PhotonBundle &p = photons[i];
    double travel_time =
        (p.escaped && p.escape_time >= p.emission_time)
            ? (p.escape_time - p.emission_time)
            : -1.0;
    file << i << "," << p.emission_time << "," << p.escape_time << ","
         << travel_time << "," << p.initial_energy << "," << p.energy << ","
         << p.weight << "," << p.scattering_count << ","
         << (p.escaped ? 1 : 0) << "," << p.x << "," << p.y << "," << p.z
         << "\n";
  }
  file.close();
  std::cout << "Photon events saved: " << filename << " (" << photons.size()
            << " photons)" << std::endl;
}
