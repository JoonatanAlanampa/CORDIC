// meter_core.sv — bit-exact signature meter for CORDIC-1 on the ULX3S.
//
// On start: drive the frequency code, hold the DUT in reset for 16 clocks,
// release, then for exactly 2^log2n clocks fold every uo_out byte into a
// CRC-32 and count a few human-readable things. The SAME module runs in
// iverilog against the same DUT RTL, so hardware and simulation must agree
// to the bit — any single wrong bit in any cycle changes the CRC.
//
// Copyright (c) 2026 Joonatan Alanampa
// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module meter_core (
    input  wire        clk,
    input  wire        start,     // 1-cycle pulse
    input  wire [6:0]  code_in,
    input  wire [4:0]  log2n,     // window = 2^log2n clocks after reset
    output logic [6:0] ui_code = 7'd0,
    output logic       rst_n   = 1'b1,
    input  wire  [7:0] uo,
    output logic       busy    = 1'b0,
    output logic       done    = 1'b0,
    output logic [31:0] crc,      // CRC-32 (zlib) of the uo byte stream
    output logic [31:0] ones7,    // clocks with uo[7] (sine sigma-delta) high
    output logic [31:0] rise6,    // uo[6] square rising edges
    output logic [31:0] first6,   // cycle of the first uo[6] rise
    output logic [31:0] last6,    // cycle of the last uo[6] rise
    output logic [31:0] rise0,    // uo[0] heartbeat rising edges
    output logic [31:0] first0    // cycle of the first uo[0] rise
);

  function automatic [31:0] crc32_byte(input [31:0] c, input [7:0] d);
    reg [31:0] r;
    integer b;
    begin
      r = c ^ {24'b0, d};
      for (b = 0; b < 8; b = b + 1)
        r = r[0] ? ((r >> 1) ^ 32'hEDB88320) : (r >> 1);
      crc32_byte = r;
    end
  endfunction

  localparam [1:0] S_IDLE = 2'd0, S_RST = 2'd1, S_RUN = 2'd2;
  logic [1:0]  st = S_IDLE;
  logic [31:0] cyc, last;
  logic [31:0] c;
  logic        p6, p0;

  assign crc = ~c;

  always_ff @(posedge clk) begin
    done <= 1'b0;
    case (st)
      S_IDLE:
        if (start) begin
          ui_code <= code_in;
          rst_n   <= 1'b0;
          busy    <= 1'b1;
          last    <= (32'd1 << log2n) - 32'd1;
          cyc     <= 32'd0;
          st      <= S_RST;
        end
      S_RST: begin
        cyc <= cyc + 32'd1;
        if (cyc == 32'd15) begin
          rst_n <= 1'b1;
          cyc   <= 32'd0;
          c     <= 32'hFFFFFFFF;
          ones7 <= 32'd0; rise6 <= 32'd0; rise0 <= 32'd0;
          first6 <= 32'hFFFFFFFF; last6 <= 32'hFFFFFFFF;
          first0 <= 32'hFFFFFFFF;
          p6 <= 1'b0; p0 <= 1'b0;
          st <= S_RUN;
        end
      end
      S_RUN: begin
        // first S_RUN cycle = first clock edge with rst_n high
        c     <= crc32_byte(c, uo);
        ones7 <= ones7 + {31'b0, uo[7]};
        p6 <= uo[6]; p0 <= uo[0];
        if (uo[6] && !p6) begin
          rise6 <= rise6 + 32'd1;
          last6 <= cyc;
          if (rise6 == 32'd0) first6 <= cyc;
        end
        if (uo[0] && !p0) begin
          rise0 <= rise0 + 32'd1;
          if (rise0 == 32'd0) first0 <= cyc;
        end
        cyc <= cyc + 32'd1;
        if (cyc == last) begin
          busy <= 1'b0;
          done <= 1'b1;
          st   <= S_IDLE;
        end
      end
      default: st <= S_IDLE;
    endcase
  end

endmodule
