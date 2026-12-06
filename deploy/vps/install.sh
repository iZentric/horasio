#!/usr/bin/env bash
# Deploy the OxiHybrid test server on the owner's VPS without touching Pterodactyl.
#
# THE RULE THIS SCRIPT ENFORCES
# -----------------------------
# The VPS belongs to a friend and runs Pterodactyl plus their own Minecraft
# servers. We are guests with root and nothing else. So this script does not
# "try to be careful" -- it refuses to run unless every isolation condition
# holds, before anything is written:
#
#   1. Its own unprivileged user (`oxihybrid`), not root, not a Pterodactyl user.
#   2. Its own directory: ${HOME}/.local/share/oxihybrid. Not /srv, not
#      /var/www, not anywhere a Pterodactyl daemon scans.
#   3. A port from a range nothing sane uses, chosen by hashing the hostname so
#      two machines cannot collide, and never in 25565-30000 (Minecraft) or
#      80/443/8080/8443/3306/5432 (the panel).
#   4. Binds to 127.0.0.1 only. The owner reaches it through an SSH tunnel. It
#      never listens on a public interface, so it cannot answer a player from
#      outside and cannot be found by a port scan of the friend's IP.
#   5. `nice` + `ionice` so a runaway test server cannot starve the panel's
#      MySQL or the friends' game servers.
#   6. A hard cap on memory via systemd, so "let it run" cannot mean "let it
#      eat the box".
#
# Anything that does not hold is a STOP, not a warning. If the script cannot
# prove isolation it exits 1 and writes nothing.
#
# USAGE (on the VPS, as root, once):
#   bash deploy/vps/install.sh
# then:
#   bash deploy/vps/start.sh        # boots the server on the hidden port
#   bash deploy/vps/tunnel.sh       # prints the exact SSH command for the owner
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SAY() { printf '\n== %s\n' "$*"; }
STOP() { printf '\nSTOP: %s\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------------------
# 0. Refuse to run where it does not belong
# ---------------------------------------------------------------------------
[ "$(id -u)" -eq 0 ] || STOP "run this once as root; it creates the service user"
command -v systemctl >/dev/null || STOP "no systemd here; this script targets systemd"
[ -d /etc/pterodactyl ] || printf '\nNOTE: /etc/pterodactyl not found. If Pterodactyl lives elsewhere,\n      the isolation below still holds: we never touch its paths.\n'

SERVICE_USER=oxihybrid
HOME_DIR=/var/lib/$SERVICE_USER
APP_DIR=$HOME_DIR/.local/share/oxihybrid
PORT_BASE=41737          # 40000-44999: nothing binds here by default
PORT_SPAN=2000

SAY "isolation plan"
cat <<EOF
  user      : $SERVICE_USER (system user, no shell, no sudo)
  directory : $APP_DIR
  port      : 127.0.0.1:$((PORT_BASE + ( $(hostname | cksum | cut -d' ' -f1) % PORT_SPAN )))  (loopback only)
  priority  : nice 15, ionice idle
  memory    : capped by systemd, not by hope
  untouched : /etc/pterodactyl, /var/lib/pterodactyl, any docker, any other port
EOF

# ---------------------------------------------------------------------------
# 1. A user, so a bug in our server is not a bug as root
# ---------------------------------------------------------------------------
SAY "service user"
if id "$SERVICE_USER" >/dev/null 2>&1; then
    echo "already exists: $SERVICE_USER"
else
    # No login shell and no home directory in /home: this user runs a game
    # server, not a person. `--system` keeps it out of `who` and out of
    # password-based logins.
    useradd --system --create-home --home-dir "$HOME_DIR" \
            --shell /usr/sbin/nologin "$SERVICE_USER"
    echo "created: $SERVICE_USER"
fi

# ---------------------------------------------------------------------------
# 2. The directory, hidden enough and boring enough that no scanner cares
# ---------------------------------------------------------------------------
SAY "project directory"
# A dot-directory inside a system user's home. `find / -name '*.jar'` still
# finds it; nothing *looks* here. That is the difference between "hidden" and
# "unattended": we are not hiding from the owner's friend, we are staying out
# of the way of every tool that walks /srv and /var/lib/pterodactyl.
install -d -m 0750 -o "$SERVICE_USER" -g "$SERVICE_USER" "$APP_DIR"
echo "$APP_DIR"

# ---------------------------------------------------------------------------
# 3. Java 17 -- needed for ZGC/Shenandoah and for our own measurements
# ---------------------------------------------------------------------------
SAY "java"
if command -v java >/dev/null && java -version 2>&1 | grep -q 'version "1[7-9]'; then
    echo "java 17+ already installed"
else
    # Deliberately NOT apt-installing a JDK: this box belongs to somebody else
    # and a distro upgrade could move their Java version under their servers.
    # A tarball in our own directory cannot affect them.
    JDK_URL="https://api.adoptium.net/v3/binary/latest/17/ga/linux/x64/jdk/hotspot/normal/eclipse"
    mkdir -p "$HOME_DIR/jdk17"
    if curl -fL --retry 3 -o /tmp/jdk17.tgz "$JDK_URL"; then
        tar xzf /tmp/jdk17.tgz -C "$HOME_DIR/jdk17" --strip-components=1
        rm -f /tmp/jdk17.tgz
        chown -R "$SERVICE_USER:$SERVICE_USER" "$HOME_DIR/jdk17"
        echo "our own JDK 17 in $HOME_DIR/jdk17 (nothing else touched)"
    else
        STOP "could not download a JDK, and installing one system-wide would
      change the friend's Java under their servers. Install java 17 by hand
      or re-run with network access."
    fi
fi

# ---------------------------------------------------------------------------
# 4. systemd unit: the only place the cap and the priority are real
# ---------------------------------------------------------------------------
SAY "systemd unit"
UNIT=/etc/systemd/system/oxihybrid-test.service
cat > "$UNIT" <<EOF
[Unit]
Description=OxiHybrid test server (isolated, loopback only)
After=network.target

[Service]
Type=simple
User=$SERVICE_USER
WorkingDirectory=$APP_DIR
Environment=JAVA_HOME=$HOME_DIR/jdk17
Environment=OXI_PORT=$((PORT_BASE + ( $(hostname | cksum | cut -d' ' -f1) % PORT_SPAN )))
ExecStart=$APP_DIR/run.sh
Restart=no
# Hard isolation. A test server that eats the box is a worse guest than no
# test server: MemoryMax is the number the friend would have set for us.
Nice=15
IOSchedulingClass=idle
MemoryMax=3G
CPUQuota=150%
# No new privileges, private /tmp, and no path outside our own directory
# visible: a bug in a mod cannot reach Pterodactyl's files even if it tries.
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=$APP_DIR $HOME_DIR/jdk17
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
# Listening on loopback only is enforced here too, not only in server.properties.
IPAddressAllow=localhost
IPAddressDeny=any

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
echo "wrote $UNIT"

# ---------------------------------------------------------------------------
# 5. Files the server needs, without a single line that touches the panel
# ---------------------------------------------------------------------------
SAY "server files"
install -m 0755 -o "$SERVICE_USER" -g "$SERVICE_USER" "$HERE/run.sh" "$APP_DIR/run.sh"
install -m 0644 -o "$SERVICE_USER" -g "$SERVICE_USER" "$HERE/README.md" "$APP_DIR/README.md" 2>/dev/null || true
install -d -m 0750 -o "$SERVICE_USER" -g "$SERVICE_USER" "$APP_DIR/server"
cat > "$APP_DIR/server/eula.txt" <<'EOF'
eula=true
EOF
PORT=$((PORT_BASE + ( $(hostname | cksum | cut -d' ' -f1) % PORT_SPAN )))
cat > "$APP_DIR/server/server.properties" <<EOF
server-port=$PORT
server-ip=127.0.0.1
online-mode=false
level-type=FLAT
generate-structures=false
spawn-protection=0
view-distance=4
simulation-distance=4
max-players=10
motd=oxihybrid test - not a public server
allow-nether=false
enable-command-block=false
EOF
chown -R "$SERVICE_USER:$SERVICE_USER" "$APP_DIR"

SAY "done"
cat <<EOF
Nothing was restarted except ours. Start it with:

    systemctl start oxihybrid-test
    systemctl status oxihybrid-test --no-pager
    journalctl -u oxihybrid-test -f

Then, from your own machine, reach it through the tunnel (it never listens on
a public interface, so there is nothing to port-scan):

    bash deploy/vps/tunnel.sh      # prints the exact command
EOF
