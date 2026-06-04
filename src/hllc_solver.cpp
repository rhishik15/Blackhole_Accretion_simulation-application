// hllc_solver.cpp
#include "hllc_solver.h"
#include "constants.h"
#include <algorithm>
#include <cmath>

void calculate_hllc_flux(double rho_L, double vn_L, double vt_L, double vphi_L, double p_L,
                         double rho_R, double vn_R, double vt_R, double vphi_R, double p_R,
                         double *flux) {
  using namespace PhysConst;

  // 1. Calculate Sound Speeds
  double a_L = std::sqrt(GAMMA * p_L / rho_L);
  double a_R = std::sqrt(GAMMA * p_R / rho_R);

  // 2. Estimate Wave Speeds
  double S_L = std::min(vn_L - a_L, vn_R - a_R);
  double S_R = std::max(vn_L + a_L, vn_R + a_R);

  // Calculate Total Energy (E) for Left and Right states
  double E_L = (p_L / GAMMA_M1) + 0.5 * rho_L * (vn_L * vn_L + vt_L * vt_L + vphi_L * vphi_L);
  double E_R = (p_R / GAMMA_M1) + 0.5 * rho_R * (vn_R * vn_R + vt_R * vt_R + vphi_R * vphi_R);

  // 3. Left or Right Supersonic Cases (Upwinding)
  if (S_L >= 0.0) {
    flux[0] = rho_L * vn_L;
    flux[1] = rho_L * vn_L * vn_L + p_L;
    flux[2] = rho_L * vn_L * vt_L;
    flux[3] = rho_L * vn_L * vphi_L;
    flux[4] = (E_L + p_L) * vn_L;
    return;
  }
  if (S_R <= 0.0) {
    flux[0] = rho_R * vn_R;
    flux[1] = rho_R * vn_R * vn_R + p_R;
    flux[2] = rho_R * vn_R * vt_R;
    flux[3] = rho_R * vn_R * vphi_R;
    flux[4] = (E_R + p_R) * vn_R;
    return;
  }

  // 4. Subsonic Cases (Star States)
  double num =
      p_R - p_L + rho_L * vn_L * (S_L - vn_L) - rho_R * vn_R * (S_R - vn_R);
  double den = rho_L * (S_L - vn_L) - rho_R * (S_R - vn_R);
  double S_star = num / den;

  if (S_star >= 0.0) {
    // Left Star State
    double factor = rho_L * (S_L - vn_L) / (S_L - S_star);

    double U_star[5];
    U_star[0] = factor;
    U_star[1] = factor * S_star;
    U_star[2] = factor * vt_L;
    U_star[3] = factor * vphi_L;
    U_star[4] = factor * (E_L / rho_L + (S_star - vn_L) *
                                             (S_star + p_L / (rho_L * (S_L - vn_L))));

    flux[0] = rho_L * vn_L + S_L * (U_star[0] - rho_L);
    flux[1] = rho_L * vn_L * vn_L + p_L + S_L * (U_star[1] - rho_L * vn_L);
    flux[2] = rho_L * vn_L * vt_L + S_L * (U_star[2] - rho_L * vt_L);
    flux[3] = rho_L * vn_L * vphi_L + S_L * (U_star[3] - rho_L * vphi_L);
    flux[4] = (E_L + p_L) * vn_L + S_L * (U_star[4] - E_L);
  } else {
    // Right Star State
    double factor = rho_R * (S_R - vn_R) / (S_R - S_star);

    double U_star[5];
    U_star[0] = factor;
    U_star[1] = factor * S_star;
    U_star[2] = factor * vt_R;
    U_star[3] = factor * vphi_R;
    U_star[4] = factor * (E_R / rho_R + (S_star - vn_R) *
                                             (S_star + p_R / (rho_R * (S_R - vn_R))));

    flux[0] = rho_R * vn_R + S_R * (U_star[0] - rho_R);
    flux[1] = rho_R * vn_R * vn_R + p_R + S_R * (U_star[1] - rho_R * vn_R);
    flux[2] = rho_R * vn_R * vt_R + S_R * (U_star[2] - rho_R * vt_R);
    flux[3] = rho_R * vn_R * vphi_R + S_R * (U_star[3] - rho_R * vphi_R);
    flux[4] = (E_R + p_R) * vn_R + S_R * (U_star[4] - E_R);
  }
}