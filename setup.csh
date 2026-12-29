# Source from the repo root in tcsh: loads the tools and puts sj on PATH.
source /tools/software/cadence/setup.csh
setenv PATH "`git rev-parse --show-toplevel`:$PATH"
