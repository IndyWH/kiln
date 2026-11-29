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
python3 -I - <<'EOF'
# A listener of its own on a random port (QEMU 11's guestfwd works this way) must be reachable.
import socket, threading
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
port = srv.getsockname()[1]
def serve():
    c, _ = srv.accept(); c.sendall(c.recv(16)); c.close()
threading.Thread(target=serve, daemon=True).start()
try:
    s = socket.create_connection(("127.0.0.1", port), timeout=3); s.sendall(b"hi"); got = s.recv(16)
    print("OK   its own listener on a random port (%d) reachable" % port if got == b"hi" else "FAIL its own random-port listener")
except OSError as e:
    print("FAIL its own listener on a random port (%d): %s" % (port, e))
EOF
( printf 'x\n' | timeout 6 nc -l 127.0.0.1 9995 >/dev/null 2>&1 ) &
sleep 1
if printf 'y\n' | timeout 4 nc -N -w 2 127.0.0.1 9995 >/dev/null 2>&1; then echo "FAIL its own listener on 9995 was reachable"
else echo "OK   9995 refused even for its own listener"; fi
wait
