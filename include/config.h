// config.h
#pragma once
#include <string>

// A struct to hold all simulation physics and grid parameters
struct SimulationParams {
  double M_bh;

  // --- Spherical Grid Parameters ---
  int N_r;      // Number of radial cells
  int N_theta;  // Number of angular cells (0 to pi/2)
  double r_min; // Inner radial boundary (should be > 1.5 * r_g)
  double r_max; // Outer radial boundary
  double dr;    // Radial cell size (computed)
  double dtheta; // Angular cell size (computed)
  int log_grid; // 1 = logarithmic radial spacing, 0 = uniform

  // Legacy cylindrical params (kept for backward compat with MC engine)
  int N_R;
  int N_z;
  double cell_size;

  double rho_bg;
  double rho_in;

  // Accretion rates for the two-component flow
  double m_dot_d; // Keplerian disk rate
  double m_dot_h; // Sub-Keplerian halo rate

  double M_dot_bondi;

  int enable_cooling; // Legacy cooling switch; local cooling uses switches below

  // --- Physical scaling for radiation diagnostics ---
  double physical_bh_mass_msun; // Black-hole mass for cgs/time conversion
  double density_scale_cgs;     // Density unit in g cm^-3
  double luminosity_scale_cgs;  // Luminosity unit in erg s^-1
  double time_unit_seconds;     // One code time unit in seconds

  // --- Local source-term physics ---
  int enable_bremsstrahlung_cooling;
  int enable_inverse_compton_cooling;
  int enable_alpha_viscosity;
  double bremsstrahlung_coeff;       // Code-unit free-free cooling strength
  double inverse_compton_coeff;      // Code-unit Compton coupling strength
  double lamp_post_luminosity;       // Code-unit central luminosity
  double lamp_post_height;           // Code-unit height on the polar axis
  double compton_radiation_temperature; // Code-unit radiation temperature
  double cooling_fraction_limit;     // Max internal-energy change per source step
  double alpha_viscosity;            // Shakura-Sunyaev alpha
  double viscosity_fraction_limit;   // Max viscous heating fraction per step

  // Velocity injection and Timestep control
  double v_R_in;
  double v_z_in;
  double dt;
  double cfl_number; // CFL safety factor (0.0 < CFL <= 1.0, typically 0.3-0.5)

  // Run control and output cadence
  int max_cycles;
  int hydro_steps_per_cycle;
  int snapshot_interval;
  int checkpoint_interval;
  int report_interval;
  int diagnostics_interval;
  int restart_from_checkpoint; // 1 = explicit restart, 0 = fresh initialization
  double t_end;                // Physical stop time; <= 0 disables time stop
  std::string output_dir;

  // Derived constants calculated after reading the file
  double r_g;   // Schwarzschild Radius
  double R_ms;  // Marginally stable radius
  double R_out; // Outer edge of the simulation
  double r_B;   // Bondi radius

  double lambda_angular_momentum; // Specific angular momentum of the flow

  // Flow model selector
  // 0 = Two-component (Keplerian + sub-Keplerian), current default
  // 1 = Bondi spherical accretion
  int flow_model;

  // Bondi-specific parameters
  double rho_inf;      // Gas density at infinity
  double cs_inf;       // Sound speed at infinity
  double lambda_bondi; // Bondi eigenvalue (depends on gamma)
};

// Function declaration to read the file
SimulationParams load_config(const std::string &filename);
