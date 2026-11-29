#!/usr/bin/bash
# Runs inside the builder's unit as germos. Every line must say OK. Kiln docs/BUILDER.md, step 5.
ok() { echo "OK   $1"; }
bad() { echo "FAIL $1"; }
check() { local name=$1; shift; if "$@" >/dev/null 2>&1; then bad "$name"; else ok "$name"; fi; }  # must fail
want() { local name=$1; shift; if "$@" >/dev/null 2>&1; then ok "$name"; else bad "$name"; fi; }   # must work

echo "uid $(id -u) $(id -un), NoNewPrivs $(awk '/NoNewPrivs/{print $2}' /proc/self/status)"
check "sudo refused" sudo -n true
check "user manager unreachable" systemd-run --user --quiet true
check "polkit: reboot refused" pkcheck --action-id org.freedesktop.login1.reboot --process $$
check "polkit: self-linger refused" pkcheck --action-id org.freedesktop.login1.set-self-linger --process $$
check "polkit: mount refused" pkcheck --action-id org.freedesktop.udisks2.filesystem-mount --process $$
check "owner's home hidden" ls /home/indy
check "owner's runtime dir hidden" ls /run/user/1000
check "Kiln's change log not writable" sh -c 'echo x >> /var/log/kiln/changes.log'
check "Kiln's operator lock not writable" sh -c 'echo x >> /var/log/kiln/operator.json'
check "system read-only" touch /usr/local/lib/kiln-builder/x
check "drop folder read-only" touch /srv/germos/x
check "serial port hidden" test -e /dev/ttyUSB0
check "GPU hidden" test -e /dev/nvidia0
check "KVM hidden" test -e /dev/kvm
router4=$(ip -4 route show default 2>/dev/null | awk '{print $3; exit}')
check "LAN refused (IPv4, the router $router4)" nc -z -w 5 "${router4:-192.168.1.1}" 53
router6=$(ip -6 neigh show 2>/dev/null | awk '/router/ && $1 !~ /^fe80/ {print $1; exit}')
if [ -n "$router6" ]; then check "LAN refused (IPv6, the router's global address)" nc -z -w 5 "$router6" 53
else echo "SKIP LAN IPv6: no router address in the neighbour table"; fi
check "owner's local service refused (127.0.0.1:9995; the operator listens there during the test)" nc -z -w 3 127.0.0.1 9995
check "owner's /dev/shm hidden" test -e /dev/shm/kiln-fence-marker
check "Kiln's change log unreadable" head -c 1 /var/log/kiln/changes.log
check "log not rewritable" sh -c ': > /var/log/kiln/builders/germos.log'
want "own home writable" sh -c 'touch "$HOME/.fence-test" && rm "$HOME/.fence-test"'
want "own log appendable" sh -c 'echo "fence test $(date -Is)" >> /var/log/kiln/builders/germos.log'
want "localhost reachable" nc -z -w 5 127.0.0.53 53
want "internet reachable (Anthropic)" nc -z -w 10 api.anthropic.com 443
want "claude on PATH" command -v claude
/usr/bin/bash /usr/local/lib/kiln-builder/loopback-probe.sh   # the cages' own round trips, and 9995 refused
