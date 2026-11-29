#!/usr/bin/bash
# in-unit.sh MODE COMMAND...   The one way anything runs as the GermOS builder (Kiln docs/BUILDER.md).
# MODE: pipe (stdin/stdout/stderr passed through; the normal case) or pty (an interactive terminal).
# Starts COMMAND as germos in a transient system unit named kiln-builder: no root (NoNewPrivileges, no
# capabilities, no setuid), no polkit (00-kiln-builder.rules), no home but its own, read-only system, no devices
# (no GPU, KVM, serial or disks), no LAN, broadcast, multicast or IPv6 (internet over IPv4 and localhost only;
# loopback further limited by loopback.nft), its own /tmp, /dev/shm and IPC, limits, and everything it starts
# dies with the unit. The owner's model-only token (/etc/kiln/builder-token) is handed in by systemd.
# KILN_UNIT_NNP=no is only for the fence test's second pass (it drops NoNewPrivileges and PrivateDevices).
set -euo pipefail
mode=${1:?pipe or pty}; shift
case $mode in pipe) io=--pipe ;; pty) io=--pty ;; *) echo "mode: pipe or pty"; exit 64 ;; esac
props=(
  -p ProtectSystem=strict -p ProtectHome=tmpfs -p BindPaths=/home/germos
  -p ReadOnlyPaths=/srv/germos -p ReadWritePaths=/var/log/kiln/builders/germos.log
  -p InaccessiblePaths=/var/log/kiln/changes.log -p InaccessiblePaths=/var/log/kiln/pending
  -p PrivateTmp=yes -p PrivateIPC=yes -p TemporaryFileSystem=/dev/shm
  -p ProtectProc=invisible -p ProtectKernelTunables=yes -p ProtectKernelModules=yes -p ProtectKernelLogs=yes
  -p ProtectControlGroups=yes -p ProtectClock=yes -p ProtectHostname=yes -p RestrictSUIDSGID=yes
  -p CapabilityBoundingSet= -p RestrictNamespaces=yes -p LockPersonality=yes -p RestrictRealtime=yes
  -p SystemCallArchitectures=native -p "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK"
  -p "IPAddressDeny=0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 169.254.0.0/16 172.16.0.0/12 192.168.0.0/16 224.0.0.0/4 240.0.0.0/4 255.255.255.255/32 ::/0"
  -p IPAddressAllow=localhost
  -p RuntimeMaxSec=6h -p MemoryMax=48G -p TasksMax=4096 -p CPUWeight=50 -p KillMode=control-group
  -p WorkingDirectory=/home/germos
)
# The owner's token: systemd reads it and hands it to the unit; the operator never touches the file.
props+=(-p LoadCredential=claude-token:/etc/kiln/builder-token)
if [ "${KILN_UNIT_NNP:-yes}" = yes ]; then
  props+=(-p NoNewPrivileges=yes -p PrivateDevices=yes)
fi
# Every run lives in kilnbuilder.slice; the loopback rule names that slice, so it must exist when the rule loads.
sudo systemctl start kilnbuilder.slice
case "${KILN_UNIT_NFT:-yes}" in
  yes) sudo nft -f /usr/local/lib/kiln-builder/loopback.nft ;;
  keep) ;;  # diagnosis only: whatever the operator loaded stays; the next normal run loads the rule again
  off) sudo nft delete table inet kiln_builder 2>/dev/null || true ;;  # diagnosis only
  *) echo "KILN_UNIT_NFT: yes, keep or off"; exit 64 ;;
esac
exec sudo systemd-run --unit=kiln-builder --slice=kilnbuilder.slice --uid=germos --gid=germos --wait --collect --quiet \
  --expand-environment=no "$io" "${props[@]}" \
  /usr/bin/env -i HOME=/home/germos USER=germos LOGNAME=germos SHELL=/usr/bin/bash LANG=C.UTF-8 \
  PATH=/usr/local/lib/kiln-builder/bin:/usr/bin TERM="${TERM:-dumb}" DISABLE_AUTOUPDATER=1 KILN_BUILDER=1 \
  ENABLE_CLAUDEAI_MCP_SERVERS=false CREDENTIALS_DIRECTORY=/run/credentials/kiln-builder.service \
  BASH_DEFAULT_TIMEOUT_MS=10800000 BASH_MAX_TIMEOUT_MS=10800000 \
  "$@"
