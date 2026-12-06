#!/usr/bin/env bash
# Print the command that reaches the test server. Run this ON YOUR OWN MACHINE.
#
# The server binds 127.0.0.1 on the VPS, so there is no public port and no way
# to connect "directly". That is the point: the friend's IP never grows a new
# open port, and a port scan of their box shows nothing new.
#
# A tunnel is also an access control: closing the SSH session closes the door.
set -euo pipefail
VPS="${OXI_VPS:?set OXI_VPS to user@host, e.g. user@1.2.3.4}"
PORT="${OXI_PORT:-41737}"

cat <<EOS
Reach the server from your own machine with:

    ssh -N -L 25599:127.0.0.1:$PORT $VPS

then add a server in Minecraft at:

    127.0.0.1:25599

Why 25599 and not the real port: the local end of the tunnel is on YOUR
machine, so it can be any free number. 25599 is only a suggestion.

To hand this to somebody else for a test, forward the tunnel to their machine
instead of opening a port on the VPS.

The real port on the VPS is $PORT and it is bound to 127.0.0.1 only.
EOS
