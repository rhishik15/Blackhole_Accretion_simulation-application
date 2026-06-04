// initial_condition_sph.h
// Spherical coordinate initialization for Bondi accretion
#pragma once
#include "bondi_solution.h"
#include "config.h"
#include "hydro_solver_sph.h"
#include <vector>

// Initialize the spherical grid with Bondi solution in native (r, θ) coords
// No velocity projection needed — v_r is already the grid velocity!
void initialize_grid_spherical(std::vector<double> &density,
                               std::vector<double> &v_r,
                               std::vector<double> &v_theta,
                               std::vector<double> &v_phi,
                               std::vector<double> &pressure,
                               const SphericalHydroSolver &solver,
                               const SimulationParams &params);
