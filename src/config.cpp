// config.cpp
#include "config.h"
#include "constants.h"
#include <cmath>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>

namespace {

constexpr double G_CGS = 6.67430e-8;
constexpr double C_CGS = 2.99792458e10;
constexpr double MSUN_CGS = 1.98847e33;

void require_positive(double value, const std::string &name) {
  if (!(std::isfinite(value) && value > 0.0)) {
    throw std::runtime_error("Invalid parameter " + name +
                             ": expected positive finite value");
  }
}

void require_positive_int(int value, const std::string &name) {
  if (value <= 0) {
    throw std::runtime_error("Invalid parameter " + name +
                             ": expected positive integer");
  }
}

void warn_unknown_key(const std::string &key, int line_number) {
  std::cerr << "WARNING: Unknown config key '" << key << "' on line "
            << line_number << std::endl;
}

} // namespace

SimulationParams load_config(const std::string &filename) {
  SimulationParams params;
  using namespace PhysConst;

  // Set safe defaults
  params.M_bh = 1.0;
  params.m_dot_d = 1.0;
  params.m_dot_h = 1.0;
  params.enable_cooling = 0;

  params.physical_bh_mass_msun = 10.0;
  params.density_scale_cgs = 1.0e-8;
  params.luminosity_scale_cgs = 1.0e37;
  params.time_unit_seconds = 0.0;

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

  params.v_R_in = -0.05; // Safe default
  params.v_z_in = -0.05;
  params.dt = 1.0e-3;
  params.cfl_number = 0.4; // Default CFL number
  params.flow_model = 1;
  params.rho_inf = 1.0;
  params.cs_inf = 0.1;
  params.lambda_bondi = 0.25;
  params.lambda_angular_momentum = 0.0;

  // Spherical grid defaults
  params.N_r = 128;
  params.N_theta = 64;
  params.r_min = 3.1;
  params.r_max = 250.0;
  params.log_grid = 1;  // Logarithmic by default (much better for accretion)

  // Legacy cylindrical defaults
  params.N_R = 100;
  params.N_z = 100;
  params.cell_size = 1.0;
  params.rho_bg = RHO_FLOOR;
  params.rho_in = 1.0;

  // Reproducible run defaults
  params.max_cycles = 100000;
  params.hydro_steps_per_cycle = 200;
  params.snapshot_interval = 100;
  params.checkpoint_interval = 1000;
  params.report_interval = 10;
  params.diagnostics_interval = 10;
  params.restart_from_checkpoint = 0;
  params.t_end = -1.0;
  params.output_dir = "output";

  std::ifstream file(filename);
  if (!file.is_open()) {
    throw std::runtime_error("Could not open config file: " + filename);
  }

  std::string line;
  int line_number = 0;
  while (std::getline(file, line)) {
    ++line_number;
    std::size_t comment_pos = line.find('#');
    if (comment_pos != std::string::npos) {
      line = line.substr(0, comment_pos);
    }

    std::istringstream iss(line);
    std::string key;
    if (!(iss >> key)) {
      continue;
    }

    if (key == "M_bh")
      iss >> params.M_bh;
    else if (key == "N_R")
      iss >> params.N_R;
    else if (key == "N_z")
      iss >> params.N_z;
    else if (key == "rho_bg")
      iss >> params.rho_bg;
    else if (key == "rho_in")
      iss >> params.rho_in;
    else if (key == "cell_size")
      iss >> params.cell_size;
    else if (key == "m_dot_d")
      iss >> params.m_dot_d;
    else if (key == "m_dot_h")
      iss >> params.m_dot_h;
    else if (key == "lambda_angular_momentum")
      iss >> params.lambda_angular_momentum;
    else if (key == "enable_cooling")
      iss >> params.enable_cooling;
    else if (key == "physical_bh_mass_msun")
      iss >> params.physical_bh_mass_msun;
    else if (key == "density_scale_cgs")
      iss >> params.density_scale_cgs;
    else if (key == "luminosity_scale_cgs")
      iss >> params.luminosity_scale_cgs;
    else if (key == "time_unit_seconds")
      iss >> params.time_unit_seconds;
    else if (key == "enable_bremsstrahlung_cooling")
      iss >> params.enable_bremsstrahlung_cooling;
    else if (key == "enable_inverse_compton_cooling")
      iss >> params.enable_inverse_compton_cooling;
    else if (key == "enable_alpha_viscosity")
      iss >> params.enable_alpha_viscosity;
    else if (key == "bremsstrahlung_coeff")
      iss >> params.bremsstrahlung_coeff;
    else if (key == "inverse_compton_coeff")
      iss >> params.inverse_compton_coeff;
    else if (key == "lamp_post_luminosity")
      iss >> params.lamp_post_luminosity;
    else if (key == "lamp_post_height")
      iss >> params.lamp_post_height;
    else if (key == "compton_radiation_temperature")
      iss >> params.compton_radiation_temperature;
    else if (key == "cooling_fraction_limit")
      iss >> params.cooling_fraction_limit;
    else if (key == "alpha_viscosity")
      iss >> params.alpha_viscosity;
    else if (key == "viscosity_fraction_limit")
      iss >> params.viscosity_fraction_limit;
    else if (key == "v_R_in")
      iss >> params.v_R_in;
    else if (key == "v_z_in")
      iss >> params.v_z_in;
    else if (key == "dt")
      iss >> params.dt;
    else if (key == "cfl_number")
      iss >> params.cfl_number;
    else if (key == "flow_model")
      iss >> params.flow_model;
    else if (key == "rho_inf")
      iss >> params.rho_inf;
    else if (key == "cs_inf")
      iss >> params.cs_inf;
    else if (key == "lambda_bondi")
      iss >> params.lambda_bondi;
    // --- Spherical grid parameters ---
    else if (key == "N_r")
      iss >> params.N_r;
    else if (key == "N_theta")
      iss >> params.N_theta;
    else if (key == "r_min")
      iss >> params.r_min;
    else if (key == "r_max")
      iss >> params.r_max;
    else if (key == "max_cycles")
      iss >> params.max_cycles;
    else if (key == "hydro_steps_per_cycle")
      iss >> params.hydro_steps_per_cycle;
    else if (key == "snapshot_interval")
      iss >> params.snapshot_interval;
    else if (key == "checkpoint_interval")
      iss >> params.checkpoint_interval;
    else if (key == "report_interval")
      iss >> params.report_interval;
    else if (key == "diagnostics_interval")
      iss >> params.diagnostics_interval;
    else if (key == "restart_from_checkpoint")
      iss >> params.restart_from_checkpoint;
    else if (key == "t_end")
      iss >> params.t_end;
    else if (key == "output_dir")
      iss >> params.output_dir;
    else if (key == "log_grid")
      iss >> params.log_grid;
    else
      warn_unknown_key(key, line_number);

    if (iss.fail()) {
      throw std::runtime_error("Failed to parse value for key '" + key +
                               "' on line " + std::to_string(line_number));
    }
  }
  file.close();

  require_positive(params.M_bh, "M_bh");
  require_positive(params.rho_inf, "rho_inf");
  require_positive(params.cs_inf, "cs_inf");
  require_positive(params.dt, "dt");
  require_positive(params.physical_bh_mass_msun, "physical_bh_mass_msun");
  require_positive(params.density_scale_cgs, "density_scale_cgs");
  require_positive(params.luminosity_scale_cgs, "luminosity_scale_cgs");
  require_positive_int(params.N_r, "N_r");
  require_positive_int(params.N_theta, "N_theta");
  require_positive_int(params.max_cycles, "max_cycles");
  require_positive_int(params.hydro_steps_per_cycle, "hydro_steps_per_cycle");
  require_positive_int(params.snapshot_interval, "snapshot_interval");
  require_positive_int(params.checkpoint_interval, "checkpoint_interval");
  require_positive_int(params.report_interval, "report_interval");
  require_positive_int(params.diagnostics_interval, "diagnostics_interval");

  if (params.N_r <= 8) {
    throw std::runtime_error(
        "Invalid parameter N_r: expected more than 8 cells for boundary zones");
  }
  if (params.N_theta < 2) {
    throw std::runtime_error(
        "Invalid parameter N_theta: expected at least 2 angular cells");
  }
  if (!(params.cfl_number > 0.0 && params.cfl_number <= 1.0)) {
    throw std::runtime_error("Invalid parameter cfl_number: expected 0 < CFL <= 1");
  }
  if (params.log_grid != 0 && params.log_grid != 1) {
    throw std::runtime_error("Invalid parameter log_grid: expected 0 or 1");
  }
  if (params.restart_from_checkpoint != 0 && params.restart_from_checkpoint != 1) {
    throw std::runtime_error(
        "Invalid parameter restart_from_checkpoint: expected 0 or 1");
  }
  if (params.enable_bremsstrahlung_cooling != 0 &&
      params.enable_bremsstrahlung_cooling != 1) {
    throw std::runtime_error(
        "Invalid parameter enable_bremsstrahlung_cooling: expected 0 or 1");
  }
  if (params.enable_inverse_compton_cooling != 0 &&
      params.enable_inverse_compton_cooling != 1) {
    throw std::runtime_error(
        "Invalid parameter enable_inverse_compton_cooling: expected 0 or 1");
  }
  if (params.enable_alpha_viscosity != 0 && params.enable_alpha_viscosity != 1) {
    throw std::runtime_error(
        "Invalid parameter enable_alpha_viscosity: expected 0 or 1");
  }
  if (!std::isfinite(params.bremsstrahlung_coeff) ||
      !std::isfinite(params.inverse_compton_coeff) ||
      !std::isfinite(params.lamp_post_luminosity) ||
      !std::isfinite(params.alpha_viscosity) ||
      params.bremsstrahlung_coeff < 0.0 ||
      params.inverse_compton_coeff < 0.0 || params.lamp_post_luminosity < 0.0 ||
      params.alpha_viscosity < 0.0) {
    throw std::runtime_error(
        "Invalid source coefficient: expected nonnegative finite values");
  }
  if (!(params.lamp_post_height > 0.0)) {
    throw std::runtime_error("Invalid parameter lamp_post_height: expected > 0");
  }
  if (!(params.cooling_fraction_limit > 0.0 &&
        params.cooling_fraction_limit <= 0.5)) {
    throw std::runtime_error(
        "Invalid parameter cooling_fraction_limit: expected 0 < value <= 0.5");
  }
  if (!(params.viscosity_fraction_limit > 0.0 &&
        params.viscosity_fraction_limit <= 0.5)) {
    throw std::runtime_error(
        "Invalid parameter viscosity_fraction_limit: expected 0 < value <= 0.5");
  }
  if (params.flow_model != 1) {
    throw std::runtime_error(
        "This academic hydro workflow expects flow_model 1 (Bondi spherical)");
  }
  if (params.output_dir.empty()) {
    throw std::runtime_error("Invalid parameter output_dir: expected nonempty path");
  }
  if (params.enable_cooling != 0) {
    std::cerr << "WARNING: enable_cooling is ignored by the hydro-only main "
                 "workflow; no Monte Carlo cooling will be sampled."
              << std::endl;
  }
  if (!(params.r_max > params.r_min)) {
    throw std::runtime_error("Invalid radial grid: r_max must exceed r_min");
  }

  // Calculate derived constants
  params.r_g = (2.0 * G * params.M_bh) / (C * C);
  params.R_ms = 3.0 * params.r_g;
  if (!(params.time_unit_seconds > 0.0)) {
    params.time_unit_seconds =
        G_CGS * params.physical_bh_mass_msun * MSUN_CGS /
        (C_CGS * C_CGS * C_CGS);
  }

  if (params.flow_model == 1) {
    // Bondi derived quantities
    params.r_B = (G * params.M_bh) / (params.cs_inf * params.cs_inf);
    params.M_dot_bondi = 4.0 * PI * params.lambda_bondi * params.rho_inf *
                         (G * params.M_bh) * (G * params.M_bh) /
                         (params.cs_inf * params.cs_inf * params.cs_inf);
    params.R_out = 5.0 * params.r_B;

    if (params.r_min <= 1.5 * params.r_g) {
      throw std::runtime_error(
          "Invalid radial grid: r_min must be greater than 1.5 * r_g");
    }
    if (params.r_max < 0.5 * params.r_B) {
      std::cerr << "WARNING: r_max is smaller than 0.5 r_B; validation figures "
                   "will not cover the Bondi scale."
                << std::endl;
    }
  } else {
    params.R_out = 300.0 * params.r_g;
  }

  // Compute spherical grid spacing
  if (params.log_grid == 1) {
    params.dr = std::log(params.r_max / params.r_min) / params.N_r;
  } else {
    params.dr = (params.r_max - params.r_min) / params.N_r;
  }
  params.dtheta = (PI / 2.0) / params.N_theta;

  std::cout << "--- Spherical Grid Configuration ---" << std::endl;
  std::cout << "N_r = " << params.N_r << ", N_theta = " << params.N_theta
            << std::endl;
  std::cout << "r_min = " << params.r_min << ", r_max = " << params.r_max
            << std::endl;
  std::cout << "r_g = " << params.r_g << ", r_B = " << params.r_B << std::endl;
  std::cout << "Log grid: " << (params.log_grid ? "YES" : "NO") << std::endl;
  std::cout << "dtheta = " << params.dtheta << " rad" << std::endl;
  std::cout << "CFL number = " << params.cfl_number << std::endl;
  std::cout << "time_unit_seconds = " << params.time_unit_seconds << std::endl;
  std::cout << "Output directory = " << params.output_dir << std::endl;

  return params;
}
