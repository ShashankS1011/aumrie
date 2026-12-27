#!/usr/bin/env bash
# aumrie -> MQTT -> Home Assistant, end to end on one machine, with no model and
# no camera: a canned snapshot, a hand-written event log, Eclipse Mosquitto and a
# throwaway Home Assistant container. Needs Docker and `pip install -e ".[mqtt]"`.
#   bash examples/mqtt-home-assistant/run.sh          # from the repository root
# Ports: HA_PORT (default 18123) and MQTT_PORT (default 1883). Leaves Home
# Assistant running on http://127.0.0.1:$HA_PORT so you can look at the
# entities; `docker rm -f aumrie-mqtt aumrie-ha` cleans up.
# Both images are pinned by tag and digest so a green run is reproducible.
# Update a tag and its digest together, and only after this script passes with
# the new pair. HA_IMAGE and MQTT_IMAGE override the pins.
# The script fails unless the door event arrives while the publisher runs and
# every aumrie entity becomes unavailable after the publisher stops.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"
AUMRIE="${AUMRIE:-aumrie}"
HA_IMAGE="${HA_IMAGE:-ghcr.io/home-assistant/home-assistant:2026.12.3@sha256:fa89e5dd48140095bf5294949a4c8fdf5fd1bcf25bd2ef5b94638a68a140bbae}"
MQTT_IMAGE="${MQTT_IMAGE:-eclipse-mosquitto:2.1.4@sha256:fa12172a051310efe5bcb7a6a11b77bd5faacb82cbacd7742aa758bf024fd8e4}"
HA_PORT="${HA_PORT:-18123}"
MQTT_PORT="${MQTT_PORT:-1883}"
HA="http://127.0.0.1:$HA_PORT"

docker network create aumrie-net >/dev/null 2>&1 || true
docker run -d --rm --name aumrie-mqtt --network aumrie-net -p "$MQTT_PORT:1883" \
  "$MQTT_IMAGE" mosquitto -c /mosquitto-no-auth.conf >/dev/null
mkdir -p "$WORK/ha"
docker run -d --rm --name aumrie-ha --network aumrie-net -p "$HA_PORT:8123" \
  -v "$WORK/ha:/config" "$HA_IMAGE" >/dev/null
echo "waiting for Home Assistant..."
until curl -sf "$HA/api/onboarding" >/dev/null; do sleep 2; done
docker exec aumrie-ha python -c "import homeassistant.const as c; print('Home Assistant', c.__version__)"

cd "$WORK"
python3 -I "$HERE/ha_check.py" setup "$HA" aumrie-mqtt 1883

# a baseline inventory from the canned snapshot reply, and an empty event log
"$AUMRIE" snapshot "$HERE/../../data/samples/fridge-open-door.jpg" --fake --out snap
: > events.jsonl

# publish the inventory, then follow the event log
"$AUMRIE" mqtt --snapshot snap/fridge-open-door.snapshot.json --events events.jsonl \
  --port "$MQTT_PORT" --follow --interval 0.5 &
PUB=$!
trap 'kill $PUB 2>/dev/null || true' EXIT
sleep 5

# three door interactions arrive (take 2 eggs, put a new milk, take orange juice)
head -3 "$HERE/../../tests/fixtures/events.jsonl" >> events.jsonl
sleep 5
python3 -I "$HERE/ha_check.py" states "$HA" > states-available.json
cat states-available.json
python3 -I "$HERE/assert_states.py" available states-available.json

# stopping the publisher should trip its last will, so Home Assistant marks
# every aumrie entity unavailable instead of leaving stale values behind
kill "$PUB" 2>/dev/null || true
wait "$PUB" 2>/dev/null || true
trap - EXIT
for _ in $(seq 1 30); do
  python3 -I "$HERE/ha_check.py" states "$HA" > states-unavailable.json
  if python3 -I "$HERE/assert_states.py" unavailable states-unavailable.json; then
    cat states-unavailable.json
    echo "Home Assistant MQTT check passed."
    exit 0
  fi
  sleep 2
done
cat states-unavailable.json
echo "aumrie entities did not become unavailable after the publisher stopped" >&2
exit 1
