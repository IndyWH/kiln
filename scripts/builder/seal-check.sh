#!/usr/bin/bash
# seal-check.sh: runs as germos in the unit. Prints the marks the disk guard's builder exemption requires
# (guard/kiln_guard.py in_builder_unit): the cgroup line, NoNewPrivs, CapBnd, and whether /dev/disk exists.
grep '^0::' /proc/self/cgroup
grep -E '^(NoNewPrivs|CapBnd):' /proc/self/status
if [ -e /dev/disk ]; then echo "disk folder: present"; else echo "disk folder: absent"; fi
