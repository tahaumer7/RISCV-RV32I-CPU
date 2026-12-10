// synth_top.v - synthesis wrapper: the core with its memory ports as FPGA
// pins and the retirement-trace (debug) outputs left unconnected.
module synth_top #(
    parameter PIPE = 1,
    parameter BP = 4, parameter BTB_BITS = 6, parameter PHT_BITS = 8,
    parameter GHR_BITS = 8, parameter RAS_DEPTH = 4
) (
    input  wire        clk, rst,
    output wire [31:0] imem_addr,
    input  wire [31:0] imem_rdata,
    output wire [31:0] dmem_addr, dmem_wdata,
    output wire [3:0]  dmem_wstrb,
    output wire        dmem_rd,
    input  wire [31:0] dmem_rdata,
    output wire        trap
);
    generate if (PIPE) begin : g_pipe
        rv32i_pipe #(.BP(BP), .BTB_BITS(BTB_BITS), .PHT_BITS(PHT_BITS),
                     .GHR_BITS(GHR_BITS), .RAS_DEPTH(RAS_DEPTH)) core (
            .clk(clk), .rst(rst), .imem_addr(imem_addr), .imem_rdata(imem_rdata),
            .dmem_addr(dmem_addr), .dmem_wdata(dmem_wdata), .dmem_wstrb(dmem_wstrb),
            .dmem_rd(dmem_rd), .dmem_rdata(dmem_rdata), .trap(trap),
            .rvfi_valid(), .rvfi_pc(), .rvfi_insn(), .rvfi_rd(), .rvfi_rd_wdata(),
            .rvfi_mem_addr(), .rvfi_mem_wdata(), .rvfi_mem_wmask());
    end else begin : g_single
        rv32i_single core (
            .clk(clk), .rst(rst), .imem_addr(imem_addr), .imem_rdata(imem_rdata),
            .dmem_addr(dmem_addr), .dmem_wdata(dmem_wdata), .dmem_wstrb(dmem_wstrb),
            .dmem_rd(dmem_rd), .dmem_rdata(dmem_rdata), .trap(trap),
            .rvfi_valid(), .rvfi_pc(), .rvfi_insn(), .rvfi_rd(), .rvfi_rd_wdata(),
            .rvfi_mem_addr(), .rvfi_mem_wdata(), .rvfi_mem_wmask());
    end endgenerate
endmodule
