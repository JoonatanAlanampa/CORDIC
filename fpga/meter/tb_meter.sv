// tb_meter.sv — golden signatures: meter_core + the unchanged DUT in iverilog.
// +lo=<first> +hi=<last>  +log2n=<n>  [+dump=<file>] (hex uo bytes, for CRC cross-check)
//
// Copyright (c) 2026 Joonatan Alanampa
// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
`default_nettype none
module tb_meter;
  logic clk = 0; always #20 clk = ~clk;
  logic start = 0; logic [6:0] code_in = 0; logic [4:0] log2n = 20;
  wire [6:0] ui_code; wire rst_n, busy, done;
  wire [31:0] crc, ones7, rise6, first6, last6, rise0, first0;
  wire [7:0] uo, uio_out, uio_oe;

  meter_core mc (.clk(clk), .start(start), .code_in(code_in), .log2n(log2n),
      .ui_code(ui_code), .rst_n(rst_n), .uo(uo), .busy(busy), .done(done),
      .crc(crc), .ones7(ones7), .rise6(rise6), .first6(first6), .last6(last6),
      .rise0(rise0), .first0(first0));
  tt_um_joonatanalanampa_cordic dut (.ui_in({1'b0, ui_code}), .uo_out(uo),
      .uio_in(8'h00), .uio_out(uio_out), .uio_oe(uio_oe), .ena(1'b1),
      .clk(clk), .rst_n(rst_n));

  integer fd = 0; string dumpf;
  always @(posedge clk) if (fd != 0 && mc.st == 2'd2) $fwrite(fd, "%02x\n", uo);

  integer lo = 0, hi = 127, n = 20, c;
  initial begin
    if ($value$plusargs("lo=%d", lo)) ;
    if ($value$plusargs("hi=%d", hi)) ;
    if ($value$plusargs("log2n=%d", n)) ;
    if ($value$plusargs("dump=%s", dumpf)) fd = $fopen(dumpf, "w");
    log2n = n[4:0];
    repeat (4) @(posedge clk);
    for (c = lo; c <= hi; c++) begin
      code_in = c[6:0];
      @(negedge clk) start = 1; @(negedge clk) start = 0;
      @(posedge done); @(negedge clk);
      $display("SIG %0d %0d %08x %0d %0d %0d %0d %0d %0d",
               c, n, crc, ones7, rise6, first6, last6, rise0, first0);
    end
    if (fd != 0) $fclose(fd);
    $finish;
  end
endmodule
