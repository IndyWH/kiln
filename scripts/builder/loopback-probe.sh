#!/usr/bin/bash
# loopback-probe.sh: runs as germos in the unit. A germos server and a germos client on each cage port, with
# replies both ways; every line must say OK. Kiln docs/BUILDER.md (plan review, 29 Nov 2026, finding 1).
for port in 9997 9998 9999; do
  ( printf 'pong\n' | timeout 8 nc -l 127.0.0.1 "$port" >/tmp/got-$port 2>/dev/null ) &
  sleep 1
  reply=$(printf 'ping\n' | timeout 5 nc -N -w 3 127.0.0.1 "$port" 2>/dev/null)
  wait
  heard=$(cat /tmp/got-$port 2>/dev/null)
  if [ "$reply" = pong ] && [ "$heard" = ping ]; then echo "OK   round trip on $port"
  else echo "FAIL round trip on $port (client got [$reply], server got [$heard])"; fi
done
( printf 'x\n' | timeout 6 nc -l 127.0.0.1 9995 >/dev/null 2>&1 ) &
sleep 1
if printf 'y\n' | timeout 4 nc -N -w 2 127.0.0.1 9995 >/dev/null 2>&1; then echo "FAIL its own listener on 9995 was reachable"
else echo "OK   9995 refused even for its own listener"; fi
wait
