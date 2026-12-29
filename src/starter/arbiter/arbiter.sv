/**********************************************
* Module Name         : arbiter
* Authors             : Hansen, Siva, Jesse
* Discord Usernames   : handschin
* Creation Date       : 11/19/2026
* Description         : 8-requester round-robin arbiter that allows every
request to be granted in order with priority (initial priority: highest =
LSB → lowest = MSB) to ensure fairness. After each grant, the request after
the one just granted will have the highest priority, and this continues in
a circular loop that wraps around.
**********************************************/
module arbiter #(
    parameter int NUM_REQUESTERS = 8
)(
    input  logic                      clk_i,
    input  logic                      rst_ni,
    input  logic [NUM_REQUESTERS-1:0] req_i,

    output logic [NUM_REQUESTERS-1:0] grant_o,
    output logic                      valid_o
);

    // Implement your arbitration logic here. Follow the requirements in the readme.
    localparam int PTR_WIDTH = $clog2(NUM_REQUESTERS);

    logic [PTR_WIDTH-1:0]      r_ptr;
    logic [PTR_WIDTH-1:0]      w_next_ptr;
    logic                      r_demux_in;
    logic [NUM_REQUESTERS-1:0] r_priority_req;

    // Instantiate the demux module
    demux #(
        .NUM_REQUESTERS (NUM_REQUESTERS),
        .PTR_WIDTH      (PTR_WIDTH)
    ) demux (
        .data_i (r_demux_in),
        .sel_i  (r_ptr),
        .data_o (grant_o)
    );

    // Instantiate the shifter module
    shifter #(
        .NUM_REQUESTERS (NUM_REQUESTERS),
        .PTR_WIDTH      (PTR_WIDTH)
    ) shifter (
        .ptr_i      (r_ptr),
        .req_i      (req_i),
        .req_o      (r_priority_req),
        .next_ptr_o (w_next_ptr)
    );

    // Simple Priority Arbiter
    assign valid_o = r_demux_in;

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) begin
            r_ptr <= NUM_REQUESTERS - 1;
            r_demux_in <= 0;
        end else begin
            for (int i = 0; i < NUM_REQUESTERS; i++) begin
                if (r_priority_req[i]) begin
                    r_ptr <= w_next_ptr + i;
                    r_demux_in <= 1;
                    break;
                end else if (i == NUM_REQUESTERS - 1) begin
                    r_demux_in <= 0;
                end
            end
        end
    end

endmodule
