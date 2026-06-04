// initial_condition_sph.cpp
// Bondi initialization in native spherical coordinates
// The HUGE advantage: no velocity projection needed!
// v_r is used directly from the Bondi solution. v_theta = 0 everywhere.
#include "initial_condition_sph.h"

#include <iostream>

void initialize_grid_spherical(std::vector<double> &density,
                               std::vector<double> &v_r,
                               std::vector<double> &v_theta,
                               std::vector<double> &v_phi,
                               std::vector<double> &pressure,
                               const SphericalHydroSolver &solver,
                               const SimulationParams &params) {

  int N_r = solver.get_N_r();
  int N_theta = solver.get_N_theta();

  std::cout << "Initializing Bondi flow on spherical grid..." << std::endl;
  std::cout << "  N_r = " << N_r << ", N_theta = " << N_theta << std::endl;

  for (int i_theta = 0; i_theta < N_theta; i_theta++) {
    for (int i_r = 0; i_r < N_r; i_r++) {

      int idx = solver.get_idx(i_r, i_theta);
      double r = solver.get_r(i_r);

      // Compute Bondi state at this radius
      BondiState bs = compute_bondi_state(r, params);

      double lambda_in = params.lambda_angular_momentum; // Reads config
      double theta = solver.get_theta(i_theta);

      density[idx] = bs.rho;
      v_r[idx] = bs.v_r;
      v_theta[idx] = 0.0;
      v_phi[idx] =
          (lambda_in * std::sin(theta)) / r; // Pre-spin the entire cloud
      pressure[idx] = bs.P;
    }
  }

  // Report initialization statistics
  double rho_min = 1e30, rho_max = -1e30;
  double vr_min = 1e30, vr_max = -1e30;
  int total = N_r * N_theta;
  for (int i = 0; i < total; i++) {
    if (density[i] < rho_min)
      rho_min = density[i];
    if (density[i] > rho_max)
      rho_max = density[i];
    if (v_r[i] < vr_min)
      vr_min = v_r[i];
    if (v_r[i] > vr_max)
      vr_max = v_r[i];
  }

  std::cout << "  Density range: [" << rho_min << ", " << rho_max << "]"
            << std::endl;
  std::cout << "  v_r range: [" << vr_min << ", " << vr_max << "]" << std::endl;
  std::cout << "  Bondi initialization complete." << std::endl;
}
