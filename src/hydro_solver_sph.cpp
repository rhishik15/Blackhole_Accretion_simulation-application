// hydro_solver_sph.cpp
// Spherical (r, theta) finite volume hydrodynamic solver
// Implements TVD + HLLC with r²-weighted radial fluxes and sin(θ)-weighted
// angular fluxes, plus spherical geometric source terms.
#include "hydro_solver_sph.h"
#include "bondi_solution.h"
#include "constants.h"
#include "hllc_solver.h"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

using namespace PhysConst;

namespace {

double finite_or_floor(double value, double floor_value) {
  if (!std::isfinite(value) || value < floor_value) {
    return floor_value;
  }
  return value;
}

double finite_or_zero(double value) {
  return std::isfinite(value) ? value : 0.0;
}

double safe_temperature_code(double rho, double p) {
  return finite_or_floor(p, P_FLOOR) / finite_or_floor(rho, RHO_FLOOR);
}

} // namespace

// ============================================================
// CONSTRUCTOR
// ============================================================
SphericalHydroSolver::SphericalHydroSolver(const SimulationParams &params)
    : M_bh(params.M_bh), r_g(params.r_g), N_r(params.N_r),
      N_theta(params.N_theta), r_min(params.r_min), r_max(params.r_max),
      dtheta(params.dtheta), log_grid(params.log_grid),
      flow_model(params.flow_model), params(params) {
  build_grid();
  allocate_work();
}

// ============================================================
// GRID CONSTRUCTION
// ============================================================
void SphericalHydroSolver::build_grid() {
  r_centers.resize(N_r);
  r_faces.resize(N_r + 1);
  dr_cells.resize(N_r);

  if (log_grid == 1) {
    double log_ratio = std::log(r_max / r_min);
    for (int i = 0; i <= N_r; i++) {
      r_faces[i] = r_min * std::exp(log_ratio * i / N_r);
    }
    for (int i = 0; i < N_r; i++) {
      r_centers[i] = 0.5 * (r_faces[i] + r_faces[i + 1]);
      dr_cells[i] = r_faces[i + 1] - r_faces[i];
    }
  } else {
    double uniform_dr = (r_max - r_min) / N_r;
    for (int i = 0; i <= N_r; i++) {
      r_faces[i] = r_min + uniform_dr * i;
    }
    for (int i = 0; i < N_r; i++) {
      r_centers[i] = r_min + (i + 0.5) * uniform_dr;
      dr_cells[i] = uniform_dr;
    }
  }

  theta_centers.resize(N_theta);
  theta_faces.resize(N_theta + 1);

  for (int j = 0; j <= N_theta; j++) {
    theta_faces[j] = dtheta * j;
  }
  for (int j = 0; j < N_theta; j++) {
    theta_centers[j] = (j + 0.5) * dtheta;
  }

  std::cout << "Spherical grid built:" << std::endl;
  std::cout << "  r range: [" << r_faces[0] << ", " << r_faces[N_r] << "]"
            << std::endl;
  std::cout << "  theta range: [" << theta_faces[0] << ", "
            << theta_faces[N_theta] << "] rad" << std::endl;
  std::cout << "  Innermost dr = " << dr_cells[0]
            << ", Outermost dr = " << dr_cells[N_r - 1] << std::endl;
}

// ============================================================
// PRE-ALLOCATE WORK ARRAYS (called once in constructor)
// ============================================================
void SphericalHydroSolver::allocate_work() {
  int total_cells = N_r * N_theta;
  int g_size = N_r * (N_theta + 1);

  U_mass.resize(total_cells);
  U_mom_r.resize(total_cells);
  U_mom_theta.resize(total_cells);
  U_mom_phi.resize(total_cells);
  U_eng.resize(total_cells);

  F_mass.resize(total_cells);
  F_mom_r.resize(total_cells);
  F_mom_theta.resize(total_cells);
  F_mom_phi.resize(total_cells);
  F_eng.resize(total_cells);

  G_mass.resize(g_size);
  G_mom_r.resize(g_size);
  G_mom_theta.resize(g_size);
  G_mom_phi.resize(g_size);
  G_eng.resize(g_size);

  std::cout << "  Work arrays pre-allocated: "
            << (total_cells * 10 + g_size * 5) * sizeof(double) / 1024 << " KB"
            << std::endl;
}

// ============================================================
// GRAVITY GRADIENT
// ============================================================
double SphericalHydroSolver::calculate_gravity_gradient_r(double r) {
  if (r <= r_g * 1.01) {
    return 0.0;
  }
  return (G * M_bh) / std::pow(r - r_g, 2.0);
}

// ============================================================
// MINMOD SLOPE LIMITER
// ============================================================
double SphericalHydroSolver::minmod(double a, double b) {
  if (a * b < 0.0) {
    return 0.0;
  } else {
    return (std::abs(a) < std::abs(b)) ? a : b;
  }
}

// ============================================================
// CFL ADAPTIVE TIMESTEP COMPUTATION
// ============================================================
double SphericalHydroSolver::compute_cfl_dt(const std::vector<double> &density,
                                            const std::vector<double> &v_r,
                                            const std::vector<double> &v_theta,
                                            const std::vector<double> & /*v_phi*/,
                                            const std::vector<double> &pressure,
                                            double cfl_number) {

  double dt_min = 1.0e30;

#pragma omp parallel for collapse(2) reduction(min : dt_min) schedule(static)
  for (int i_theta = 0; i_theta < N_theta; i_theta++) {
    for (int i_r = 3; i_r < N_r - 3; i_r++) {
      int idx = get_idx(i_r, i_theta);
      double rho = density[idx];
      double vr = std::abs(v_r[idx]);
      double vt = std::abs(v_theta[idx]);
      double p = pressure[idx];
      double r = get_r(i_r);

      rho = finite_or_floor(rho, RHO_FLOOR);
      p = finite_or_floor(p, P_FLOOR);
      vr = finite_or_zero(vr);
      vt = finite_or_zero(vt);

      double cs = std::sqrt(GAMMA * p / rho);

      // Radial CFL
      double local_dr = get_dr(i_r);
      double dt_r = local_dr / (vr + cs + 1.0e-30);

      // Angular CFL
      double r_dtheta = r * dtheta;
      double dt_theta = r_dtheta / (vt + cs + 1.0e-30);

      double dt_local = std::min(dt_r, dt_theta);
      if (std::isfinite(dt_local) && dt_local > 0.0) {
        dt_min = std::min(dt_min, dt_local);
      }
    }
  }

  if (!std::isfinite(dt_min) || dt_min == 1.0e30) {
    return std::numeric_limits<double>::quiet_NaN();
  }
  return cfl_number * dt_min;
}

double SphericalHydroSolver::compute_physics_dt(
    const std::vector<double> &density, const std::vector<double> &v_phi,
    const std::vector<double> &pressure) const {

  double dt_min = std::numeric_limits<double>::infinity();

#pragma omp parallel for collapse(2) reduction(min : dt_min) schedule(static)
  for (int i_theta = 0; i_theta < N_theta; ++i_theta) {
    for (int i_r = 3; i_r < N_r - 3; ++i_r) {
      int idx = get_idx(i_r, i_theta);
      double rho = finite_or_floor(density[idx], RHO_FLOOR);
      double p = finite_or_floor(pressure[idx], P_FLOOR);
      double e_int = p / GAMMA_M1;
      double temperature = safe_temperature_code(rho, p);
      double r = get_r(i_r);
      double theta = get_theta(i_theta);

      double cooling_rate = 0.0;
      if (params.enable_bremsstrahlung_cooling == 1 &&
          params.bremsstrahlung_coeff > 0.0) {
        cooling_rate += params.bremsstrahlung_coeff * rho * rho *
                        std::sqrt(std::max(temperature, 0.0));
      }
      if (params.enable_inverse_compton_cooling == 1 &&
          params.inverse_compton_coeff > 0.0 &&
          params.lamp_post_luminosity > 0.0) {
        double cylindrical_R = r * std::sin(theta);
        double z = r * std::cos(theta);
        double dz = z - params.lamp_post_height;
        double distance2 =
            cylindrical_R * cylindrical_R + dz * dz + 1.0e-30;
        double radiation_energy_density =
            params.lamp_post_luminosity / (4.0 * PI * distance2);
        cooling_rate += params.inverse_compton_coeff * rho *
                        radiation_energy_density *
                        (temperature - params.compton_radiation_temperature);
      }

      double abs_rate = std::abs(cooling_rate);
      if (std::isfinite(abs_rate) && abs_rate > 0.0) {
        dt_min = std::min(dt_min,
                          params.cooling_fraction_limit * e_int / abs_rate);
      }

      if (params.enable_alpha_viscosity == 1 && params.alpha_viscosity > 0.0) {
        double cs2 = GAMMA * p / rho;
        double dPhi_dr = 0.0;
        if (r > r_g * 1.01) {
          dPhi_dr = (G * M_bh) / std::pow(r - r_g, 2.0);
        }
        double omega_k = std::sqrt(std::max(dPhi_dr / std::max(r, 1.0e-30),
                                            1.0e-30));
        double nu = params.alpha_viscosity * cs2 / omega_k;
        double dr = get_dr(i_r);
        double dtheta_len = r * dtheta;
        double dx2 = std::min(dr * dr, dtheta_len * dtheta_len);
        if (std::isfinite(nu) && nu > 0.0) {
          dt_min = std::min(dt_min, 0.25 * dx2 / nu);
        }

        double sin_theta = std::max(std::sin(theta), 1.0e-12);
        double omega = v_phi[idx] / (r * sin_theta);
        double omega_inner = omega;
        double omega_outer = omega;
        if (i_r > 3 && i_r < N_r - 4) {
          omega_inner = v_phi[get_idx(i_r - 1, i_theta)] /
                        (get_r(i_r - 1) * sin_theta);
          omega_outer = v_phi[get_idx(i_r + 1, i_theta)] /
                        (get_r(i_r + 1) * sin_theta);
        }
        double d_omega_dr =
            (omega_outer - omega_inner) /
            std::max(get_r(i_r + 1) - get_r(i_r - 1), 1.0e-30);
        double shear = r * d_omega_dr;
        double viscous_heating = rho * nu * shear * shear;
        if (std::isfinite(viscous_heating) && viscous_heating > 0.0) {
          dt_min =
              std::min(dt_min,
                       params.viscosity_fraction_limit * e_int /
                           viscous_heating);
        }
      }
    }
  }

  if (!std::isfinite(dt_min) || dt_min <= 0.0) {
    return std::numeric_limits<double>::infinity();
  }
  return dt_min;
}

// ============================================================
// BOUNDARY CONDITIONS
// ============================================================
void SphericalHydroSolver::apply_boundary_conditions(
    std::vector<double> &density, std::vector<double> &v_r,
    std::vector<double> &v_theta, std::vector<double> &v_phi,
    std::vector<double> &pressure) {

  // 1. INNER BOUNDARY (Black Hole Absorbing Horizon: first 3 cells)
  for (int i_theta = 0; i_theta < N_theta; i_theta++) {
    for (int i_r = 0; i_r < 3; i_r++) {
      int idx = get_idx(i_r, i_theta);
      density[idx] = RHO_FLOOR;
      v_r[idx] = -1.0e-3;
      v_theta[idx] = 0.0;
      v_phi[idx] = 0.0;
      pressure[idx] = P_FLOOR;
    }
  }

  // 2. OUTER BOUNDARY (Bondi inflow: last 3 cells)
  if (flow_model == 1) {
    for (int i_theta = 0; i_theta < N_theta; i_theta++) {
      for (int i_r = N_r - 3; i_r < N_r; i_r++) {
        int idx = get_idx(i_r, i_theta);
        double r = get_r(i_r);
        BondiState bs = compute_bondi_state(r, params);

        // ...to this:
        double lambda_in = params.lambda_angular_momentum; // Reads config
        double theta = get_theta(i_theta);

        density[idx] = bs.rho;
        v_r[idx] = bs.v_r;
        v_theta[idx] = 0.0;
        v_phi[idx] =
            (lambda_in * std::sin(theta)) / r; // Injects a rotating flow
        pressure[idx] = bs.P;
      }
    }
  }
}

// ============================================================
// RADIATIVE FEEDBACK
// ============================================================
void SphericalHydroSolver::apply_radiative_feedback(
    std::vector<double> &density, std::vector<double> &pressure,
    const std::vector<double> &delta_E_grid) {

  int total_cells = N_r * N_theta;

  for (int i = 0; i < total_cells; ++i) {
    if (density[i] > RHO_FLOOR) {
      int i_r = i % N_r;
      int i_theta = i / N_r;
      double r = get_r(i_r);
      double theta = get_theta(i_theta);
      double cell_vol =
          r * r * std::sin(theta) * get_dr(i_r) * dtheta * 2.0 * PI;

      double cooling_energy_density = delta_E_grid[i] / cell_vol;
      double delta_P = GAMMA_M1 * cooling_energy_density;

      pressure[i] -= delta_P;
      if (pressure[i] < P_FLOOR)
        pressure[i] = P_FLOOR;
    }
  }
}

void SphericalHydroSolver::apply_physics_sources(
    const std::vector<double> &density, std::vector<double> &v_phi,
    std::vector<double> &pressure, double dt) {

  if (dt <= 0.0) {
    return;
  }

  const bool cooling_enabled =
      (params.enable_bremsstrahlung_cooling == 1 &&
       params.bremsstrahlung_coeff > 0.0) ||
      (params.enable_inverse_compton_cooling == 1 &&
       params.inverse_compton_coeff > 0.0 &&
       params.lamp_post_luminosity > 0.0);
  const bool viscosity_enabled =
      params.enable_alpha_viscosity == 1 && params.alpha_viscosity > 0.0;

  if (!cooling_enabled && !viscosity_enabled) {
    return;
  }

  const std::vector<double> old_pressure = pressure;
  std::vector<double> old_v_phi;
  if (viscosity_enabled) {
    old_v_phi = v_phi;
  }

#pragma omp parallel for collapse(2) schedule(static)
  for (int i_theta = 0; i_theta < N_theta; ++i_theta) {
    for (int i_r = 3; i_r < N_r - 3; ++i_r) {
      int idx = get_idx(i_r, i_theta);
      double rho = finite_or_floor(density[idx], RHO_FLOOR);
      double p = finite_or_floor(old_pressure[idx], P_FLOOR);
      double e_int = p / GAMMA_M1;
      double e_delta = 0.0;
      double r = get_r(i_r);
      double theta = get_theta(i_theta);

      if (viscosity_enabled) {
        double sin_theta = std::max(std::sin(theta), 1.0e-12);
        double l_center = old_v_phi[idx] * r * sin_theta;
        double l_inner = old_v_phi[get_idx(i_r - 1, i_theta)] *
                         get_r(i_r - 1) * sin_theta;
        double l_outer = old_v_phi[get_idx(i_r + 1, i_theta)] *
                         get_r(i_r + 1) * sin_theta;

        double p_inner =
            finite_or_floor(old_pressure[get_idx(i_r - 1, i_theta)], P_FLOOR);
        double p_outer =
            finite_or_floor(old_pressure[get_idx(i_r + 1, i_theta)], P_FLOOR);
        double rho_inner =
            finite_or_floor(density[get_idx(i_r - 1, i_theta)], RHO_FLOOR);
        double rho_outer =
            finite_or_floor(density[get_idx(i_r + 1, i_theta)], RHO_FLOOR);

        auto viscosity = [&](double rr, double rrho, double pp) {
          double cs2 = GAMMA * finite_or_floor(pp, P_FLOOR) /
                       finite_or_floor(rrho, RHO_FLOOR);
          double dPhi_dr = 0.0;
          if (rr > r_g * 1.01) {
            dPhi_dr = (G * M_bh) / std::pow(rr - r_g, 2.0);
          }
          double omega_k =
              std::sqrt(std::max(dPhi_dr / std::max(rr, 1.0e-30), 1.0e-30));
          return params.alpha_viscosity * cs2 / omega_k;
        };

        double nu_center = viscosity(r, rho, p);
        double nu_inner =
            viscosity(get_r(i_r - 1), rho_inner, p_inner);
        double nu_outer =
            viscosity(get_r(i_r + 1), rho_outer, p_outer);
        double nu_minus = 0.5 * (nu_center + nu_inner);
        double nu_plus = 0.5 * (nu_center + nu_outer);
        double rho_minus = 0.5 * (rho + rho_inner);
        double rho_plus = 0.5 * (rho + rho_outer);

        double dr_minus = std::max(r - get_r(i_r - 1), 1.0e-30);
        double dr_plus = std::max(get_r(i_r + 1) - r, 1.0e-30);
        double grad_l_minus = (l_center - l_inner) / dr_minus;
        double grad_l_plus = (l_outer - l_center) / dr_plus;

        double r_minus = get_r_face(i_r);
        double r_plus = get_r_face(i_r + 1);
        double divergence =
            (r_plus * r_plus * rho_plus * nu_plus * grad_l_plus -
             r_minus * r_minus * rho_minus * nu_minus * grad_l_minus) /
            (std::max(rho, RHO_FLOOR) * r * r * get_dr(i_r));
        double l_delta = dt * divergence;
        double l_limit = params.viscosity_fraction_limit *
                         std::max(std::abs(l_center), r * sin_theta * 1.0e-6);
        if (std::isfinite(l_delta)) {
          l_delta = std::clamp(l_delta, -l_limit, l_limit);
          v_phi[idx] = finite_or_zero((l_center + l_delta) /
                                      std::max(r * sin_theta, 1.0e-30));
        }

        double omega_inner = old_v_phi[get_idx(i_r - 1, i_theta)] /
                             (get_r(i_r - 1) * sin_theta);
        double omega_outer = old_v_phi[get_idx(i_r + 1, i_theta)] /
                             (get_r(i_r + 1) * sin_theta);
        double d_omega_dr =
            (omega_outer - omega_inner) /
            std::max(get_r(i_r + 1) - get_r(i_r - 1), 1.0e-30);
        double shear = r * d_omega_dr;
        double heating = rho * nu_center * shear * shear * dt;
        double heat_limit = params.viscosity_fraction_limit * e_int;
        if (std::isfinite(heating) && heating > 0.0) {
          e_delta += std::min(heating, heat_limit);
        }
      }

      if (cooling_enabled) {
        double temperature = safe_temperature_code(rho, p);
        double cooling_rate = 0.0;
        if (params.enable_bremsstrahlung_cooling == 1 &&
            params.bremsstrahlung_coeff > 0.0) {
          cooling_rate += params.bremsstrahlung_coeff * rho * rho *
                          std::sqrt(std::max(temperature, 0.0));
        }
        if (params.enable_inverse_compton_cooling == 1 &&
            params.inverse_compton_coeff > 0.0 &&
            params.lamp_post_luminosity > 0.0) {
          double cylindrical_R = r * std::sin(theta);
          double z = r * std::cos(theta);
          double dz = z - params.lamp_post_height;
          double distance2 =
              cylindrical_R * cylindrical_R + dz * dz + 1.0e-30;
          double radiation_energy_density =
              params.lamp_post_luminosity / (4.0 * PI * distance2);
          cooling_rate += params.inverse_compton_coeff * rho *
                          radiation_energy_density *
                          (temperature - params.compton_radiation_temperature);
        }

        double cooling_delta = -dt * cooling_rate;
        double limit = params.cooling_fraction_limit * e_int;
        if (std::isfinite(cooling_delta)) {
          e_delta += std::clamp(cooling_delta, -limit, limit);
        }
      }

      double e_new = std::max(e_int + e_delta, P_FLOOR / GAMMA_M1);
      pressure[idx] = std::max(GAMMA_M1 * e_new, P_FLOOR);
    }
  }
}

// ============================================================
// MAIN TVD STEP
// ============================================================
void SphericalHydroSolver::step_tvd(std::vector<double> &density,
                                    std::vector<double> &v_r,
                                    std::vector<double> &v_theta,
                                    std::vector<double> &v_phi,
                                    std::vector<double> &pressure, double dt) {

  apply_boundary_conditions(density, v_r, v_theta, v_phi, pressure);

  int total_cells = N_r * N_theta;

  // --- Safe Boundary-Aware Getters ---
  auto get_rho = [&](int ir, int it) {
    if (ir < 0)
      ir = 0;
    else if (ir >= N_r)
      ir = N_r - 1;
    if (it < 0)
      it = -it - 1;
    else if (it >= N_theta)
      it = 2 * N_theta - 1 - it;
    return density[it * N_r + ir];
  };
  auto get_vr = [&](int ir, int it) {
    if (ir < 0)
      ir = 0;
    else if (ir >= N_r)
      ir = N_r - 1;
    if (it < 0)
      it = -it - 1;
    else if (it >= N_theta)
      it = 2 * N_theta - 1 - it;
    return v_r[it * N_r + ir];
  };
  auto get_vt = [&](int ir, int it) {
    if (ir < 0)
      ir = 0;
    else if (ir >= N_r)
      ir = N_r - 1;
    double sign = 1.0;
    if (it < 0) {
      it = -it - 1;
      sign = -1.0;
    } else if (it >= N_theta) {
      it = 2 * N_theta - 1 - it;
      sign = -1.0;
    }
    return sign * v_theta[it * N_r + ir];
  };
  auto get_vphi = [&](int ir, int it) {
    if (ir < 0)
      ir = 0;
    else if (ir >= N_r)
      ir = N_r - 1;
    if (it < 0)
      it = -it - 1;
    else if (it >= N_theta)
      it = 2 * N_theta - 1 - it;
    return v_phi[it * N_r + ir];
  };
  auto get_p = [&](int ir, int it) {
    if (ir < 0)
      ir = 0;
    else if (ir >= N_r)
      ir = N_r - 1;
    if (it < 0)
      it = -it - 1;
    else if (it >= N_theta)
      it = 2 * N_theta - 1 - it;
    return pressure[it * N_r + ir];
  };

  // ============================
  // CONSERVATIVE VARIABLES
  // ============================
  for (int idx = 0; idx < total_cells; ++idx) {
    double rho = finite_or_floor(density[idx], RHO_FLOOR);
    double p = finite_or_floor(pressure[idx], P_FLOOR);
    double vr = finite_or_zero(v_r[idx]);
    double vt = finite_or_zero(v_theta[idx]);
    double vp = finite_or_zero(v_phi[idx]);

    U_mass[idx] = rho;
    U_mom_r[idx] = rho * vr;
    U_mom_theta[idx] = rho * vt;
    U_mom_phi[idx] = rho * vp;
    U_eng[idx] = (p / GAMMA_M1) +
                 0.5 * rho * (vr * vr + vt * vt + vp * vp);
  }

  // ============================
  // ZERO FLUX ARRAYS
  // ============================
  std::fill(F_mass.begin(), F_mass.end(), 0.0);
  std::fill(F_mom_r.begin(), F_mom_r.end(), 0.0);
  std::fill(F_mom_theta.begin(), F_mom_theta.end(), 0.0);
  std::fill(F_mom_phi.begin(), F_mom_phi.end(), 0.0);
  std::fill(F_eng.begin(), F_eng.end(), 0.0);
  std::fill(G_mass.begin(), G_mass.end(), 0.0);
  std::fill(G_mom_r.begin(), G_mom_r.end(), 0.0);
  std::fill(G_mom_theta.begin(), G_mom_theta.end(), 0.0);
  std::fill(G_mom_phi.begin(), G_mom_phi.end(), 0.0);
  std::fill(G_eng.begin(), G_eng.end(), 0.0);

// ==========================================
// SWEEP 1: RADIAL (r) DIRECTION FLUXES (F)
// ==========================================
#pragma omp parallel for collapse(2) schedule(static)
  for (int i_theta = 0; i_theta < N_theta; i_theta++) {
    for (int i_r = 2; i_r < N_r - 3; i_r++) {
      int idx = get_idx(i_r, i_theta);

      double rho_L =
          get_rho(i_r, i_theta) +
          0.5 * minmod(get_rho(i_r, i_theta) - get_rho(i_r - 1, i_theta),
                       get_rho(i_r + 1, i_theta) - get_rho(i_r, i_theta));
      double rho_R =
          get_rho(i_r + 1, i_theta) -
          0.5 * minmod(get_rho(i_r + 1, i_theta) - get_rho(i_r, i_theta),
                       get_rho(i_r + 2, i_theta) - get_rho(i_r + 1, i_theta));

      double vr_L =
          get_vr(i_r, i_theta) +
          0.5 * minmod(get_vr(i_r, i_theta) - get_vr(i_r - 1, i_theta),
                       get_vr(i_r + 1, i_theta) - get_vr(i_r, i_theta));
      double vr_R =
          get_vr(i_r + 1, i_theta) -
          0.5 * minmod(get_vr(i_r + 1, i_theta) - get_vr(i_r, i_theta),
                       get_vr(i_r + 2, i_theta) - get_vr(i_r + 1, i_theta));

      double vt_L =
          get_vt(i_r, i_theta) +
          0.5 * minmod(get_vt(i_r, i_theta) - get_vt(i_r - 1, i_theta),
                       get_vt(i_r + 1, i_theta) - get_vt(i_r, i_theta));
      double vt_R =
          get_vt(i_r + 1, i_theta) -
          0.5 * minmod(get_vt(i_r + 1, i_theta) - get_vt(i_r, i_theta),
                       get_vt(i_r + 2, i_theta) - get_vt(i_r + 1, i_theta));

      double vphi_L =
          get_vphi(i_r, i_theta) +
          0.5 * minmod(get_vphi(i_r, i_theta) - get_vphi(i_r - 1, i_theta),
                       get_vphi(i_r + 1, i_theta) - get_vphi(i_r, i_theta));
      double vphi_R =
          get_vphi(i_r + 1, i_theta) -
          0.5 * minmod(get_vphi(i_r + 1, i_theta) - get_vphi(i_r, i_theta),
                       get_vphi(i_r + 2, i_theta) - get_vphi(i_r + 1, i_theta));

      double p_L = get_p(i_r, i_theta) +
                   0.5 * minmod(get_p(i_r, i_theta) - get_p(i_r - 1, i_theta),
                                get_p(i_r + 1, i_theta) - get_p(i_r, i_theta));
      double p_R =
          get_p(i_r + 1, i_theta) -
          0.5 * minmod(get_p(i_r + 1, i_theta) - get_p(i_r, i_theta),
                       get_p(i_r + 2, i_theta) - get_p(i_r + 1, i_theta));

      rho_L = std::max(rho_L, RHO_FLOOR);
      rho_R = std::max(rho_R, RHO_FLOOR);
      p_L = std::max(p_L, P_FLOOR);
      p_R = std::max(p_R, P_FLOOR);

      double flux_r_dir[5] = {0.0};
      calculate_hllc_flux(rho_L, vr_L, vt_L, vphi_L, p_L, rho_R, vr_R, vt_R,
                          vphi_R, p_R, flux_r_dir);

      F_mass[idx] = flux_r_dir[0];
      F_mom_r[idx] = flux_r_dir[1];
      F_mom_theta[idx] = flux_r_dir[2];
      F_mom_phi[idx] = flux_r_dir[3];
      F_eng[idx] = flux_r_dir[4];
    }
  }

// ==========================================
// SWEEP 2: ANGULAR (θ) DIRECTION FLUXES (G)
// ==========================================
#pragma omp parallel for collapse(2) schedule(static)
  for (int i_theta = 0; i_theta <= N_theta; i_theta++) {
    for (int i_r = 3; i_r < N_r - 3; i_r++) {
      int idx_g = i_theta * N_r + i_r;

      double rho_L =
          get_rho(i_r, i_theta - 1) +
          0.5 * minmod(get_rho(i_r, i_theta - 1) - get_rho(i_r, i_theta - 2),
                       get_rho(i_r, i_theta) - get_rho(i_r, i_theta - 1));
      double rho_R =
          get_rho(i_r, i_theta) -
          0.5 * minmod(get_rho(i_r, i_theta) - get_rho(i_r, i_theta - 1),
                       get_rho(i_r, i_theta + 1) - get_rho(i_r, i_theta));

      double vn_L =
          get_vt(i_r, i_theta - 1) +
          0.5 * minmod(get_vt(i_r, i_theta - 1) - get_vt(i_r, i_theta - 2),
                       get_vt(i_r, i_theta) - get_vt(i_r, i_theta - 1));
      double vn_R =
          get_vt(i_r, i_theta) -
          0.5 * minmod(get_vt(i_r, i_theta) - get_vt(i_r, i_theta - 1),
                       get_vt(i_r, i_theta + 1) - get_vt(i_r, i_theta));

      double vt_L =
          get_vr(i_r, i_theta - 1) +
          0.5 * minmod(get_vr(i_r, i_theta - 1) - get_vr(i_r, i_theta - 2),
                       get_vr(i_r, i_theta) - get_vr(i_r, i_theta - 1));
      double vt_R =
          get_vr(i_r, i_theta) -
          0.5 * minmod(get_vr(i_r, i_theta) - get_vr(i_r, i_theta - 1),
                       get_vr(i_r, i_theta + 1) - get_vr(i_r, i_theta));

      double vphi_L =
          get_vphi(i_r, i_theta - 1) +
          0.5 * minmod(get_vphi(i_r, i_theta - 1) - get_vphi(i_r, i_theta - 2),
                       get_vphi(i_r, i_theta) - get_vphi(i_r, i_theta - 1));
      double vphi_R =
          get_vphi(i_r, i_theta) -
          0.5 * minmod(get_vphi(i_r, i_theta) - get_vphi(i_r, i_theta - 1),
                       get_vphi(i_r, i_theta + 1) - get_vphi(i_r, i_theta));

      double p_L =
          get_p(i_r, i_theta - 1) +
          0.5 * minmod(get_p(i_r, i_theta - 1) - get_p(i_r, i_theta - 2),
                       get_p(i_r, i_theta) - get_p(i_r, i_theta - 1));
      double p_R = get_p(i_r, i_theta) -
                   0.5 * minmod(get_p(i_r, i_theta) - get_p(i_r, i_theta - 1),
                                get_p(i_r, i_theta + 1) - get_p(i_r, i_theta));

      rho_L = std::max(rho_L, RHO_FLOOR);
      rho_R = std::max(rho_R, RHO_FLOOR);
      p_L = std::max(p_L, P_FLOOR);
      p_R = std::max(p_R, P_FLOOR);

      double flux_theta_dir[5] = {0.0};
      calculate_hllc_flux(rho_L, vn_L, vt_L, vphi_L, p_L, rho_R, vn_R, vt_R,
                          vphi_R, p_R, flux_theta_dir);

      G_mass[idx_g] = flux_theta_dir[0];
      G_mom_theta[idx_g] = flux_theta_dir[1];
      G_mom_r[idx_g] = flux_theta_dir[2];
      G_mom_phi[idx_g] = flux_theta_dir[3];
      G_eng[idx_g] = flux_theta_dir[4];
    }
  }

// ==========================================
// FVM UPDATE WITH GEOMETRIC WEIGHTING
// ==========================================
#pragma omp parallel for collapse(2) schedule(static)
  for (int i_theta = 0; i_theta < N_theta; i_theta++) {
    for (int i_r = 3; i_r < N_r - 3; i_r++) {
      int idx = get_idx(i_r, i_theta);
      int idx_prev_r = get_idx(i_r - 1, i_theta);

      int idx_g_minus = i_theta * N_r + i_r;
      int idx_g_plus = (i_theta + 1) * N_r + i_r;

      double r = get_r(i_r);
      double theta = get_theta(i_theta);
      double local_dr = get_dr(i_r);

      double r_plus = get_r_face(i_r + 1);
      double r_minus = get_r_face(i_r);
      double sin_theta_plus = std::sin(get_theta_face(i_theta + 1));
      double sin_theta_minus = std::sin(get_theta_face(i_theta));
      double sin_theta = std::sin(theta);

      double rho = finite_or_floor(density[idx], RHO_FLOOR);
      double vr = finite_or_zero(v_r[idx]);
      double vt = finite_or_zero(v_theta[idx]);
      double vphi = finite_or_zero(v_phi[idx]);
      double p = finite_or_floor(pressure[idx], P_FLOOR);

      // Radial Div F
      double r2_plus = r_plus * r_plus;
      double r2_minus = r_minus * r_minus;
      double r2 = r * r;
      double inv_r2_dr = 1.0 / (r2 * local_dr);

      double div_F_mass =
          (r2_plus * F_mass[idx] - r2_minus * F_mass[idx_prev_r]) * inv_r2_dr;
      double div_F_mom_r =
          (r2_plus * F_mom_r[idx] - r2_minus * F_mom_r[idx_prev_r]) * inv_r2_dr;
      double div_F_mom_theta =
          (r2_plus * F_mom_theta[idx] - r2_minus * F_mom_theta[idx_prev_r]) *
          inv_r2_dr;
      double div_F_mom_phi =
          (r2_plus * F_mom_phi[idx] - r2_minus * F_mom_phi[idx_prev_r]) *
          inv_r2_dr;
      double div_F_eng =
          (r2_plus * F_eng[idx] - r2_minus * F_eng[idx_prev_r]) * inv_r2_dr;

      // Angular Div G
      double inv_r_sintheta_dtheta = 1.0 / (r * sin_theta * dtheta);

      double div_G_mass = (sin_theta_plus * G_mass[idx_g_plus] -
                           sin_theta_minus * G_mass[idx_g_minus]) *
                          inv_r_sintheta_dtheta;
      double div_G_mom_theta = (sin_theta_plus * G_mom_theta[idx_g_plus] -
                                sin_theta_minus * G_mom_theta[idx_g_minus]) *
                               inv_r_sintheta_dtheta;
      double div_G_mom_r = (sin_theta_plus * G_mom_r[idx_g_plus] -
                            sin_theta_minus * G_mom_r[idx_g_minus]) *
                           inv_r_sintheta_dtheta;
      double div_G_mom_phi = (sin_theta_plus * G_mom_phi[idx_g_plus] -
                              sin_theta_minus * G_mom_phi[idx_g_minus]) *
                             inv_r_sintheta_dtheta;
      double div_G_eng = (sin_theta_plus * G_eng[idx_g_plus] -
                          sin_theta_minus * G_eng[idx_g_minus]) *
                         inv_r_sintheta_dtheta;

      // ======================================
      // SPHERICAL SOURCE TERMS
      // ======================================
      double dPhi_dr = calculate_gravity_gradient_r(r);

      // Well-balanced cotangent
      double cot_theta_discrete =
          (sin_theta_plus - sin_theta_minus) / (sin_theta * dtheta);

      double S_mass = 0.0;
      double S_mom_r =
          (2.0 * p) / r + rho * (vt * vt + vphi * vphi) / r - rho * dPhi_dr;
      double S_mom_theta = (p * cot_theta_discrete) / r +
                           rho * (vphi * vphi * cot_theta_discrete) / r -
                           rho * vr * vt / r;
      double S_mom_phi =
          -rho * vphi * vr / r - rho * vphi * vt * cot_theta_discrete / r;
      double S_energy = -rho * vr * dPhi_dr;

      // UPDATE
      U_mass[idx] += dt * S_mass - dt * (div_F_mass + div_G_mass);
      U_mom_r[idx] += dt * S_mom_r - dt * (div_F_mom_r + div_G_mom_r);
      U_mom_theta[idx] +=
          dt * S_mom_theta - dt * (div_F_mom_theta + div_G_mom_theta);
      U_mom_phi[idx] += dt * S_mom_phi - dt * (div_F_mom_phi + div_G_mom_phi);
      U_eng[idx] += dt * S_energy - dt * (div_F_eng + div_G_eng);

      // RECOVER PRIMITIVE VARIABLES
      density[idx] = finite_or_floor(U_mass[idx], RHO_FLOOR);
      v_r[idx] = finite_or_zero(U_mom_r[idx] / density[idx]);
      v_theta[idx] = finite_or_zero(U_mom_theta[idx] / density[idx]);
      v_phi[idx] = finite_or_zero(U_mom_phi[idx] / density[idx]);

      double kinetic_energy =
          0.5 * density[idx] *
          (v_r[idx] * v_r[idx] + v_theta[idx] * v_theta[idx] +
           v_phi[idx] * v_phi[idx]);
      double thermal_energy = U_eng[idx] - kinetic_energy;
      if (!std::isfinite(thermal_energy) || thermal_energy <= 0.0) {
        pressure[idx] = P_FLOOR;
      } else {
        pressure[idx] = std::max(GAMMA_M1 * thermal_energy, P_FLOOR);
      }
    }
  }
}

// ============================================================
// SAVE GRID DATA
// ============================================================
void SphericalHydroSolver::save_grid_data(const std::vector<double> &density,
                                          const std::vector<double> &v_r,
                                          const std::vector<double> &v_theta,
                                          const std::vector<double> &v_phi,
                                          const std::vector<double> &pressure,
                                          const std::string &filename) {

  std::ofstream file(filename);
  if (!file.is_open()) {
    std::cerr << "Error: Could not open file " << filename << std::endl;
    return;
  }

  file << "r,theta,density,v_r,v_theta,v_phi,pressure,specific_angular_"
          "momentum,ang_mom_gradient_r\n";

  for (int i_theta = 0; i_theta < N_theta; i_theta++) {
    for (int i_r = 0; i_r < N_r; i_r++) {
      int idx = get_idx(i_r, i_theta);
      double r = get_r(i_r);
      double theta = get_theta(i_theta);

      double specific_angular_momentum = v_phi[idx] * r * std::sin(theta);
      
      double l_inner = specific_angular_momentum;
      double l_outer = specific_angular_momentum;
      double dr_local = get_dr(i_r);

      if (i_r > 0 && i_r < N_r - 1) {
        l_inner = v_phi[get_idx(i_r - 1, i_theta)] * get_r(i_r - 1) * std::sin(theta);
        l_outer = v_phi[get_idx(i_r + 1, i_theta)] * get_r(i_r + 1) * std::sin(theta);
        dr_local = get_r(i_r + 1) - get_r(i_r - 1);
      }
      double ang_mom_gradient_r = (l_outer - l_inner) / dr_local;

      file << r << "," << theta << "," << density[idx] << "," << v_r[idx] << ","
           << v_theta[idx] << "," << v_phi[idx] << "," << pressure[idx] << ","
           << specific_angular_momentum << "," << ang_mom_gradient_r << "\n";
    }
  }
  file.close();
  std::cout << "Grid data saved: " << filename << std::endl;
}
