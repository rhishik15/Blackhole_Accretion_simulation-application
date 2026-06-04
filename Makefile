# ──────────────────────────────────────────────────────────────
# Makefile for XRDSpherical — Bondi Accretion Simulation
# ──────────────────────────────────────────────────────────────

CXX       := clang++
CXXFLAGS  := -std=c++17 -O2 -Wall -Wextra
DEPFLAGS  := -MMD -MP
INCLUDES  := -Iinclude
LDFLAGS   :=

# OpenMP support (optional — enable if libomp is installed via Homebrew)
# Install with: brew install libomp
LIBOMP_PREFIX := $(shell brew --prefix libomp 2>/dev/null)
ifeq ($(wildcard $(LIBOMP_PREFIX)/include/omp.h),)
  $(info OpenMP not found — single-threaded build. Install with: brew install libomp)
else
  CXXFLAGS += -Xpreprocessor -fopenmp -I$(LIBOMP_PREFIX)/include
  LDFLAGS  += -L$(LIBOMP_PREFIX)/lib -lomp
  $(info OpenMP enabled via $(LIBOMP_PREFIX))
endif

# Source and object files
SRC_DIR   := src
BUILD_DIR := build
SOURCES   := $(wildcard $(SRC_DIR)/*.cpp)
OBJECTS   := $(patsubst $(SRC_DIR)/%.cpp,$(BUILD_DIR)/%.o,$(SOURCES))
DEPS      := $(OBJECTS:.o=.d)
TARGET    := $(BUILD_DIR)/xrd_spherical

# ──────────────────────────────────────────────────────────────
# Build targets
# ──────────────────────────────────────────────────────────────

.PHONY: all clean debug run test figures dashboard xray-lags study study-run

all: $(TARGET)
	@echo "✅ Build complete: $(TARGET)"

$(TARGET): $(OBJECTS)
	$(CXX) $(CXXFLAGS) $(OBJECTS) -o $@ $(LDFLAGS)

$(BUILD_DIR)/%.o: $(SRC_DIR)/%.cpp | $(BUILD_DIR)
	$(CXX) $(CXXFLAGS) $(DEPFLAGS) $(INCLUDES) -c $< -o $@

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

# Debug build with sanitizers
debug: CXXFLAGS := -std=c++17 -g -O0 -Wall -Wextra -fsanitize=address,undefined
debug: LDFLAGS  := -fsanitize=address,undefined
debug: clean $(TARGET)
	@echo "🐛 Debug build complete (with sanitizers)"

# Run the simulation
run: $(TARGET)
	@mkdir -p output
	cd $(BUILD_DIR) && cp ../params.txt . 2>/dev/null || true
	cd $(BUILD_DIR) && ./xrd_spherical

# ── Test Suite ──────────────────────────────────────────────
# Compile the test suite with all library objects (except main.o)
TEST_SRC    := tests/test_suite.cpp
TEST_TARGET := $(BUILD_DIR)/test_suite
LIB_OBJECTS := $(filter-out $(BUILD_DIR)/main.o,$(OBJECTS))

test: $(LIB_OBJECTS) | $(BUILD_DIR)
	$(CXX) $(CXXFLAGS) $(INCLUDES) $(TEST_SRC) $(LIB_OBJECTS) -o $(TEST_TARGET) $(LDFLAGS)
	@echo "🧪 Test build complete"
	@echo "────────────────────────────────────────"
	cd $(BUILD_DIR) && cp ../params.txt . 2>/dev/null || true
	cd $(BUILD_DIR) && ./test_suite

figures:
	python3 scripts/generate_figures.py

dashboard:
	python3 scripts/dashboard/app.py

xray-lags:
	python3 scripts/xray_lag_postprocess.py

study:
	python3 scripts/run_validation_study.py

study-run:
	python3 scripts/run_validation_study.py --execute

clean:
	rm -rf $(BUILD_DIR)
	@echo "🧹 Clean complete"

-include $(DEPS)
