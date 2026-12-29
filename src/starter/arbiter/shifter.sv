/**********************************************
* Module Name         : shifter
* Authors             : Hansen Cao
* Discord Usernames   : handschin
* Creation Date       : 11/23/2026
* Description         : Rotating shifter to rotate the priority.
**********************************************/
module shifter #(
    parameter int NUM_REQUESTERS = 8,
    parameter int PTR_WIDTH      = $clog2(NUM_REQUESTERS)
)(
    input  logic [PTR_WIDTH-1:0]      ptr_i,
    input  logic [NUM_REQUESTERS-1:0] req_i,
    output logic [NUM_REQUESTERS-1:0] req_o,
    output logic [PTR_WIDTH-1:0]      next_ptr_o
);

    always_comb begin
        next_ptr_o = ptr_i + 1;

        for (int i = 0; i < NUM_REQUESTERS; i++) begin
            req_o[i] = req_i[(i + next_ptr_o) % NUM_REQUESTERS];
        end
    end

endmodule
