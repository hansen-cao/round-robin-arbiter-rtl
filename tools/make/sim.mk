# Per-bench targets over sj: make xrun [SEED= TESTNAME= TIMEOUT=], simvision, clean.
SJ_ROOT ?= $(shell git rev-parse --show-toplevel)
SJ      := python3 $(SJ_ROOT)/sj

# <module>/tb/<lane>/: the lane is this folder, the module two up.
LANE   := $(notdir $(CURDIR))
MODULE := $(notdir $(patsubst %/,%,$(dir $(patsubst %/,%,$(dir $(CURDIR))))))
UVM    := $(if $(filter uvm,$(LANE)),--uvm)

SIM_FLAGS := $(UVM) $(if $(SEED),--seed $(SEED)) $(if $(TESTNAME),--test $(TESTNAME)) \
             $(if $(TIMEOUT),--timeout $(TIMEOUT)) $(if $(UVM_VERBOSITY),--verbosity $(UVM_VERBOSITY))

.PHONY: xrun simvision clean
xrun:
	$(SJ) sim $(MODULE) $(SIM_FLAGS) --waves

simvision:
	$(SJ) sim $(MODULE) $(UVM) --view

clean:
	$(SJ) sim $(MODULE) $(UVM) --clean
