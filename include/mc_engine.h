// mc_engine.h
// Monte Carlo radiative transfer engine
// Supports both legacy cylindrical and spherical grid photon propagation
#pragma once
#include <random>
#include <string>
#include <vector>

// Photon Bundle Structure
struct PhotonBundle {
  double x;      // Cartesian x position
  double y;      // Cartesian y position
  double z;      // Cartesian z position
  double energy; // Energy in keV
  double initial_energy; // Launch energy in keV
  double weight; // Fractional weight factor f_w

  // Direction vectors (unit vector in Cartesian)
  double dir_x;
  double dir_y;
  double dir_z;
  double emission_time;
  double escape_time;
  double time;
  int scattering_count;
  bool active;
  bool escaped;

  // Legacy cylindrical accessors (for backward compat)
  double r;
};

class MonteCarloEngine {
private:
  std::mt19937 rng; // Mersenne Twister PRNG
  std::uniform_real_distribution<double> uniform_dist;

  // Helper functions
  double calculate_disk_temperature(double r, double M_bh, double m_dot_d);
  double sample_planck_energy(double T);

  // Legacy cylindrical grid lookup
  double get_local_density(double r, double z,
                           const std::vector<double> &density_grid, int N_R,
                           int N_z, double cell_size);

  // Spherical grid lookup: given (x, y, z), find density on the (r, θ) grid
  double get_density_spherical(double x, double y, double z,
                               const std::vector<double> &density,
                               const std::vector<double> &r_faces,
                               int N_r, int N_theta, double dtheta);

  // Find radial cell index using binary search on r_faces
  int find_radial_cell(double r_sph, const std::vector<double> &r_faces,
                       int N_r);

  // Compute electron temperature from local hydro state
  double compute_electron_temperature(double rho, double pressure);

public:
  MonteCarloEngine(int seed = 42);

  // Spawn photons from the accretion disk
  void spawn_photons(std::vector<PhotonBundle> &photons, int num_bundles,
                     double M_bh, double m_dot_d, double R_ms, double R_out);

  // Spawn photons from a central lamp-post on the polar axis
  void spawn_lamp_post_photons(std::vector<PhotonBundle> &photons,
                               int num_bundles, double lamp_height,
                               double energy_min_keV,
                               double energy_max_keV,
                               double power_law_index,
                               double emission_start,
                               double emission_duration);

  // Klein-Nishina cross section
  double klein_nishina_cross_section(double E_photon, double gamma_e,
                                     double mu, double v_e);

  // Maxwell-Juttner electron sampling
  double sample_electron_gamma(double T_e);

  // 3D Compton scattering kinematics
  double perform_3d_scattering(PhotonBundle &photon, double Te_local);

  // ── NEW: Spherical grid photon propagation ──
  // Propagates photons through the spherical (r, θ) hydro grid
  void propagate_photons_spherical(
      std::vector<PhotonBundle> &photons,
      const std::vector<double> &density,
      const std::vector<double> &pressure,
      std::vector<double> &delta_E_grid,
      const std::vector<double> &r_faces,
      int N_r, int N_theta, double dtheta,
      double r_g, double R_out);

  // Legacy cylindrical propagation (kept for backward compat)
  void propagate_photons(std::vector<PhotonBundle> &photons,
                         const std::vector<double> &density_grid,
                         std::vector<double> &delta_E_grid, int N_R, int N_z,
                         double cell_size, double r_g, double R_out);

  // Save escaped photon spectrum
  void save_spectrum(const std::vector<PhotonBundle> &photons,
                     const std::string &filename, double R_out);

  // Save post-processing event list for lag analysis
  void save_photon_events(const std::vector<PhotonBundle> &photons,
                          const std::string &filename);
};
