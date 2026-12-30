# What we learnt from The Ur Project (30 Dec 2026)

https://ur.foo-projects.org: a Linux distribution (Sandcastle) built from scratch by one experienced person, with AI agents that may propose but
never approve. Two researchers read its pages through a summarising tool; no source code was read and nothing was run.

**Where Kiln or GermOS already does as well or better:** undoing a change (whole-system snapshots against files only), checking installed files,
the independent witness, walled agents. **Stay on CachyOS:** Ur has no real NVIDIA driver, one maintainer, and is public only since October.

## Found because of it, and fixed

- The sentry's known-holes check repeated the same line for six weeks. Its source, security.archlinux.org, published 2 advisories in the last 12
  months. The sentry now says so, and warns when the last full update is over 7 days old.
- `kiln-sentry accept` cleared the whole list, also what came after the operator had looked. It now takes names.

## Worth taking, best first

1. **Build files outside the snapshots, and a free-space floor** (Ur: keeps failed builds 7 days, sweeps hourly, deletes the oldest early below 50 GB).
   For project windows: a build folder on a subvolume of its own, then delete the oldest, then pause. See hardware.md, last section.
2. **Say when a report is old.** The session start prints the watcher's and sentry's last reports with no age: a stopped timer would look like "all
   well". Goes into kiln_rules.py, installed by the owner's hand.
3. **After an update, say what still runs old code**, and list waiting `.pacnew` files. In kiln-watch.
4. **Planted faults for Kiln's own guards:** break one rule at a time in a copy; a test must fail. GermOS does this, Kiln does not.
5. **Tie a review to exact bytes:** the sha256 of what was read in the verdict, checked again before installing.
6. **Try a new kernel once:** LTS stays the default until the new kernel has reached the desktop. Touches the boot menu: reviewer and a real test.

## Not to copy

A human approving everything (Kiln v1 tried it), signing ceremonies and a rebuild farm (we publish no packages), compiling everything ourselves:
Ur's best gains (bash 46%, python 38%) are against plain -O2 and measured on the training job itself.
