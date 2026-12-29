/**********************************************
* Module Name         : tb_@NAME@
* Authors             : @AUTHOR@
* Discord Usernames   :
* Creation Date       : @DATE@
* Description         : TODO
**********************************************/
module tb_@NAME@;

    localparam realtime CLK_PERIOD = 10ns;
    localparam int RST_CYCLES = 5;

    logic clk_tb;
    logic rst_n_tb;

    int errors = 0;

    @NAME@ dut (
        .clk_i  (clk_tb),
        .rst_ni (rst_n_tb)
    );

    always begin
        clk_tb <= 0;
        #(CLK_PERIOD/2);
        clk_tb <= 1;
        #(CLK_PERIOD/2);
    end

    initial begin
        rst_n_tb <= 0;
        repeat (RST_CYCLES) begin
            @(posedge clk_tb);
        end
        rst_n_tb <= 1;
        @(posedge clk_tb);

        // Replace with checks whose expected values come from the specification.
        errors++;
        $error("no checks written yet");

        if (errors == 0) begin
            $display("TEST PASSED: 0 error(s)");
        end else begin
            $display("TEST FAILED: %0d error(s)", errors);
        end
        $finish;
    end

endmodule
