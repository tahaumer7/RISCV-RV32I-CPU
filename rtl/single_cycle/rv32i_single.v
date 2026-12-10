// rv32i_single.v - single-cycle RV32I core (one instruction per clock).
//
// Memory ports are asynchronous-read / synchronous-write, Harvard style
// (the testbench backs both with one unified array).
// ECALL, EBREAK and illegal instructions raise `trap` and halt the core.
// The rvfi_* outputs report every retired instruction for trace checking.
`include "rv32i_defs.vh"

module rv32i_single #(
    parameter [31:0] RESET_PC = 32'h0000_0000
) (
    input  wire        clk,
    input  wire        rst,
    // instruction memory
    output wire [31:0] imem_addr,
    input  wire [31:0] imem_rdata,
    // data memory
    output wire [31:0] dmem_addr,
    output wire [31:0] dmem_wdata,
    output wire [3:0]  dmem_wstrb,
    output wire        dmem_rd,
    input  wire [31:0] dmem_rdata,
    // status
    output reg         trap,
    // retirement trace
    output wire        rvfi_valid,
    output wire [31:0] rvfi_pc,
    output wire [31:0] rvfi_insn,
    output wire [4:0]  rvfi_rd,
    output wire [31:0] rvfi_rd_wdata,
    output wire [31:0] rvfi_mem_addr,
    output wire [31:0] rvfi_mem_wdata,
    output wire [3:0]  rvfi_mem_wmask
);
    reg  [31:0] pc;
    wire [31:0] inst = imem_rdata;
    assign imem_addr = pc;

    // ---------------- decode ----------------
    wire [31:0] imm;
    wire [4:0]  rs1, rs2, rd;
    wire        uses_rs1, uses_rs2, reg_we, b_imm, mem_rd, mem_wr, illegal, is_system;
    wire [1:0]  a_sel, wb_sel;
    wire [3:0]  alu_op;
    wire [2:0]  funct3, cf;

    rv_decode u_dec (
        .inst(inst), .imm(imm), .rs1(rs1), .rs2(rs2), .rd(rd),
        .uses_rs1(uses_rs1), .uses_rs2(uses_rs2), .reg_we(reg_we),
        .a_sel(a_sel), .b_imm(b_imm), .alu_op(alu_op), .wb_sel(wb_sel),
        .mem_rd(mem_rd), .mem_wr(mem_wr), .funct3(funct3), .cf(cf),
        .illegal(illegal), .is_system(is_system)
    );

    // ---------------- register file ----------------
    wire [31:0] rs1_val, rs2_val, wb_val;
    wire        do_wb = reg_we && !illegal && !trap;

    rv_regfile #(.WRITE_FIRST(0)) u_rf (
        .clk(clk), .ra1(rs1), .ra2(rs2), .rd1(rs1_val), .rd2(rs2_val),
        .we(do_wb), .wa(rd), .wd(wb_val)
    );

    // ---------------- execute ----------------
    wire [31:0] alu_a = (a_sel == `A_PC) ? pc : (a_sel == `A_ZERO) ? 32'd0 : rs1_val;
    wire [31:0] alu_b = b_imm ? imm : rs2_val;
    wire [31:0] alu_y;
    rv_alu u_alu (.a(alu_a), .b(alu_b), .op(alu_op), .y(alu_y));

    wire br_taken;
    rv_branch_cmp u_bc (.funct3(funct3), .a(rs1_val), .b(rs2_val), .taken(br_taken));

    wire [31:0] pc_plus4  = pc + 32'd4;
    wire [31:0] br_target = pc + imm;
    wire [31:0] jr_target = (rs1_val + imm) & ~32'd1;
    wire is_jal  = (inst[6:0] == `OP_JAL);
    wire is_jalr = (inst[6:0] == `OP_JALR);

    wire [31:0] next_pc = is_jal                          ? br_target :
                          is_jalr                         ? jr_target :
                          (cf == `CF_BRANCH && br_taken)  ? br_target : pc_plus4;

    // ---------------- memory ----------------
    wire        mem_en = !illegal && !trap;
    assign dmem_addr = alu_y;
    assign dmem_rd   = mem_rd && mem_en;
    rv_store_align u_st (.funct3(funct3), .addr_lo(alu_y[1:0]), .data(rs2_val),
                         .en(mem_wr && mem_en), .wdata(dmem_wdata), .wstrb(dmem_wstrb));
    wire [31:0] load_val;
    rv_load_extend u_ld (.funct3(funct3), .addr_lo(alu_y[1:0]), .rdata(dmem_rdata), .value(load_val));

    // ---------------- write-back ----------------
    assign wb_val = (wb_sel == `WB_MEM) ? load_val :
                    (wb_sel == `WB_PC4) ? pc_plus4 : alu_y;

    always @(posedge clk) begin
        if (rst) begin
            pc   <= RESET_PC;
            trap <= 1'b0;
        end else if (!trap) begin
            if (illegal) trap <= 1'b1;
            else         pc   <= next_pc;
        end
    end

    // ---------------- retirement trace ----------------
    assign rvfi_valid     = !rst && !trap && !illegal;
    assign rvfi_pc        = pc;
    assign rvfi_insn      = inst;
    assign rvfi_rd        = (reg_we && rd != 5'd0) ? rd : 5'd0;
    assign rvfi_rd_wdata  = (reg_we && rd != 5'd0) ? wb_val : 32'd0;
    assign rvfi_mem_addr  = dmem_addr;
    assign rvfi_mem_wdata = dmem_wdata;
    assign rvfi_mem_wmask = dmem_wstrb;
endmodule
