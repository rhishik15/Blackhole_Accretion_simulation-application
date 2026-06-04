// main.cpp
// Spherical coordinate Bondi accretion simulation
#include "config.h"
#include "constants.h"
#include "hydro_solver_sph.h"
#include "initial_condition_sph.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

constexpr std::uint32_t CHECKPOINT_MAGIC = 0x58524453; // "XRDS"
constexpr std::uint32_t CHECKPOINT_VERSION = 3;
constexpr int GHOST_CELLS = 3;

struct HydroDiagnostics {
  int cycle = 0;
  double time = 0.0;
  double dt = 0.0;
  double min_density = std::numeric_limits<double>::max();
  double max_density = 0.0;
  double min_pressure = std::numeric_limits<double>::max();
  double max_pressure = 0.0;
  double max_velocity = 0.0;
  double max_mach = 0.0;
  double total_mass = 0.0;
  double inner_mass_flux = 0.0;
  double outer_mass_flux = 0.0;
  int nonfinite_cells = 0;
  int floor_density_cells = 0;
  int floor_pressure_cells = 0;
};

bool nearly_equal(double a, double b, double rel_tol = 1.0e-12) {
  double scale = std::max({1.0, std::abs(a), std::abs(b)});
  return std::abs(a - b) <= rel_tol * scale;
}

void write_double(std::ofstream &file, double value) {
  file.write(reinterpret_cast<const char *>(&value), sizeof(double));
}

void write_int(std::ofstream &file, int value) {
  file.write(reinterpret_cast<const char *>(&value), sizeof(int));
}

bool read_double(std::ifstream &file, double &value) {
  file.read(reinterpret_cast<char *>(&value), sizeof(double));
  return static_cast<bool>(file);
}

bool read_int(std::ifstream &file, int &value) {
  file.read(reinterpret_cast<char *>(&value), sizeof(int));
  return static_cast<bool>(file);
}

double cell_volume(const SphericalHydroSolver &solver, int i_r, int i_theta) {
  double r = solver.get_r(i_r);
  double theta = solver.get_theta(i_theta);
  return r * r * std::sin(theta) * solver.get_dr(i_r) * solver.get_dtheta() *
         2.0 * PhysConst::PI;
}

double radial_mass_flux(const SphericalHydroSolver &solver,
                        const std::vector<double> &density,
                        const std::vector<double> &v_r, int i_r) {
  double flux = 0.0;
  double r = solver.get_r(i_r);

  for (int i_theta = 0; i_theta < solver.get_N_theta(); ++i_theta) {
    int idx = solver.get_idx(i_r, i_theta);
    double theta_minus = solver.get_theta_face(i_theta);
    double theta_plus = solver.get_theta_face(i_theta + 1);
    double area = 2.0 * PhysConst::PI * r * r *
                  (std::cos(theta_minus) - std::cos(theta_plus));
    flux += density[idx] * v_r[idx] * area;
  }

  return flux;
}

HydroDiagnostics compute_diagnostics(
    const SphericalHydroSolver &solver, const std::vector<double> &density,
    const std::vector<double> &v_r, const std::vector<double> &v_theta,
    const std::vector<double> &v_phi, const std::vector<double> &pressure,
    int cycle, double time, double dt) {
  using namespace PhysConst;

  HydroDiagnostics diag;
  diag.cycle = cycle;
  diag.time = time;
  diag.dt = dt;

  int N_r = solver.get_N_r();
  int N_theta = solver.get_N_theta();
  int i_inner = std::min(GHOST_CELLS, N_r - 1);
  int i_outer = std::max(0, N_r - GHOST_CELLS - 1);

  for (int i_theta = 0; i_theta < N_theta; ++i_theta) {
    for (int i_r = 0; i_r < N_r; ++i_r) {
      int idx = solver.get_idx(i_r, i_theta);
      double rho = density[idx];
      double p = pressure[idx];
      double vr = v_r[idx];
      double vt = v_theta[idx];
      double vp = v_phi[idx];

      if (!std::isfinite(rho) || !std::isfinite(p) || !std::isfinite(vr) ||
          !std::isfinite(vt) || !std::isfinite(vp)) {
        diag.nonfinite_cells++;
        continue;
      }

      diag.min_density = std::min(diag.min_density, rho);
      diag.max_density = std::max(diag.max_density, rho);
      diag.min_pressure = std::min(diag.min_pressure, p);
      diag.max_pressure = std::max(diag.max_pressure, p);

      double speed = std::sqrt(vr * vr + vt * vt + vp * vp);
      diag.max_velocity = std::max(diag.max_velocity, speed);

      double safe_rho = std::max(rho, RHO_FLOOR);
      double safe_p = std::max(p, P_FLOOR);
      double cs = std::sqrt(GAMMA * safe_p / safe_rho);
      diag.max_mach = std::max(diag.max_mach, speed / std::max(cs, 1.0e-30));

      bool physical_radial_cell = (i_r >= GHOST_CELLS && i_r < N_r - GHOST_CELLS);
      if (physical_radial_cell) {
        diag.total_mass += rho * cell_volume(solver, i_r, i_theta);
        if (rho <= 1.0001 * RHO_FLOOR) {
          diag.floor_density_cells++;
        }
        if (p <= 1.0001 * P_FLOOR) {
          diag.floor_pressure_cells++;
        }
      }
    }
  }

  diag.inner_mass_flux = radial_mass_flux(solver, density, v_r, i_inner);
  diag.outer_mass_flux = radial_mass_flux(solver, density, v_r, i_outer);
  return diag;
}

bool diagnostics_failed(const HydroDiagnostics &diag) {
  return diag.nonfinite_cells > 0 || diag.min_density < 0.0 ||
         diag.min_pressure < 0.0 || !std::isfinite(diag.max_mach) ||
         !std::isfinite(diag.total_mass);
}

void write_diagnostics_header(const std::string &filename) {
  std::ofstream file(filename);
  if (!file.is_open()) {
    throw std::runtime_error("Could not open diagnostics file: " + filename);
  }

  file << "cycle,time,dt,min_density,max_density,min_pressure,max_pressure,"
          "max_velocity,max_mach,total_mass,inner_mass_flux,outer_mass_flux,"
          "nonfinite_cells,floor_density_cells,floor_pressure_cells\n";
}

void append_diagnostics(const std::string &filename,
                        const HydroDiagnostics &diag) {
  std::ofstream file(filename, std::ios::app);
  if (!file.is_open()) {
    throw std::runtime_error("Could not append diagnostics file: " + filename);
  }

  file << diag.cycle << "," << std::setprecision(16) << diag.time << ","
       << diag.dt << "," << diag.min_density << "," << diag.max_density << ","
       << diag.min_pressure << "," << diag.max_pressure << ","
       << diag.max_velocity << "," << diag.max_mach << ","
       << diag.total_mass << "," << diag.inner_mass_flux << ","
       << diag.outer_mass_flux << "," << diag.nonfinite_cells << ","
       << diag.floor_density_cells << "," << diag.floor_pressure_cells << "\n";
}

void save_checkpoint(const std::string &filename,
                     const std::vector<double> &density,
                     const std::vector<double> &v_r,
                     const std::vector<double> &v_theta,
                     const std::vector<double> &v_phi,
                     const std::vector<double> &pressure, int cycle,
                     double global_time, const SimulationParams &params) {
  std::ofstream file(filename, std::ios::binary);
  if (!file.is_open()) {
    std::cerr << "WARNING: Could not save checkpoint to " << filename
              << std::endl;
    return;
  }

  std::uint32_t magic = CHECKPOINT_MAGIC;
  std::uint32_t version = CHECKPOINT_VERSION;
  int size = static_cast<int>(density.size());
  file.write(reinterpret_cast<const char *>(&magic), sizeof(std::uint32_t));
  file.write(reinterpret_cast<const char *>(&version), sizeof(std::uint32_t));
  write_int(file, cycle);
  write_double(file, global_time);
  write_int(file, size);
  write_int(file, params.N_r);
  write_int(file, params.N_theta);
  write_int(file, params.log_grid);
  write_double(file, params.r_min);
  write_double(file, params.r_max);
  write_double(file, params.M_bh);
  write_double(file, params.rho_inf);
  write_double(file, params.cs_inf);
  write_double(file, params.lambda_bondi);
  write_double(file, params.lambda_angular_momentum);
  write_int(file, params.enable_bremsstrahlung_cooling);
  write_int(file, params.enable_inverse_compton_cooling);
  write_int(file, params.enable_alpha_viscosity);
  write_double(file, params.bremsstrahlung_coeff);
  write_double(file, params.inverse_compton_coeff);
  write_double(file, params.lamp_post_luminosity);
  write_double(file, params.lamp_post_height);
  write_double(file, params.compton_radiation_temperature);
  write_double(file, params.alpha_viscosity);
  file.write(reinterpret_cast<const char *>(density.data()), size * sizeof(double));
  file.write(reinterpret_cast<const char *>(v_r.data()), size * sizeof(double));
  file.write(reinterpret_cast<const char *>(v_theta.data()), size * sizeof(double));
  file.write(reinterpret_cast<const char *>(v_phi.data()), size * sizeof(double));
  file.write(reinterpret_cast<const char *>(pressure.data()), size * sizeof(double));

  std::cout << "  Checkpoint saved: " << filename << " (cycle " << cycle << ")"
            << std::endl;
}

bool load_checkpoint(const std::string &filename, std::vector<double> &density,
                     std::vector<double> &v_r,
                     std::vector<double> &v_theta,
                     std::vector<double> &v_phi,
                     std::vector<double> &pressure, int &cycle,
                     double &global_time, const SimulationParams &params) {
  std::ifstream file(filename, std::ios::binary);
  if (!file.is_open()) {
    std::cerr << "ERROR: Requested restart checkpoint was not found: "
              << filename << std::endl;
    return false;
  }

  std::uint32_t magic = 0;
  std::uint32_t version = 0;
  file.read(reinterpret_cast<char *>(&magic), sizeof(std::uint32_t));
  file.read(reinterpret_cast<char *>(&version), sizeof(std::uint32_t));
  if (!file || magic != CHECKPOINT_MAGIC ||
      (version != 2 && version != CHECKPOINT_VERSION)) {
    std::cerr << "ERROR: Checkpoint format is incompatible: " << filename
              << std::endl;
    return false;
  }

  int size = 0;
  int N_r = 0;
  int N_theta = 0;
  int log_grid = 0;
  double r_min = 0.0;
  double r_max = 0.0;
  double M_bh = 0.0;
  double rho_inf = 0.0;
  double cs_inf = 0.0;
  double lambda_bondi = 0.0;
  double lambda_angular_momentum = 0.0;
  int enable_bremsstrahlung_cooling = 0;
  int enable_inverse_compton_cooling = 0;
  int enable_alpha_viscosity = 0;
  double bremsstrahlung_coeff = 0.0;
  double inverse_compton_coeff = 0.0;
  double lamp_post_luminosity = 0.0;
  double lamp_post_height = 0.0;
  double compton_radiation_temperature = 0.0;
  double alpha_viscosity = 0.0;

  if (!read_int(file, cycle) || !read_double(file, global_time) ||
      !read_int(file, size) || !read_int(file, N_r) ||
      !read_int(file, N_theta) || !read_int(file, log_grid) ||
      !read_double(file, r_min) || !read_double(file, r_max) ||
      !read_double(file, M_bh) || !read_double(file, rho_inf) ||
      !read_double(file, cs_inf) || !read_double(file, lambda_bondi) ||
      !read_double(file, lambda_angular_momentum)) {
    std::cerr << "ERROR: Checkpoint header is truncated: " << filename
              << std::endl;
    return false;
  }

  if (version >= 3) {
    if (!read_int(file, enable_bremsstrahlung_cooling) ||
        !read_int(file, enable_inverse_compton_cooling) ||
        !read_int(file, enable_alpha_viscosity) ||
        !read_double(file, bremsstrahlung_coeff) ||
        !read_double(file, inverse_compton_coeff) ||
        !read_double(file, lamp_post_luminosity) ||
        !read_double(file, lamp_post_height) ||
        !read_double(file, compton_radiation_temperature) ||
        !read_double(file, alpha_viscosity)) {
      std::cerr << "ERROR: Checkpoint source metadata is truncated: "
                << filename << std::endl;
      return false;
    }
  } else if (params.enable_bremsstrahlung_cooling != 0 ||
             params.enable_inverse_compton_cooling != 0 ||
             params.enable_alpha_viscosity != 0) {
    std::cerr << "ERROR: Version-2 checkpoint lacks source-physics metadata; "
                 "restart with cooling/viscosity disabled or start fresh."
              << std::endl;
    return false;
  }

  bool compatible = (size == static_cast<int>(density.size())) &&
                    (N_r == params.N_r) && (N_theta == params.N_theta) &&
                    (log_grid == params.log_grid) &&
                    nearly_equal(r_min, params.r_min) &&
                    nearly_equal(r_max, params.r_max) &&
                    nearly_equal(M_bh, params.M_bh) &&
                    nearly_equal(rho_inf, params.rho_inf) &&
                    nearly_equal(cs_inf, params.cs_inf) &&
                    nearly_equal(lambda_bondi, params.lambda_bondi) &&
                    nearly_equal(lambda_angular_momentum,
                                 params.lambda_angular_momentum);

  if (version >= 3) {
    compatible =
        compatible &&
        (enable_bremsstrahlung_cooling ==
         params.enable_bremsstrahlung_cooling) &&
        (enable_inverse_compton_cooling ==
         params.enable_inverse_compton_cooling) &&
        (enable_alpha_viscosity == params.enable_alpha_viscosity) &&
        nearly_equal(bremsstrahlung_coeff, params.bremsstrahlung_coeff) &&
        nearly_equal(inverse_compton_coeff, params.inverse_compton_coeff) &&
        nearly_equal(lamp_post_luminosity, params.lamp_post_luminosity) &&
        nearly_equal(lamp_post_height, params.lamp_post_height) &&
        nearly_equal(compton_radiation_temperature,
                     params.compton_radiation_temperature) &&
        nearly_equal(alpha_viscosity, params.alpha_viscosity);
  }

  if (!compatible) {
    std::cerr << "ERROR: Checkpoint metadata does not match current params."
              << std::endl;
    return false;
  }

  file.read(reinterpret_cast<char *>(density.data()), size * sizeof(double));
  file.read(reinterpret_cast<char *>(v_r.data()), size * sizeof(double));
  file.read(reinterpret_cast<char *>(v_theta.data()), size * sizeof(double));
  file.read(reinterpret_cast<char *>(v_phi.data()), size * sizeof(double));
  file.read(reinterpret_cast<char *>(pressure.data()), size * sizeof(double));
  if (!file) {
    std::cerr << "ERROR: Checkpoint state is truncated: " << filename
              << std::endl;
    return false;
  }

  std::cout << "  Checkpoint loaded: " << filename << " (cycle " << cycle
            << ")" << std::endl;
  return true;
}

} // namespace

int main() {
  try {
    SimulationParams params = load_config("params.txt");

    std::filesystem::create_directories(params.output_dir);
    std::filesystem::create_directories(params.output_dir + "/diagnostics");

    std::cout << "\n--- Spherical Bondi Accretion Simulation ---" << std::endl;
    std::cout << "Black Hole Mass: " << params.M_bh << " M_solar" << std::endl;
    std::cout << "Schwarzschild Radius (r_g): " << params.r_g << std::endl;
    std::cout << "Bondi Radius (r_B): " << params.r_B << std::endl;
    std::cout << "Bondi Mdot: " << params.M_dot_bondi << std::endl;
    std::cout << "Grid: N_r = " << params.N_r
              << ", N_theta = " << params.N_theta << std::endl;
    std::cout << "r range: [" << params.r_min << ", " << params.r_max << "]"
              << std::endl;
    std::cout << "Log grid: " << (params.log_grid ? "YES" : "NO")
              << std::endl;

    SphericalHydroSolver hydro_solver(params);

    int total_cells = hydro_solver.get_total_cells();
    std::vector<double> density(total_cells, 0.0);
    std::vector<double> v_r(total_cells, 0.0);
    std::vector<double> v_theta(total_cells, 0.0);
    std::vector<double> v_phi(total_cells, 0.0);
    std::vector<double> pressure(total_cells, PhysConst::P_FLOOR);

    double global_time = 0.0;
    int start_cycle = 1;
    std::string checkpoint_file = params.output_dir + "/checkpoint.bin";

    if (params.restart_from_checkpoint == 1) {
      int checkpoint_cycle = 0;
      if (!load_checkpoint(checkpoint_file, density, v_r, v_theta, v_phi,
                           pressure, checkpoint_cycle, global_time, params)) {
        return 1;
      }
      start_cycle = checkpoint_cycle + 1;
      std::cout << "  Resuming simulation from cycle " << start_cycle
                << std::endl;
    } else {
      initialize_grid_spherical(density, v_r, v_theta, v_phi, pressure,
                                hydro_solver, params);
    }

    std::string diagnostics_file =
        params.output_dir + "/diagnostics/hydro_diagnostics.csv";
    write_diagnostics_header(diagnostics_file);
    append_diagnostics(
        diagnostics_file,
        compute_diagnostics(hydro_solver, density, v_r, v_theta, v_phi,
                            pressure, start_cycle - 1, global_time, 0.0));

    std::cout << "\n" << std::string(50, '=') << std::endl;
    std::cout << "Production Run: Spherical Bondi Accretion" << std::endl;
    std::cout << "Cycles: " << start_cycle << " -> " << params.max_cycles
              << std::endl;
    std::cout << "Hydro steps/cycle: " << params.hydro_steps_per_cycle
              << std::endl;
    std::cout << "CFL number: " << params.cfl_number << std::endl;
    if (params.t_end > 0.0) {
      std::cout << "Time stop: t_end = " << params.t_end << std::endl;
    }
    std::cout << std::string(50, '=') << std::endl;

    int final_cycle = start_cycle - 1;
    for (int cycle = start_cycle; cycle <= params.max_cycles; ++cycle) {
      final_cycle = cycle;
      double last_dt = 0.0;

      for (int step = 1; step <= params.hydro_steps_per_cycle; ++step) {
        double cfl_dt = hydro_solver.compute_cfl_dt(
            density, v_r, v_theta, v_phi, pressure, params.cfl_number);
        double source_dt =
            hydro_solver.compute_physics_dt(density, v_phi, pressure);
        if (!(std::isfinite(cfl_dt) && cfl_dt > 0.0)) {
          std::cerr << "CRITICAL ERROR: invalid CFL timestep at cycle " << cycle
                    << ", step " << step << std::endl;
          hydro_solver.save_grid_data(density, v_r, v_theta, v_phi, pressure,
                                      params.output_dir + "/grid_crash.csv");
          return 1;
        }

        double dt = std::min(cfl_dt, params.dt);
        if (std::isfinite(source_dt) && source_dt > 0.0) {
          dt = std::min(dt, source_dt);
        }
        if (params.t_end > 0.0 && global_time + dt > params.t_end) {
          dt = params.t_end - global_time;
        }
        if (dt <= 0.0) {
          break;
        }

        hydro_solver.step_tvd(density, v_r, v_theta, v_phi, pressure, dt);
        hydro_solver.apply_physics_sources(density, v_phi, pressure, dt);
        global_time += dt;
        last_dt = dt;
      }

      HydroDiagnostics diag =
          compute_diagnostics(hydro_solver, density, v_r, v_theta, v_phi,
                              pressure, cycle, global_time, last_dt);

      if (cycle % params.diagnostics_interval == 0 || diagnostics_failed(diag)) {
        append_diagnostics(diagnostics_file, diag);
      }

      if (diagnostics_failed(diag)) {
        std::cerr << "\nCRITICAL ERROR: nonphysical state detected at cycle "
                  << cycle << ". Saving crash state." << std::endl;
        hydro_solver.save_grid_data(density, v_r, v_theta, v_phi, pressure,
                                    params.output_dir + "/grid_crash.csv");
        save_checkpoint(params.output_dir + "/checkpoint_crash.bin", density,
                        v_r, v_theta, v_phi, pressure, cycle, global_time,
                        params);
        return 1;
      }

      if (cycle % params.report_interval == 0) {
        std::cout << "[Cycle " << cycle << "/" << params.max_cycles
                  << "] t=" << global_time << " dt=" << last_dt
                  << " rho=[" << diag.min_density << ", " << diag.max_density
                  << "] P_min=" << diag.min_pressure
                  << " M_max=" << diag.max_mach << std::endl;
      }

      if (cycle % params.snapshot_interval == 0) {
        std::string grid_file =
            params.output_dir + "/grid_cycle_" + std::to_string(cycle) + ".csv";
        hydro_solver.save_grid_data(density, v_r, v_theta, v_phi, pressure,
                                    grid_file);
      }

      if (cycle % params.checkpoint_interval == 0) {
        save_checkpoint(checkpoint_file, density, v_r, v_theta, v_phi, pressure,
                        cycle, global_time, params);
      }

      if (params.t_end > 0.0 && global_time >= params.t_end) {
        std::cout << "Reached t_end at cycle " << cycle << std::endl;
        break;
      }
    }

    save_checkpoint(checkpoint_file, density, v_r, v_theta, v_phi, pressure,
                    final_cycle, global_time, params);

    std::cout << "\n--- Full Spherical Simulation Complete ---" << std::endl;
    std::cout << "Total simulation time: " << global_time << " [rg/c]"
              << std::endl;
    return 0;

  } catch (const std::exception &e) {
    std::cerr << "ERROR: " << e.what() << std::endl;
    return 1;
  }
}
