// tb_top.v - simulation harness shared by both cores (Icarus and Verilator).
//
//   +hex=<file>       program image ($readmemh, 32-bit words, base 0x0)
//   +trace=<file>     optional retirement trace (for differential testing)
//   +maxcycles=<n>    timeout (default 50,000,000)
//   +mispred=<file>   pipelined core: log the PC of every EX-stage redirect
//
// Memory map
//   0x0000_0000 - 0x0003_FFFF  256 KiB unified RAM (async read, sync write)
//   0x1000_0000                TOHOST : write 1 = pass, (n<<1)|1 = fail test n
//   0x1000_0004                PUTC   : write a character to stdout
//   0x1000_0008                STATS  : write 1 = start measuring, 0 = stop
//   0x1000_000C                CYCLE  : read the free-running cycle counter
`timescale 1ns/1ps
`include "rv32i_defs.vh"

module tb_top;
    parameter BP       = 0;    // branch-handling scheme (pipelined core only)
    parameter BTB_BITS = 6;    // log2(BTB entries)
    parameter PHT_BITS = 8;    // log2(pattern-history-table entries)
    parameter GHR_BITS = 8;    // global history length (gshare)
    parameter RAS_DEPTH = 4;   // return-address-stack entries

    localparam MEM_WORDS = 65536;
    localparam [31:0] TOHOST = 32'h1000_0000, PUTC = 32'h1000_0004, STATS = 32'h1000_0008;

    reg clk = 1'b0, rst = 1'b1;
    always #5 clk = ~clk;

    reg [31:0] mem [0:MEM_WORDS-1];

    wire [31:0] imem_addr, imem_rdata, dmem_addr, dmem_wdata, dmem_rdata;
    wire [3:0]  dmem_wstrb;
    wire        dmem_rd, trap;
    wire        rvfi_valid;
    wire [31:0] rvfi_pc, rvfi_insn, rvfi_rd_wdata, rvfi_mem_addr, rvfi_mem_wdata;
    wire [4:0]  rvfi_rd;
    wire [3:0]  rvfi_mem_wmask;

    assign imem_rdata = mem[imem_addr[17:2]];
    reg  [31:0] cycle_ctr = 32'd0;              // MMIO 0x1000_000C (read-only)
    always @(posedge clk) if (!rst) cycle_ctr <= cycle_ctr + 32'd1;
    assign dmem_rdata = (dmem_addr[31:28] == 4'h0) ? mem[dmem_addr[17:2]] :
                        (dmem_addr == 32'h1000_000C) ? cycle_ctr : 32'd0;

`ifdef PIPE
    rv32i_pipe #(.BP(BP), .BTB_BITS(BTB_BITS), .PHT_BITS(PHT_BITS),
                 .GHR_BITS(GHR_BITS), .RAS_DEPTH(RAS_DEPTH)) dut (
`else
    rv32i_single dut (
`endif
        .clk(clk), .rst(rst),
        .imem_addr(imem_addr), .imem_rdata(imem_rdata),
        .dmem_addr(dmem_addr), .dmem_wdata(dmem_wdata), .dmem_wstrb(dmem_wstrb),
        .dmem_rd(dmem_rd), .dmem_rdata(dmem_rdata), .trap(trap),
        .rvfi_valid(rvfi_valid), .rvfi_pc(rvfi_pc), .rvfi_insn(rvfi_insn),
        .rvfi_rd(rvfi_rd), .rvfi_rd_wdata(rvfi_rd_wdata),
        .rvfi_mem_addr(rvfi_mem_addr), .rvfi_mem_wdata(rvfi_mem_wdata),
        .rvfi_mem_wmask(rvfi_mem_wmask)
    );

    // ---------------- RAM writes + MMIO ----------------
    integer cycles = 0, instret = 0, total_cycles = 0, maxcycles, tf = 0, mf = 0;
    integer p_lu = 0, p_br = 0, p_brm = 0, p_j = 0, p_jr = 0, p_jrm = 0, p_idr = 0, p_exf = 0;
    reg        stats_on = 1'b1, stats_seen = 1'b0, done = 1'b0;
    reg [31:0] tohost_val = 32'd0;
    integer    k;
    always @(posedge clk) begin
        if (!rst && |dmem_wstrb) begin
            if (dmem_addr[31:28] == 4'h0) begin
                for (k = 0; k < 4; k = k + 1)
                    if (dmem_wstrb[k]) mem[dmem_addr[17:2]][8*k +: 8] <= dmem_wdata[8*k +: 8];
            end else if (dmem_addr == TOHOST) begin
                tohost_val <= dmem_wdata; done <= 1'b1;
            end else if (dmem_addr == PUTC) begin
                $write("%c", dmem_wdata[7:0]);
            end else if (dmem_addr == STATS) begin
                if (!stats_seen) begin
                    // first marker: discard start-up code from the measurement
                    cycles = 0; instret = 0;
                    p_lu = 0; p_br = 0; p_brm = 0; p_j = 0; p_jr = 0; p_jrm = 0; p_idr = 0; p_exf = 0;
                end
                stats_seen <= 1'b1;
                stats_on   <= dmem_wdata[0];
            end
        end
    end

    // ---------------- counters + trace ----------------
    reg [1023:0] hexfile, tracefile;

    always @(posedge clk) if (!rst) begin
        total_cycles = total_cycles + 1;
        if (stats_on) begin
            cycles = cycles + 1;
            if (rvfi_valid) instret = instret + 1;
`ifdef PIPE
            p_lu  = p_lu  + dut.ev_loaduse;
            p_br  = p_br  + dut.ev_branch;
            p_brm = p_brm + dut.ev_br_mispred;
            p_j   = p_j   + dut.ev_jump;
            p_jr  = p_jr  + dut.ev_jalr;
            p_jrm = p_jrm + dut.ev_jalr_mispred;
            p_idr = p_idr + dut.ev_id_redirect;
            p_exf = p_exf + dut.ev_ex_flush;
            if (mf != 0 && dut.ev_ex_flush) $fwrite(mf, "%08x %0d\n", dut.e_pc, dut.ev_br_mispred);
`endif
        end
        if (rvfi_valid && tf != 0) begin
            $fwrite(tf, "%08x %08x %0d %08x", rvfi_pc, rvfi_insn, rvfi_rd, rvfi_rd_wdata);
            if (|rvfi_mem_wmask) $fwrite(tf, " M %08x %08x %x", rvfi_mem_addr, rvfi_mem_wdata, rvfi_mem_wmask);
            $fwrite(tf, "\n");
        end
    end

    initial begin
        if (!$value$plusargs("hex=%s", hexfile)) begin
            $display("usage: +hex=<program.hex>"); $finish;
        end
        if (!$value$plusargs("maxcycles=%d", maxcycles)) maxcycles = 50000000;
        if ($value$plusargs("trace=%s", tracefile)) tf = $fopen(tracefile, "w");
        if ($value$plusargs("mispred=%s", tracefile)) mf = $fopen(tracefile, "w");
        for (k = 0; k < MEM_WORDS; k = k + 1) mem[k] = 32'd0;
        $readmemh(hexfile, mem);
        repeat (3) @(posedge clk);
        @(negedge clk) rst = 1'b0;   // release reset away from the active edge
        while (!done && !trap && total_cycles < maxcycles) @(posedge clk);
        repeat (2) @(posedge clk);   // let the store/trace settle
        if (tf != 0) $fclose(tf);
        if (mf != 0) $fclose(mf);
        if (done && tohost_val == 32'd1)
            $display("RESULT PASS cycles=%0d instret=%0d", cycles, instret);
        else if (done)
            $display("RESULT FAIL test=%0d cycles=%0d instret=%0d", tohost_val >> 1, cycles, instret);
        else if (trap)
            $display("RESULT TRAP pc=%08x cycles=%0d instret=%0d", imem_addr, cycles, instret);
        else
            $display("RESULT TIMEOUT cycles=%0d instret=%0d", cycles, instret);
`ifdef PIPE
        $display("PERF loaduse_stalls=%0d branches=%0d br_mispred=%0d jumps=%0d jalr=%0d jalr_mispred=%0d id_redirects=%0d ex_flushes=%0d",
                 p_lu, p_br, p_brm, p_j, p_jr, p_jrm, p_idr, p_exf);
`endif
        $finish;
    end
endmodule
