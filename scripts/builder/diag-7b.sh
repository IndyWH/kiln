#!/usr/bin/bash
# diag-7b.sh LABEL: runs as germos in the unit. GermOS's stage 7 network gate (test-7b.sh) on the builder's copy,
# for the operator's A/B diagnosis of the red network tests (29 Nov 2026). Prints the gate's last lines.
label=${1:-run}
cd /home/germos/germos || exit 3
mkdir -p stage7/out
timeout 1200 ./stage7/test-7b.sh > "stage7/out/diag-7b-$label.log" 2>&1
echo "exit $?"
tail -8 "stage7/out/diag-7b-$label.log"
