// constants.h
// Centralized physical constants for the entire simulation.
// ALL source files should use these instead of local definitions.
#pragma once

namespace PhysConst {

// Adiabatic index (ultra-relativistic gas)
constexpr double GAMMA = 4.0 / 3.0;
constexpr double GAMMA_M1 = GAMMA - 1.0; // 1/3

// Gravitational constant (geometric units)
constexpr double G = 1.0;

// Speed of light (geometric units)
constexpr double C = 1.0;

// Boltzmann constant in keV/K
constexpr double K_B = 8.617e-8;

// Electron rest mass energy in keV
constexpr double M_E_C2 = 511.0;

// Floor values (minimum allowed for numerical stability)
constexpr double RHO_FLOOR = 1.0e-6;
constexpr double P_FLOOR = 1.0e-6;

// Pi (in case M_PI is not available)
constexpr double PI = 3.14159265358979323846;

} // namespace PhysConst
