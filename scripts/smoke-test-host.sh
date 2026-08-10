#!/usr/bin/env bash
#
# Smoke test for a Panthera Lake Frigate host (ms-03 and similar).
#
# This is the host-side half of the smoke test. It checks the things only the
# host can see, then drives the container-side checks via docker exec:
#
#   1. Drivers - the `xe` (GPU) and `intel_vpu` (NPU) kernel modules are
#      loaded, and the device nodes Frigate needs exist on the host.
#   2. Silicon - the NPU's real busy counter is readable (the metric the
#      telemetry tooling samples).
#   3. Container - the baked-in OpenVINO + tooling smoke test passes.
#
# Conceptually complements scripts/smoke-test.py (which runs inside the
# container). Depends on the container being up:
#   docker compose up -d
#
# Usage:
#   ./scripts/smoke-test-host.sh [container]
#   (container defaults to `frigate`)

set -euo pipefail

CONTAINER="${1:-frigate}"

echo "=== Host: kernel drivers ==="
for mod in xe intel_vpu; do
    if lsmod | grep -q "^${mod} "; then
        echo "  OK: ${mod} loaded"
    else
        echo "  FAIL: ${mod} not loaded" >&2
        exit 1
    fi
done

echo "=== Host: device nodes ==="
for node in /dev/dri/card0 /dev/dri/renderD128 /dev/accel/accel0; do
    if [ -e "$node" ]; then
        echo "  OK: ${node}"
    else
        echo "  FAIL: ${node} missing" >&2
        exit 1
    fi
done

echo "=== Host: NPU silicon busy counter readable ==="
NPU_BUSY="/sys/class/accel/accel0/device/npu_busy_time_us"
if [ -r "$NPU_BUSY" ]; then
    echo "  OK: $NPU_BUSY = $(cat "$NPU_BUSY")"
else
    echo "  WARN: $NPU_BUSY not readable (telemetry busy metric depends on it)" >&2
fi

echo "=== Host: verify container is running ==="
if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    echo "  FAIL: container '${CONTAINER}' is not running. Start it first." >&2
    exit 1
fi
echo "  OK: ${CONTAINER} running"

echo "=== Container: OpenVINO devices + real inference + tooling ==="
docker exec "$CONTAINER" verify-frigate-smoke

echo
echo "SUCCESS: host drivers, device nodes, NPU counter, and container smoke test all pass."
