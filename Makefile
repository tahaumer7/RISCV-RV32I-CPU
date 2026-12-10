# RV32I cores - build, test and benchmark
RISCV_PREFIX ?= riscv64-unknown-elf-
CC      = $(RISCV_PREFIX)gcc
OBJCOPY = $(RISCV_PREFIX)objcopy
OBJDUMP = $(RISCV_PREFIX)objdump
ARCH    = -march=rv32i -mabi=ilp32
RVTESTS ?= third_party/riscv-tests
BUILD   = build

RTL_COMMON = rtl/common/rv_alu.v rtl/common/rv_regfile.v rtl/common/rv_decode.v rtl/common/rv_lsu.v
RTL_SINGLE = $(RTL_COMMON) rtl/single_cycle/rv32i_single.v
RTL_PIPE   = $(RTL_COMMON) rtl/pipeline/rv_bpred.v rtl/pipeline/rv32i_pipe.v
INC        = -Irtl/common

# rv32ui tests (fence_i needs Zifencei, ma_data needs misaligned support: both outside RV32I base)
RV32UI = simple add addi and andi auipc beq bge bgeu blt bltu bne jal jalr lb lbu lh lhu lui lw \
         or ori sb sh sll slli slt slti sltiu sltu sra srai srl srli sub sw xor xori ld_st st_ld fence
TEST_HEX = $(addprefix $(BUILD)/rv32ui/,$(addsuffix .hex,$(RV32UI)))

.PRECIOUS: %.elf $(BUILD)/%.elf $(BUILD)/rv32ui/%.elf
.PHONY: all tests test-single test-pipe test-pipe-all diff bench bench-quick study synth plots clean
all: test-single

$(BUILD)/rv32ui/%.elf: $(RVTESTS)/isa/rv32ui/%.S sw/riscv-tests-env/riscv_test.h
	@mkdir -p $(dir $@)
	$(CC) $(ARCH) -nostdlib -nostartfiles -static -Isw/riscv-tests-env -I$(RVTESTS)/isa/macros/scalar \
	      -Wl,--no-warn-rwx-segments -T sw/common/link.ld $< -o $@

%.hex: %.elf
	$(OBJCOPY) -O binary $< $*.bin
	python3 tools/elf2hex.py $*.bin $@
	$(OBJDUMP) -d $< > $*.dis

tests: $(TEST_HEX)

$(BUILD)/sim_single: $(RTL_SINGLE) tb/tb_top.v
	@mkdir -p $(BUILD)
	iverilog -g2012 $(INC) -o $@ tb/tb_top.v $(RTL_SINGLE)

$(BUILD)/sim_pipe: $(RTL_PIPE) tb/tb_top.v
	@mkdir -p $(BUILD)
	iverilog -g2012 -DPIPE $(INC) -o $@ tb/tb_top.v $(RTL_PIPE)

test-single: $(BUILD)/sim_single tests
	python3 tools/run_tests.py --sim "vvp -n $(BUILD)/sim_single" $(TEST_HEX)

test-pipe: $(BUILD)/sim_pipe tests
	python3 tools/run_tests.py --sim "vvp -n $(BUILD)/sim_pipe" $(TEST_HEX)

PIPE_SIMS = $(foreach b,0 1 2 3 4,$(BUILD)/sim_pipe_bp$(b))
$(BUILD)/sim_pipe_bp%: $(RTL_PIPE) tb/tb_top.v
	@mkdir -p $(BUILD)
	iverilog -g2012 -DPIPE $(INC) -Ptb_top.BP=$* -o $@ tb/tb_top.v $(RTL_PIPE)

test-pipe-all: $(PIPE_SIMS) tests
	@for b in 0 1 2 3 4; do echo "== BP=$$b"; \
	  python3 tools/run_tests.py --sim "vvp -n $(BUILD)/sim_pipe_bp$$b" --extra "+maxcycles=100000" $(TEST_HEX) | tail -1 || exit 1; done

# random differential testing against the Python ISS
SEEDS ?= 0:200
diff: $(BUILD)/sim_single $(PIPE_SIMS)
	python3 verif/run_diff.py --seeds $(SEEDS) --sims $(BUILD)/sim_single $(PIPE_SIMS)

bench:
	python3 tools/build_bench.py

bench-quick: bench
	python3 -c "import sys; sys.path.insert(0,'tools'); import run_study as r; \
	e=r.model('bp4', BP=4, **r.DEFAULT); rows=[r.run(e,b) for b in r.BENCHES]; \
	[print(x['bench'], 'ok' if x['ok'] else 'FAIL', round(x['cycles']/x['instret'],3)) for x in rows]; \
	sys.exit(0 if all(x['ok'] for x in rows) else 1)"

study: bench
	python3 tools/run_study.py

synth:
	python3 tools/synth.py

plots:
	python3 tools/plot_results.py

clean:
	rm -rf $(BUILD)
