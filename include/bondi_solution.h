// bondi_solution.h
#pragma once
#include "config.h"

struct BondiState {
  double rho; // density
  double v_r; // radial infall velocity (negative = inward)
  double P;   // pressure
  double cs;  // local sound speed
};

// Compute the Bondi analytic solution at spherical radius r
BondiState compute_bondi_state(double r, const SimulationParams &params);
