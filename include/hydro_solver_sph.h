// hydro_solver_sph.h
// Spherical (r, theta) finite volume hydrodynamic solver
// for Bondi accretion with Paczynski-Wiita potential
#pragma once
#include "config.h"
#include <iostream>
#include <string>
#include <vector>

class SphericalHydroSolver {
private:
  double M_bh;
  double r_g;
  int N_r;
  int N_theta;
  double r_min;
  double r_max;
  double dtheta;
  int log_grid;
  int flow_model;
  SimulationParams params;

  // Precomputed grid arrays for efficiency
  std::vector<double> r_centers;     // r at cell centers
  std::vector<double> r_faces;       // r at cell interfaces (N_r + 1 faces)
  std::vector<double> dr_cells;      // Physical width of each radial cell
  std::vector<double> theta_centers; // theta at cell centers
  std::vector<double> theta_faces;   // theta at cell interfaces (N_theta + 1)

  // Pre-allocated work arrays (avoid per-step allocation)
  std::vector<double> U_mass, U_mom_r, U_mom_theta, U_mom_phi, U_eng;
  std::vector<double> F_mass, F_mom_r, F_mom_theta, F_mom_phi, F_eng;
  std::vector<double> G_mass, G_mom_r, G_mom_theta, G_mom_phi, G_eng;

  void build_grid();      // Precompute all grid arrays
  void allocate_work();   // Pre-allocate work vectors

public:
  SphericalHydroSolver(const SimulationParams &params);

  // Get precomputed coordinates
  double get_r(int i_r) const { return r_centers[i_r]; }
  double get_theta(int i_theta) const { return theta_centers[i_theta]; }
  double get_r_face(int i_r) const { return r_faces[i_r]; }
  double get_theta_face(int i_theta) const { return theta_faces[i_theta]; }
  double get_dr(int i_r) const { return dr_cells[i_r]; }

  // Helper to get 1D index from 2D (i_r, i_theta)
  int get_idx(int i_r, int i_theta) const { return (i_theta * N_r) + i_r; }

  // Gravity: dPhi/dr for Paczynski-Wiita
  double calculate_gravity_gradient_r(double r);

  // minmod slope limiter
  double minmod(double a, double b);

  // Compute CFL-limited timestep
  double compute_cfl_dt(const std::vector<double> &density,
                        const std::vector<double> &v_r,
                        const std::vector<double> &v_theta,
                        const std::vector<double> &v_phi,
                        const std::vector<double> &pressure,
                        double cfl_number);

  // Compute source-term stability timestep for cooling and alpha viscosity
  double compute_physics_dt(const std::vector<double> &density,
                            const std::vector<double> &v_phi,
                            const std::vector<double> &pressure) const;

  // Boundary conditions
  void apply_boundary_conditions(std::vector<double> &density,
                                 std::vector<double> &v_r,
                                 std::vector<double> &v_theta,
                                 std::vector<double> &v_phi,
                                 std::vector<double> &pressure);

  // Main TVD evolution step
  void step_tvd(std::vector<double> &density, std::vector<double> &v_r,
                std::vector<double> &v_theta, std::vector<double> &v_phi,
                std::vector<double> &pressure, double dt);

  // Radiative feedback
  void apply_radiative_feedback(std::vector<double> &density,
                                std::vector<double> &pressure,
                                const std::vector<double> &delta_E_grid);

  // Operator-split local cooling and alpha-viscosity sources
  void apply_physics_sources(const std::vector<double> &density,
                             std::vector<double> &v_phi,
                             std::vector<double> &pressure, double dt);

  // Save grid data
  void save_grid_data(const std::vector<double> &density,
                      const std::vector<double> &v_r,
                      const std::vector<double> &v_theta,
                      const std::vector<double> &v_phi,
                      const std::vector<double> &pressure,
                      const std::string &filename);

  // Accessors
  int get_N_r() const { return N_r; }
  int get_N_theta() const { return N_theta; }
  int get_total_cells() const { return N_r * N_theta; }
  double get_dtheta() const { return dtheta; }

  // Grid arrays (needed by MC engine for spherical lookup)
  const std::vector<double> &get_r_faces() const { return r_faces; }
  const std::vector<double> &get_r_centers_vec() const { return r_centers; }
};
