// ulx3s_meter.sv — CORDIC-1 on the ULX3S 85F, measured over the FTDI UART.
//
// tt_um_joonatanalanampa_cordic is instantiated UNCHANGED. 115200 8N1.
//   host -> FPGA:  byte 0x00..0x7F = frequency code
//                  byte 0x80|log2n = run meter_core for 2^log2n clocks
//   FPGA -> host:  A5 5A code log2n, then crc ones7 rise6 first6 last6
//                  rise0 first0 as 32-bit little-endian (32 bytes total)
// Idle: the DUT free-runs the last code; LEDs = uo, audio jack = sine/square
// exactly as the stock harness wires them.
//
// Copyright (c) 2026 Joonatan Alanampa
// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module ulx3s_meter (
    input  wire       clk_25mhz,
    input  wire       ftdi_txd,    // FPGA receives
    output wire       ftdi_rxd,    // FPGA transmits
    output wire [7:0] led,
    output wire [3:0] audio_l,
    output wire [3:0] audio_r,
    output wire       wifi_gpio0
);
  assign wifi_gpio0 = 1'b1;
  wire clk = clk_25mhz;
  localparam int DIV = 217;       // 25 MHz / 115200

  // ------------------------------------------------------------ UART RX
  logic [2:0] rxs = 3'b111;
  always_ff @(posedge clk) rxs <= {rxs[1:0], ftdi_txd};
  wire rx = rxs[2];
  logic [7:0] rx_cnt = 0; logic [3:0] rx_bit = 0; logic [7:0] rx_sh;
  logic rx_act = 0, rx_vld = 0; logic [7:0] rx_byte;
  always_ff @(posedge clk) begin
    rx_vld <= 1'b0;
    if (!rx_act) begin
      if (!rx) begin rx_act <= 1'b1; rx_cnt <= 8'(DIV/2); rx_bit <= 0; end
    end else if (rx_cnt != 0) rx_cnt <= rx_cnt - 8'd1;
    else begin
      rx_cnt <= 8'(DIV - 1);
      if (rx_bit == 0) begin
        if (rx) rx_act <= 1'b0;                 // false start
        rx_bit <= 1;
      end else if (rx_bit <= 8) begin
        rx_sh <= {rx, rx_sh[7:1]}; rx_bit <= rx_bit + 4'd1;
      end else begin
        rx_act <= 1'b0;
        if (rx) begin rx_byte <= rx_sh; rx_vld <= 1'b1; end
      end
    end
  end

  // ------------------------------------------------------------ meter + DUT
  logic [6:0] code_q = 7'd0;
  logic [4:0] n_q = 5'd20;
  logic start = 1'b0;
  always_ff @(posedge clk) begin
    start <= 1'b0;
    if (rx_vld) begin
      if (!rx_byte[7]) code_q <= rx_byte[6:0];
      else begin n_q <= rx_byte[4:0]; start <= 1'b1; end
    end
  end

  wire [6:0] ui_code; wire rst_n, busy, done;
  wire [31:0] crc, ones7, rise6, first6, last6, rise0, first0;
  wire [7:0] uo_out, uio_out, uio_oe;

  meter_core mc (
      .clk(clk), .start(start), .code_in(code_q), .log2n(n_q),
      .ui_code(ui_code), .rst_n(rst_n), .uo(uo_out), .busy(busy), .done(done),
      .crc(crc), .ones7(ones7), .rise6(rise6), .first6(first6), .last6(last6),
      .rise0(rise0), .first0(first0));

  tt_um_joonatanalanampa_cordic dut (
      .ui_in({1'b0, ui_code}), .uo_out(uo_out), .uio_in(8'h00),
      .uio_out(uio_out), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));

  assign led = uo_out;
  assign audio_l = {4{uo_out[7]}};
  assign audio_r = {4{uo_out[6]}};

  // ------------------------------------------------------------ UART TX
  logic [255:0] frame; logic [5:0] left = 0;
  logic [9:0] tx_sh = 10'h3FF; logic [3:0] tx_bits = 0; logic [7:0] tx_cnt = 0;
  assign ftdi_rxd = tx_sh[0];
  always_ff @(posedge clk) begin
    if (done) begin
      frame <= {first0, rise0, last6, first6, rise6, ones7, crc,
                3'b0, n_q, 1'b0, ui_code, 8'h5A, 8'hA5};
      left  <= 6'd32;
    end else if (tx_bits == 0 && left != 0) begin
      tx_sh   <= {1'b1, frame[7:0], 1'b0};
      frame   <= frame >> 8;
      left    <= left - 6'd1;
      tx_bits <= 4'd10; tx_cnt <= 8'(DIV - 1);
    end else if (tx_bits != 0) begin
      if (tx_cnt != 0) tx_cnt <= tx_cnt - 8'd1;
      else begin
        tx_sh <= {1'b1, tx_sh[9:1]}; tx_bits <= tx_bits - 4'd1;
        tx_cnt <= 8'(DIV - 1);
      end
    end
  end

  wire _unused = &{uio_out, uio_oe, busy, 1'b0};
endmodule
