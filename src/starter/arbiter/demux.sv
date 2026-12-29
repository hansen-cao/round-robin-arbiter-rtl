/**********************************************
* Module Name         : demux
* Authors             : Hansen Cao
* Discord Usernames   : handschin
* Creation Date       : 11/23/2026
* Description         : A 1 to 8 demux where the output is grant_o.
**********************************************/
module demux #(
    parameter int NUM_REQUESTERS = 8,
    parameter int PTR_WIDTH      = $clog2(NUM_REQUESTERS)
)(
    input  logic                      data_i,
    input  logic [PTR_WIDTH-1:0]      sel_i,
    output logic [NUM_REQUESTERS-1:0] data_o
);

    always_comb begin
        data_o = 0;
        data_o[sel_i] = data_i;
    end

endmodule
