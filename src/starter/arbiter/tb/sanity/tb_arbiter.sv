/**********************************************
* Module Name         : tb_arbiter
* Authors             : Hansen, Siva, Jesse
* Discord Usernames   : handschin
* Creation Date       : 11/19/2026
* Description         : Sanity bench for the arbiter. Drives a clock and reset,
*                       and ends with TEST PASSED or TEST FAILED, which is the
*                       line `sj sim arbiter` reads. Write your checks below.
**********************************************/
module tb_arbiter;

    timeunit 1ns;
    timeprecision 100ps;

    localparam int NUM_REQUESTERS = 8;

    logic                      clk;
    logic                      rst_n;
    logic [NUM_REQUESTERS-1:0] req;
    logic [NUM_REQUESTERS-1:0] grant;
    logic                      valid;

    int errors;

    arbiter #(
        .NUM_REQUESTERS(NUM_REQUESTERS)
    ) dut (
        .clk_i   (clk),
        .rst_ni  (rst_n),
        .req_i   (req),
        .grant_o (grant),
        .valid_o (valid)
    );

    task automatic check_output (
        logic [NUM_REQUESTERS-1:0] expected_grant,
        logic                      expected_valid,
        string                     test_name
    );

        begin
            #1ns;

            if (grant !== expected_grant || valid !== expected_valid) begin
                $display("ERROR: %s | expected grant = %b, valid = %b | received grant = %b, valid = %b",
                test_name, expected_grant, expected_valid, grant, valid);

                errors++;
            end else begin
                $display("PASSED: %s", test_name);
            end
        end
    endtask

    initial begin
        clk = 1'b0;
        forever begin
            #5 clk = ~clk;
        end
    end

    initial begin
        errors = 0;
        req    = '0;
        rst_n  = 1'b0;
        repeat (4) begin
            @(posedge clk);
        end

        @(negedge clk);
        rst_n = 1'b1;

        @(posedge clk);

        // Basic round robin arbiter test to test if grant functions properly
        @(negedge clk);
        req = 8'b0010_0010;

        @(posedge clk);
        check_output(8'b0000_0010, 1'b1, "generic req generates grant");

        // Reset test to reset all signals, including the pointer
        req    = '0;
        rst_n  = 1'b0;
        repeat (4) begin
            @(posedge clk);
        end
        check_output(8'b0000_0000, 1'b0, "reset resets grant and valid to 0");

        @(negedge clk);
        rst_n = 1'b1;

        // Another basic round robin arbiter test to see if pointer was correclty reset
        @(negedge clk);
        req = 8'b0000_0110;

        @(posedge clk);
        check_output(8'b0000_0010, 1'b1, "reset restores initial pointer priority");

        // Test that all 8 grant vectors can be achieved
        for (int i = 0; i < NUM_REQUESTERS; i++) begin
            @(negedge clk);
            req = 8'b0000_0001 << i;

            @(posedge clk);
            check_output(req, 1'b1, $sformatf("individual requester test %d", i));
        end

        // Test back to back grants
        @(negedge clk);
        req = 8'b0000_0011;
        
        for (int i = 0; i < 2; i++) begin
            @(posedge clk);
            check_output(8'b0000_0001 << i, 1'b1, $sformatf("back to back grant %d", i));
        end

        // Test if pointer wraps around from index 7 to index 0
        @(negedge clk);
        req = 8'b1000_0000;

        @(posedge clk);
        check_output(8'b1000_0000, 1'b1, "grant index 7, so pointer should wrap around to 0");

        @(negedge clk);
        req = 8'b1000_0001;

        @(posedge clk);
        check_output(8'b0000_0001, 1'b1, "grant index 0");

        // Check if priority is preserved after idling
        @(negedge clk);
        req = 8'b0000_0100;

        @(posedge clk);
        check_output(8'b0000_0100, 1'b1, "priority set to index 3");

        // Idle test where request is not driven
        @(negedge clk);
        req = 8'b0000_0000;

        @(posedge clk);
        check_output(8'b0000_0000, 1'b0, "idle produces no grant");

        @(negedge clk);
        req = 8'b0000_1001;

        @(posedge clk);
        check_output(8'b0000_1000, 1'b1, "priority is preserved after idling");

        // Persistent requester to test when a requester keeps its request asserted across multiple clock cycles
        @(negedge clk);
        req = 8'b0000_0011;

        for (int i = 0; i < 4; i++) begin
            @(posedge clk);
            if (i % 2 == 0) begin
                check_output(8'b0000_0001, 1'b1, $sformatf("persistent request %d grants index 0", i));
            end else begin
                check_output(8'b0000_0010, 1'b1, $sformatf("persistent request %d grants index 1", i));
            end
        end

        if (errors == 0) begin
            $display("TEST PASSED");
        end else begin
            $display("TEST FAILED: %0d error(s)", errors);
        end
        $finish;
    end

endmodule
