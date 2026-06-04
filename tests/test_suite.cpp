// tests/test_suite.cpp
// Comprehensive test suite for XRDSpherical simulation
// Tests: HLLC solver, Bondi solution, CFL stability, grid construction
//
// Build: make test
// Run:   ./build/test_suite
//
#include "bondi_solution.h"
#include "config.h"
#include "constants.h"
#include "hllc_solver.h"
#include "hydro_solver_sph.h"
#include "initial_condition_sph.h"
#include "mc_engine.h"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <vector>

using namespace PhysConst;

// ============================================================
// TEST FRAMEWORK (minimal, no external deps)
// ============================================================
static int tests_passed = 0;
static int tests_failed = 0;

#define ASSERT_TRUE(expr, msg)                                                 \
  do {                                                                         \
    if (expr) {                                                                \
      tests_passed++;                                                          \
    } else {                                                                   \
      tests_failed++;                                                          \
      std::cerr << "  FAIL: " << msg << " (line " << __LINE__ << ")"          \
                << std::endl;                                                  \
    }                                                                          \
  } while (0)

#define ASSERT_NEAR(val, expected, tol, msg)                                   \
  do {                                                                         \
    double _v = (val), _e = (expected), _t = (tol);                            \
    if (std::fabs(_v - _e) <= _t) {                                            \
      tests_passed++;                                                          \
    } else {                                                                   \
      tests_failed++;                                                          \
      std::cerr << "  FAIL: " << msg << " — got " << _v << ", expected "       \
                << _e << " ± " << _t << " (line " << __LINE__ << ")"           \
                << std::endl;                                                  \
    }                                                                          \
  } while (0)

static SimulationParams make_bondi_test_params(int N_r, int N_theta) {
  SimulationParams params{};
  params.M_bh = 1.0;
  params.r_g = 2.0;
  params.R_ms = 6.0;
  params.N_r = N_r;
  params.N_theta = N_theta;
  params.r_min = 3.2;
  params.r_max = 250.0;
  params.log_grid = 1;
  params.dtheta = (PI / 2.0) / params.N_theta;
  params.dr = std::log(params.r_max / params.r_min) / params.N_r;
  params.rho_inf = 1.0;
  params.cs_inf = 0.1;
  params.lambda_bondi = 0.25;
  params.lambda_angular_momentum = 0.0;
  params.flow_model = 1;
  params.r_B = G * params.M_bh / (params.cs_inf * params.cs_inf);
  params.R_out = 5.0 * params.r_B;
  params.M_dot_bondi = 4.0 * PI * params.lambda_bondi * params.rho_inf *
                       (G * params.M_bh) * (G * params.M_bh) /
                       (params.cs_inf * params.cs_inf * params.cs_inf);
  params.cfl_number = 0.4;
  params.dt = 0.01;
  params.max_cycles = 100;
  params.hydro_steps_per_cycle = 20;
  params.snapshot_interval = 50;
  params.checkpoint_interval = 100;
  params.report_interval = 10;
  params.diagnostics_interval = 10;
  params.restart_from_checkpoint = 0;
  params.t_end = -1.0;
  params.output_dir = "output";
  params.enable_cooling = 0;
  params.physical_bh_mass_msun = 10.0;
  params.density_scale_cgs = 1.0e-8;
  params.luminosity_scale_cgs = 1.0e37;
  params.time_unit_seconds = 4.92549095e-5;
  params.enable_bremsstrahlung_cooling = 0;
  params.enable_inverse_compton_cooling = 0;
  params.enable_alpha_viscosity = 0;
  params.bremsstrahlung_coeff = 0.0;
  params.inverse_compton_coeff = 0.0;
  params.lamp_post_luminosity = 0.0;
  params.lamp_post_height = 10.0;
  params.compton_radiation_temperature = 0.0;
  params.cooling_fraction_limit = 0.1;
  params.alpha_viscosity = 0.0;
  params.viscosity_fraction_limit = 0.1;
  return params;
}

// ============================================================
// TEST 0: CONFIG VALIDATION
// ============================================================
void test_config_validation() {
  std::cout << "\n[TEST 0] Config Loading and Validation" << std::endl;

  const char *valid_file = "test_params_valid.txt";
  {
    std::ofstream file(valid_file);
    file << "M_bh 1.0\n"
         << "rho_inf 1.0\n"
         << "cs_inf 0.1\n"
         << "lambda_bondi 0.25\n"
         << "lambda_angular_momentum 0.0\n"
         << "enable_cooling 0\n"
         << "dt 0.001\n"
         << "cfl_number 0.4\n"
         << "flow_model 1\n"
         << "N_r 32\n"
         << "N_theta 16\n"
         << "r_min 3.1\n"
         << "r_max 250.0\n"
         << "log_grid 1\n"
         << "max_cycles 10\n"
         << "hydro_steps_per_cycle 2\n"
         << "snapshot_interval 5\n"
         << "checkpoint_interval 10\n"
         << "report_interval 5\n"
         << "diagnostics_interval 5\n"
         << "restart_from_checkpoint 0\n"
         << "t_end -1.0\n"
         << "output_dir output\n";
  }

  SimulationParams params = load_config(valid_file);
  ASSERT_TRUE(params.N_r == 32, "Config reads N_r");
  ASSERT_TRUE(params.flow_model == 1, "Config keeps Bondi flow model");
  ASSERT_TRUE(params.max_cycles == 10, "Config reads max_cycles");

  const char *invalid_file = "test_params_invalid.txt";
  {
    std::ofstream file(invalid_file);
    file << "M_bh 1.0\n"
         << "rho_inf 1.0\n"
         << "cs_inf 0.1\n"
         << "dt 0.001\n"
         << "cfl_number 1.4\n"
         << "flow_model 1\n"
         << "N_r 32\n"
         << "N_theta 16\n"
         << "r_min 3.1\n"
         << "r_max 250.0\n";
  }

  bool threw = false;
  try {
    (void)load_config(invalid_file);
  } catch (const std::runtime_error &) {
    threw = true;
  }
  ASSERT_TRUE(threw, "Invalid CFL value is rejected");
}

// ============================================================
// TEST 1: HLLC SOLVER — Sod Shock Tube
// ============================================================
void test_hllc_sod_shock() {
  std::cout << "\n[TEST 1] HLLC Solver — Sod Shock Tube Interface" << std::endl;

  // Classic Sod problem left/right states (gamma = 4/3)
  double rho_L = 1.0, vn_L = 0.0, vt_L = 0.0, p_L = 1.0;
  double rho_R = 0.125, vn_R = 0.0, vt_R = 0.0, p_R = 0.1;

  double flux[5] = {0.0};
  calculate_hllc_flux(rho_L, vn_L, vt_L, 0.0, p_L, rho_R, vn_R, vt_R, 0.0, p_R, flux);

  // Mass flux should be positive (flow from high to low pressure)
  ASSERT_TRUE(flux[0] > 0.0, "Mass flux positive across Sod interface");

  // Energy flux should be positive
  ASSERT_TRUE(flux[4] > 0.0, "Energy flux positive across Sod interface");

  // Momentum flux should be bounded
  ASSERT_TRUE(std::isfinite(flux[1]), "Momentum flux is finite");

  // Transverse momentum flux should be zero (no transverse velocity)
  ASSERT_NEAR(flux[2], 0.0, 1.0e-14, "Transverse flux zero when v_t = 0");

  std::cout << "  Mass flux   = " << flux[0] << std::endl;
  std::cout << "  Mom flux    = " << flux[1] << std::endl;
  std::cout << "  Energy flux = " << flux[4] << std::endl;
}

// ============================================================
// TEST 2: HLLC SOLVER — Supersonic flow
// ============================================================
void test_hllc_supersonic() {
  std::cout << "\n[TEST 2] HLLC Solver — Supersonic Rightward Flow" << std::endl;

  double rho = 1.0, vn = 2.0, vt = 0.0, p = 0.1;
  double cs = std::sqrt(GAMMA * p / rho); // ~ 0.365

  ASSERT_TRUE(vn > cs, "Flow is indeed supersonic");

  double flux[5] = {0.0};
  calculate_hllc_flux(rho, vn, vt, 0.0, p, rho, vn, vt, 0.0, p, flux);

  // For uniform supersonic flow, flux = F(U)
  double E = p / GAMMA_M1 + 0.5 * rho * vn * vn;
  ASSERT_NEAR(flux[0], rho * vn, 1.0e-12, "Mass flux = rho*v");
  ASSERT_NEAR(flux[1], rho * vn * vn + p, 1.0e-12, "Mom flux = rho*v^2 + p");
  ASSERT_NEAR(flux[4], (E + p) * vn, 1.0e-12, "Energy flux = (E+p)*v");
}

// ============================================================
// TEST 2B: HLLC SOLVER — Floor-state finite output
// ============================================================
void test_hllc_floor_state() {
  std::cout << "\n[TEST 2B] HLLC Solver — Floor State Robustness" << std::endl;

  double flux[5] = {0.0};
  calculate_hllc_flux(RHO_FLOOR, 0.0, 0.0, 0.0, P_FLOOR, RHO_FLOOR,
                      0.0, 0.0, 0.0, P_FLOOR, flux);

  for (int i = 0; i < 5; ++i) {
    ASSERT_TRUE(std::isfinite(flux[i]), "Floor-state flux component is finite");
  }
  ASSERT_NEAR(flux[0], 0.0, 1.0e-14, "Floor-state mass flux is zero");
}

// ============================================================
// TEST 3: BONDI SOLUTION — Physically consistent
// ============================================================
void test_bondi_solution() {
  std::cout << "\n[TEST 3] Bondi Analytic Solution" << std::endl;

  SimulationParams params = make_bondi_test_params(64, 32);

  double r_B = G * params.M_bh / (params.cs_inf * params.cs_inf); // = 100

  // The Bondi flow is subsonic at r_B for Paczynski-Wiita with gamma=4/3.
  // The sonic point r_s < r_B. Test flow monotonicity instead.
  BondiState bs_rB = compute_bondi_state(r_B, params);
  ASSERT_TRUE(bs_rB.rho > 0.0, "Density at r_B is positive");
  ASSERT_TRUE(bs_rB.v_r < 0.0, "Velocity at r_B is inward (negative)");
  ASSERT_TRUE(bs_rB.P > 0.0, "Pressure at r_B is positive");
  ASSERT_TRUE(bs_rB.cs > 0.0, "Sound speed at r_B is positive");

  double mach_rB = std::abs(bs_rB.v_r) / bs_rB.cs;
  std::cout << "  Mach at r_B = " << mach_rB << std::endl;

  // At large r (subsonic), |v| << cs
  BondiState bs_far = compute_bondi_state(5.0 * r_B, params);
  double mach_far = std::abs(bs_far.v_r) / bs_far.cs;
  ASSERT_TRUE(mach_far < 1.0, "Flow is subsonic at 5*r_B");
  std::cout << "  Mach at 5*r_B = " << mach_far << " (subsonic)" << std::endl;

  // Velocity should increase inward (larger |v_r| at smaller r)
  BondiState bs_inner = compute_bondi_state(10.0, params);
  ASSERT_TRUE(std::abs(bs_inner.v_r) > std::abs(bs_rB.v_r),
              "Infall velocity increases toward BH");
  double mach_inner = std::abs(bs_inner.v_r) / bs_inner.cs;
  std::cout << "  Mach at r=10 = " << mach_inner << std::endl;

  // Density should increase inward
  ASSERT_TRUE(bs_inner.rho > bs_rB.rho, "Density increases toward BH");
  std::cout << "  rho(r=10) = " << bs_inner.rho << " > rho(r_B) = " << bs_rB.rho << std::endl;

  // Mass conservation: rho * |v| * r^2 = const
  double mdot_rB = bs_rB.rho * std::abs(bs_rB.v_r) * r_B * r_B;
  double mdot_far = bs_far.rho * std::abs(bs_far.v_r) * (5.0 * r_B) * (5.0 * r_B);
  double mdot_inner = bs_inner.rho * std::abs(bs_inner.v_r) * 10.0 * 10.0;

  double mdot_rel_err = std::abs(mdot_rB - mdot_far) / mdot_rB;
  std::cout << "  Mdot at r_B    = " << mdot_rB << std::endl;
  std::cout << "  Mdot at 5*r_B  = " << mdot_far << std::endl;
  std::cout << "  Mdot at r=10   = " << mdot_inner << std::endl;
  std::cout << "  Mdot relative error (rB vs 5rB) = " << mdot_rel_err << std::endl;
  ASSERT_TRUE(mdot_rel_err < 0.01, "Mass conservation: Mdot consistent to <1%");

  // Inside absorbing horizon — should return floor values
  BondiState bs_horizon = compute_bondi_state(1.0, params);
  ASSERT_NEAR(bs_horizon.rho, RHO_FLOOR, 1.0e-10, "Floor density inside horizon");
}

// ============================================================
// TEST 4: GRID CONSTRUCTION
// ============================================================
void test_grid_construction() {
  std::cout << "\n[TEST 4] Spherical Grid Construction" << std::endl;

  SimulationParams params = make_bondi_test_params(64, 32);

  SphericalHydroSolver solver(params);

  // Check grid dimensions
  ASSERT_TRUE(solver.get_N_r() == 64, "N_r = 64");
  ASSERT_TRUE(solver.get_N_theta() == 32, "N_theta = 32");

  // Check r_faces monotonically increasing
  const auto &faces = solver.get_r_faces();
  bool monotonic = true;
  for (int i = 0; i < 64; i++) {
    if (faces[i + 1] <= faces[i]) {
      monotonic = false;
      break;
    }
  }
  ASSERT_TRUE(monotonic, "r_faces are monotonically increasing");

  // Check first and last face
  ASSERT_NEAR(faces[0], params.r_min, 1.0e-10, "First face = r_min");
  ASSERT_NEAR(faces[64], params.r_max, 1.0e-6, "Last face = r_max");

  // Check log spacing ratio
  double ratio1 = faces[1] / faces[0];
  double ratio2 = faces[2] / faces[1];
  ASSERT_NEAR(ratio1, ratio2, 1.0e-10, "Log spacing: constant ratio");
  std::cout << "  Log spacing ratio: " << ratio1 << std::endl;

  // Check cell centers are between faces
  double r_center = solver.get_r(32);
  ASSERT_TRUE(r_center > faces[32] && r_center < faces[33],
              "Cell center is between faces");
}

// ============================================================
// TEST 5: CFL TIMESTEP STABILITY — THE BIG TEST
// ============================================================
void test_cfl_stability() {
  std::cout << "\n[TEST 5] CFL Timestep Stability (short regression)"
            << std::endl;

  SimulationParams params = make_bondi_test_params(64, 32);

  SphericalHydroSolver solver(params);
  int total_cells = solver.get_total_cells();

  std::vector<double> density(total_cells, 0.0);
  std::vector<double> v_r(total_cells, 0.0);
  std::vector<double> v_theta(total_cells, 0.0);
  std::vector<double> v_phi(total_cells, 0.0);
  std::vector<double> pressure(total_cells, P_FLOOR);

  initialize_grid_spherical(density, v_r, v_theta, v_phi, pressure, solver, params);

  // Track timestep and solution behavior over a short regression run.
  int total_cycles = 100;
  int steps_per_cycle = 20;
  double global_time = 0.0;
  double dt_min_seen = 1.0e30;
  double dt_max_seen = 0.0;
  double cfl_dt_min = 1.0e30; // Uncapped CFL dt for diagnostics
  double cfl_dt_max = 0.0;
  double rho_max_initial = *std::max_element(density.begin(), density.end());
  bool nan_detected = false;
  bool dt_explosion = false;
  double dt_prev = 0.0;

  std::cout << "  Running " << total_cycles << " cycles × " << steps_per_cycle
            << " steps = " << total_cycles * steps_per_cycle << " total steps..."
            << std::endl;
  std::cout << std::setw(8) << "Cycle" << std::setw(14) << "dt"
            << std::setw(14) << "rho_max" << std::setw(14) << "rho_min"
            << std::setw(14) << "time" << std::endl;
  std::cout << std::string(64, '-') << std::endl;

  for (int cycle = 1; cycle <= total_cycles; cycle++) {
    for (int step = 0; step < steps_per_cycle; step++) {
      double cfl_dt = solver.compute_cfl_dt(density, v_r, v_theta, v_phi, pressure,
                                             params.cfl_number);
      cfl_dt_min = std::min(cfl_dt_min, cfl_dt);
      cfl_dt_max = std::max(cfl_dt_max, cfl_dt);
      double dt = std::min(cfl_dt, params.dt);

      // Check for timestep explosion (dt suddenly grows > 100x)
      if (dt_prev > 0.0 && dt > 100.0 * dt_prev) {
        dt_explosion = true;
        std::cerr << "  WARNING: Timestep explosion at cycle " << cycle
                  << " step " << step << ": dt jumped from " << dt_prev
                  << " to " << dt << std::endl;
      }
      dt_prev = dt;

      dt_min_seen = std::min(dt_min_seen, dt);
      dt_max_seen = std::max(dt_max_seen, dt);

      solver.step_tvd(density, v_r, v_theta, v_phi, pressure, dt);
      global_time += dt;

      // NaN check every step
      double max_rho = *std::max_element(density.begin(), density.end());
      if (std::isnan(max_rho)) {
        nan_detected = true;
        std::cerr << "  NaN DETECTED at cycle " << cycle << " step " << step
                  << std::endl;
        break;
      }
    }

    if (nan_detected)
      break;

    // Report every 50 cycles
    if (cycle % 50 == 0 || cycle == 1 || cycle == total_cycles) {
      double max_rho = *std::max_element(density.begin(), density.end());
      double min_rho = *std::min_element(density.begin(), density.end());
      std::cout << std::setw(8) << cycle << std::setw(14) << std::scientific
                << std::setprecision(4) << dt_prev << std::setw(14) << max_rho
                << std::setw(14) << min_rho << std::setw(14) << global_time
                << std::fixed << std::endl;
    }
  }

  std::cout << "\n  --- Stability Summary ---" << std::endl;
  std::cout << "  Capped dt range: [" << dt_min_seen << ", " << dt_max_seen << "]"
            << std::endl;
  std::cout << "  Uncapped CFL dt range: [" << cfl_dt_min << ", " << cfl_dt_max << "]"
            << std::endl;
  std::cout << "  CFL dt ratio (max/min): " << cfl_dt_max / cfl_dt_min
            << std::endl;
  std::cout << "  Total simulation time: " << global_time << std::endl;

  double rho_max_final = *std::max_element(density.begin(), density.end());
  double growth_factor = rho_max_final / rho_max_initial;
  std::cout << "  Density growth factor: " << growth_factor
            << "x (initial max: " << rho_max_initial
            << " → final max: " << rho_max_final << ")" << std::endl;

  ASSERT_TRUE(!nan_detected, "No NaN values during 500-cycle run");
  ASSERT_TRUE(!dt_explosion, "No timestep explosions (>100x jumps)");
  ASSERT_TRUE(dt_min_seen > 1.0e-10, "dt doesn't collapse to zero");
  ASSERT_TRUE(dt_max_seen < 1.0, "dt stays bounded below 1.0");
  ASSERT_TRUE(growth_factor < 100.0, "Density doesn't grow >100x");
  ASSERT_TRUE(rho_max_final > 1.0, "Solution hasn't collapsed to floor");
}

// ============================================================
// TEST 6: BONDI CONVERGENCE TEST (N=32 vs N=64 vs N=128)
// ============================================================
void test_bondi_convergence() {
  std::cout << "\n[TEST 6] Bondi Initialization Resolution Test" << std::endl;
  std::cout << "  (Measuring how well the initialization matches the analytic solution)" << std::endl;

  double errors[3] = {0.0};
  int resolutions[3] = {32, 64, 128};

  for (int res_idx = 0; res_idx < 3; res_idx++) {
    int N_r = resolutions[res_idx];

    SimulationParams params = make_bondi_test_params(N_r, 16);
    params.cfl_number = 0.3;

    SphericalHydroSolver solver(params);
    int total_cells = solver.get_total_cells();

    std::vector<double> density(total_cells, 0.0);
    std::vector<double> v_r(total_cells, 0.0);
    std::vector<double> v_theta(total_cells, 0.0);
    std::vector<double> v_phi(total_cells, 0.0);
    std::vector<double> pressure(total_cells, P_FLOOR);

    initialize_grid_spherical(density, v_r, v_theta, v_phi, pressure, solver, params);

    // Measure initialization error (no evolution) — tests grid interpolation quality
    double L1_error = 0.0;
    int count = 0;
    int i_theta = params.N_theta / 2; // Mid-angle

    for (int i_r = 5; i_r < N_r - 5; i_r++) {
      int idx = i_theta * N_r + i_r;
      double r = solver.get_r(i_r);
      BondiState bs = compute_bondi_state(r, params);

      // Since we initialized from the analytic solution,
      // the error is purely from grid discretization of pressure
      double rel_err_p = std::abs(pressure[idx] - bs.P) / (bs.P + 1.0e-12);
      L1_error += rel_err_p;
      count++;
    }
    L1_error /= count;
    errors[res_idx] = L1_error;

    std::cout << "  N_r=" << std::setw(4) << N_r
              << "  L1(pressure) = " << std::scientific << std::setprecision(6)
              << L1_error << std::fixed << std::endl;
  }

  // All initialization errors should be small (we set from analytic)
  ASSERT_TRUE(errors[0] < 0.01, "N=32 initialization error < 1%");
  ASSERT_TRUE(errors[1] < 0.01, "N=64 initialization error < 1%");
  ASSERT_TRUE(errors[2] < 0.01, "N=128 initialization error < 1%");

  // Check that all solutions are close to analytic
  std::cout << "  (All should be near-zero since we initialize from analytic)" << std::endl;
}

// ============================================================
// TEST 7: LOCAL COOLING SOURCE TERMS
// ============================================================
void test_local_cooling_sources() {
  std::cout << "\n[TEST 7] Local Cooling Source Terms" << std::endl;

  SimulationParams params = make_bondi_test_params(32, 16);
  params.enable_bremsstrahlung_cooling = 1;
  params.bremsstrahlung_coeff = 0.2;
  params.cooling_fraction_limit = 0.2;

  SphericalHydroSolver solver(params);
  int total_cells = solver.get_total_cells();
  std::vector<double> density(total_cells, 1.0);
  std::vector<double> v_phi(total_cells, 0.0);
  std::vector<double> pressure(total_cells, 1.0);

  int idx = solver.get_idx(8, 8);
  solver.apply_physics_sources(density, v_phi, pressure, 100.0);

  ASSERT_TRUE(std::isfinite(pressure[idx]), "Cooling leaves pressure finite");
  ASSERT_TRUE(pressure[idx] < 1.0, "Bremsstrahlung reduces pressure");
  ASSERT_TRUE(pressure[idx] >= 0.79,
              "Cooling limiter prevents excessive pressure loss");
  ASSERT_TRUE(pressure[idx] >= P_FLOOR, "Cooling respects pressure floor");
}

// ============================================================
// TEST 8: ALPHA VISCOSITY SOURCE TERMS
// ============================================================
void test_alpha_viscosity_sources() {
  std::cout << "\n[TEST 8] Alpha Viscosity Source Terms" << std::endl;

  SimulationParams params = make_bondi_test_params(32, 16);
  params.enable_alpha_viscosity = 1;
  params.alpha_viscosity = 0.05;
  params.viscosity_fraction_limit = 0.2;

  SphericalHydroSolver solver(params);
  int total_cells = solver.get_total_cells();
  std::vector<double> density(total_cells, 1.0);
  std::vector<double> v_phi(total_cells, 0.0);
  std::vector<double> pressure(total_cells, 1.0);

  int i_theta = 8;
  double theta = solver.get_theta(i_theta);
  double sin_theta = std::sin(theta);
  for (int i_r = 0; i_r < solver.get_N_r(); ++i_r) {
    int idx = solver.get_idx(i_r, i_theta);
    double l = (i_r == 16) ? 2.0 : 1.0;
    v_phi[idx] = l / (solver.get_r(i_r) * sin_theta);
  }

  int peak = solver.get_idx(16, i_theta);
  int outer = solver.get_idx(17, i_theta);
  double l_peak_before = v_phi[peak] * solver.get_r(16) * sin_theta;
  double l_outer_before = v_phi[outer] * solver.get_r(17) * sin_theta;
  solver.apply_physics_sources(density, v_phi, pressure, 1.0e-3);
  double l_peak_after = v_phi[peak] * solver.get_r(16) * sin_theta;
  double l_outer_after = v_phi[outer] * solver.get_r(17) * sin_theta;

  ASSERT_TRUE(std::isfinite(v_phi[peak]), "Viscosity leaves v_phi finite");
  ASSERT_TRUE(l_peak_after < l_peak_before,
              "Alpha viscosity smooths a sharp angular-momentum peak");
  ASSERT_TRUE(l_outer_after > l_outer_before,
              "Alpha viscosity transports angular momentum to neighbors");
  ASSERT_TRUE(pressure[peak] >= 1.0, "Viscous heating is nonnegative");
}

// ============================================================
// TEST 9: LAMP-POST PHOTON PACKETS
// ============================================================
void test_lamp_post_photon_spawn() {
  std::cout << "\n[TEST 9] Lamp-Post Photon Packet Initialization"
            << std::endl;

  MonteCarloEngine mc(123);
  std::vector<PhotonBundle> photons;
  mc.spawn_lamp_post_photons(photons, 128, 10.0, 2.0, 20.0, 2.0, 5.0, 100.0);

  ASSERT_TRUE(photons.size() == 128, "Correct number of lamp-post photons");
  for (const auto &photon : photons) {
    ASSERT_NEAR(photon.x, 0.0, 1.0e-14, "Lamp-post photon x coordinate");
    ASSERT_NEAR(photon.y, 0.0, 1.0e-14, "Lamp-post photon y coordinate");
    ASSERT_NEAR(photon.z, 10.0, 1.0e-14, "Lamp-post photon height");
    ASSERT_TRUE(photon.energy >= 2.0 && photon.energy <= 20.0,
                "Photon energy lies in requested band");
    ASSERT_TRUE(photon.initial_energy == photon.energy,
                "Initial energy is recorded");
    ASSERT_TRUE(photon.emission_time >= 5.0 &&
                    photon.emission_time <= 105.0,
                "Emission time lies in requested interval");
    ASSERT_TRUE(photon.scattering_count == 0,
                "Lamp-post photons start unscattered");
  }
}

// ============================================================
// TEST 10: SHORT HYDRO RUN WITH SOURCE TERMS ENABLED
// ============================================================
void test_source_runtime_smoke() {
  std::cout << "\n[TEST 10] Short Hydro Runtime with Cooling and Viscosity"
            << std::endl;

  SimulationParams params = make_bondi_test_params(32, 16);
  params.dt = 0.005;
  params.enable_bremsstrahlung_cooling = 1;
  params.enable_inverse_compton_cooling = 1;
  params.enable_alpha_viscosity = 1;
  params.bremsstrahlung_coeff = 1.0e-5;
  params.inverse_compton_coeff = 1.0e-5;
  params.lamp_post_luminosity = 1.0;
  params.lamp_post_height = 10.0;
  params.compton_radiation_temperature = 0.0;
  params.cooling_fraction_limit = 0.1;
  params.alpha_viscosity = 0.01;
  params.viscosity_fraction_limit = 0.1;

  SphericalHydroSolver solver(params);
  int total_cells = solver.get_total_cells();
  std::vector<double> density(total_cells, 0.0);
  std::vector<double> v_r(total_cells, 0.0);
  std::vector<double> v_theta(total_cells, 0.0);
  std::vector<double> v_phi(total_cells, 0.0);
  std::vector<double> pressure(total_cells, P_FLOOR);

  initialize_grid_spherical(density, v_r, v_theta, v_phi, pressure, solver,
                            params);

  for (int step = 0; step < 50; ++step) {
    double cfl_dt = solver.compute_cfl_dt(density, v_r, v_theta, v_phi,
                                          pressure, params.cfl_number);
    double source_dt = solver.compute_physics_dt(density, v_phi, pressure);
    double dt = std::min(cfl_dt, params.dt);
    if (std::isfinite(source_dt) && source_dt > 0.0) {
      dt = std::min(dt, source_dt);
    }
    solver.step_tvd(density, v_r, v_theta, v_phi, pressure, dt);
    solver.apply_physics_sources(density, v_phi, pressure, dt);
  }

  bool finite = true;
  double min_pressure = 1.0e30;
  for (int i = 0; i < total_cells; ++i) {
    finite = finite && std::isfinite(density[i]) && std::isfinite(v_r[i]) &&
             std::isfinite(v_theta[i]) && std::isfinite(v_phi[i]) &&
             std::isfinite(pressure[i]);
    min_pressure = std::min(min_pressure, pressure[i]);
  }

  ASSERT_TRUE(finite, "Combined source runtime remains finite");
  ASSERT_TRUE(min_pressure >= P_FLOOR, "Combined source runtime respects floor");
}

// ============================================================
// MAIN
// ============================================================
int main() {
  std::cout << "========================================" << std::endl;
  std::cout << " XRDSpherical Test Suite" << std::endl;
  std::cout << "========================================" << std::endl;

  test_config_validation();
  test_hllc_sod_shock();
  test_hllc_supersonic();
  test_hllc_floor_state();
  test_bondi_solution();
  test_grid_construction();
  test_cfl_stability();
  test_bondi_convergence();
  test_local_cooling_sources();
  test_alpha_viscosity_sources();
  test_lamp_post_photon_spawn();
  test_source_runtime_smoke();

  std::cout << "\n========================================" << std::endl;
  std::cout << " Results: " << tests_passed << " passed, " << tests_failed
            << " failed" << std::endl;
  std::cout << "========================================" << std::endl;

  return (tests_failed > 0) ? 1 : 0;
}
