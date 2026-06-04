// bondi_solution.cpp
#include "bondi_solution.h"
#include "constants.h"
#include <cmath>

using namespace PhysConst;

// Bernoulli residual function for root-finding
static double bernoulli_residual(double v, double r, double r_g, double M,
                                 double K, double M_dot_over_4pi,
                                 double B_inf) {
  double rho = M_dot_over_4pi / (r * r * std::fabs(v));
  double cs2 = GAMMA * K * std::pow(rho, GAMMA_M1);
  double Phi = -(G * M) / (r - r_g);
  double B = 0.5 * v * v + cs2 / GAMMA_M1 + Phi;
  return B - B_inf;
}

BondiState compute_bondi_state(double r, const SimulationParams &params) {

  double M = params.M_bh;
  double r_g = params.r_g;

  // GUARD: Inside the absorbing horizon
  if (r <= 1.5 * r_g) {
    BondiState floor_state;
    floor_state.rho = RHO_FLOOR;
    floor_state.v_r = 0.0;
    floor_state.P = P_FLOOR;
    floor_state.cs = 0.0;
    return floor_state;
  }

  double rho_inf = params.rho_inf;
  double cs_inf = params.cs_inf;

  double r_B = G * M / (cs_inf * cs_inf);

  double M_dot_over_4pi = params.lambda_bondi * rho_inf * (G * M) * (G * M) /
                          (cs_inf * cs_inf * cs_inf);

  double P_inf = rho_inf * cs_inf * cs_inf / GAMMA;
  double K = P_inf / std::pow(rho_inf, GAMMA);

  double B_inf = cs_inf * cs_inf / GAMMA_M1;

  // --- Bisection root-finding for v_r(r) ---
  double v_lo, v_hi;
  double v_freefall = std::sqrt(2.0 * G * M / (r - r_g));

  if (r > r_B) {
    v_lo = 1.0e-12;
    v_hi = cs_inf;
  } else {
    v_lo = 1.0e-10;
    v_hi = v_freefall;
  }

  double f_lo = bernoulli_residual(v_lo, r, r_g, M, K, M_dot_over_4pi, B_inf);
  double f_hi = bernoulli_residual(v_hi, r, r_g, M, K, M_dot_over_4pi, B_inf);

  if (f_lo * f_hi > 0.0) {
    // Fallback estimate
    BondiState fallback;
    double rho_est = rho_inf * std::pow(r_B / r, 1.5);
    fallback.rho = std::max(rho_est, RHO_FLOOR);
    fallback.v_r = -(M_dot_over_4pi / (r * r * fallback.rho));
    fallback.P = K * std::pow(fallback.rho, GAMMA);
    fallback.cs = std::sqrt(GAMMA * fallback.P / fallback.rho);
    return fallback;
  }

  // Bisection loop (50 iterations ~ 15 digits)
  double v_mid = 0.5 * (v_lo + v_hi);
  for (int iter = 0; iter < 50; ++iter) {
    v_mid = 0.5 * (v_lo + v_hi);
    double f_mid =
        bernoulli_residual(v_mid, r, r_g, M, K, M_dot_over_4pi, B_inf);

    if (f_mid * f_lo < 0.0) {
      v_hi = v_mid;
      f_hi = f_mid;
    } else {
      v_lo = v_mid;
      f_lo = f_mid;
    }

    if (std::fabs(v_hi - v_lo) < 1.0e-14 * std::fabs(v_mid)) {
      break;
    }
  }

  BondiState state;
  state.v_r = -v_mid;
  state.rho = M_dot_over_4pi / (r * r * v_mid);
  state.rho = std::max(state.rho, RHO_FLOOR);
  state.P = K * std::pow(state.rho, GAMMA);
  state.cs = std::sqrt(GAMMA * state.P / state.rho);

  return state;
}