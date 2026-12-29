# Digital Design Starter Module Fall 2026

[Join the Notion](https://app.notion.com/team/342c1ae5-795f-81fd-a14a-0042b83bfdd2/join)

## 1. Start here

Read the [Starter Module Guide](https://app.notion.com/p/Starter-Module-Guide-405c1ae5795f80eb9c43e19241199dda) first.

## 2. Setup

Work on rhelsrv or sjsrv.

```
git clone --recurse-submodules <this repo's URL>
cd digital-design-starter-module-fall26
git checkout -b <your group ID>       # make your own branch; group ID is on the group assignment page
tcsh
source setup.csh
sj --help
```

If you cloned without `--recurse-submodules`, run `git submodule update --init --recursive`.

## 3. The arbiter

The starter module is in [`src/starter/arbiter/arbiter.sv`](src/starter/arbiter/arbiter.sv).

### Interface

| Signal           | Direction | Width            | Description                                     |
|------------------|-----------|------------------|-------------------------------------------------|
| `NUM_REQUESTERS` | parameter | —                | Number of requesters (default `8`)              |
| `clk_i`          | input     | 1                | Clock                                           |
| `rst_ni`         | input     | 1                | Synchronous, active-low reset                   |
| `req_i`          | input     | `NUM_REQUESTERS` | Request vector, one bit per requester           |
| `grant_o`        | output    | `NUM_REQUESTERS` | One-hot grant vector for the selected requester |
| `valid_o`        | output    | 1                | High when a requester has been granted access   |

### Requirements

- Use a synchronous, active-low reset (`rst_ni`).
- `grant_o` is one-hot: at most one bit high.
- `valid_o` is high when a requester is granted.
- With no requests, `grant_o` and `valid_o` are 0.
- A new requester can be granted every cycle.
- Follow the [RTL Style Guide](https://app.notion.com/p/RTL-Style-Guide-3bec1ae5795f810abdacd81a3dadbbb4).

Run `sj lint` and `sj check` before you push.

## 4. Test

The bench is [`src/starter/arbiter/tb/sanity/tb_arbiter.sv`](src/starter/arbiter/tb/sanity/tb_arbiter.sv). Replace the placeholder check with your own. The bench must print `TEST PASSED` or `TEST FAILED`.

```
sj sim arbiter          # run the bench
sj sim arbiter --gui    # run with waves, open SimVision
sj sim arbiter --view   # reopen the last run's waves
```

Runs land in `build/sim/`. `sj sim log` prints the last log.

## 5. Synthesis

You must have [signed the Synopsys EULA](https://app.notion.com/p/Eula-Access-33fc1ae5795f80aba2b1effb87433895) this academic year.

```
sj synth arbiter              # 5 ns clock
sj synth arbiter --period 10  # period in ns
```

`sj synth` prints the area and worst slack. Copy both, with the clock period, into your spec.

## 6. Push

```
git add src/starter
git commit -m "<what you changed>"
git push -u origin <your group ID>
```

Open a pull request when a lead asks for one.

