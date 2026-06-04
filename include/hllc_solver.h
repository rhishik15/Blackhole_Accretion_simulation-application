// hllc_solver.h
#pragma once

// HLLC Riemann Solver
// Takes the Left (L) and Right (R) primitive variables at an interface
// Populates the 'flux' array (size 4: mass, normal momentum, transverse momentum, energy)
void calculate_hllc_flux(
    double rho_L, double vn_L, double vt_L, double vphi_L, double p_L,
    double rho_R, double vn_R, double vt_R, double vphi_R, double p_R,
    double* flux);