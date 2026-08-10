#!/usr/bin/env python3
"""Smoke test for the Panthera Lake Frigate image.

This is the container-side half of the smoke test. It verifies the three
layers a working Panther Lake Frigate install depends on, using the image's
own stack:

  1. OpenVINO - every expected device (CPU, GPU, NPU) is visible, and each one
     can actually run a real forward pass through the mounted YOLOv9 IR model.
  2. Tooling  - the verification helpers baked into the image
     (verify-frigate-npu / verify-frigate-gpu), vainfo (VAAPI), and the Intel
     OpenVINO benchmark_app are all present and executable.

It differs from verify-npu.py / verify-gpu.py, which prove a single device can
compile a model. This script drives a real inference on every device, so it
proves the plugin, driver, and loader are functional end to end, not just able
to build a graph.

Host-side checks (kernel drivers, /dev nodes, silicon busy counter) belong in
scripts/smoke-test-host.sh, which orchestrates this script via docker exec.

Usage inside the container (after a build that baked it in):
    verify-frigate-smoke

Or manually against a running container with card0 + renderD128 + /dev/accel:
    docker exec frigate verify-frigate-smoke

Exits 0 on success and non-zero with a clear message on the first failure.
"""

import numpy as np
import os
import shutil
import subprocess
import sys

import openvino as ov

# Path to the OpenVINO IR model mounted into the container. Override with the
# MODEL_PATH env var if you use a different model or location.
MODEL_PATH = os.environ.get("MODEL_PATH", "/openvino-model/yolov9t.xml")

# Devices that must be visible to OpenVINO in the -vaapi GPU image.
EXPECTED_DEVICES = ("CPU", "GPU", "NPU")

# Container tooling that must exist for the system to be fully usable.
EXPECTED_TOOLS = (
    "verify-frigate-npu",
    "verify-frigate-gpu",
    "vainfo",
    "benchmark_app",
)


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def check_tooling() -> None:
    """Confirm the image's verification and media tools are on PATH."""
    print("Checking tooling...")
    missing = [name for name in EXPECTED_TOOLS if shutil.which(name) is None]
    if missing:
        fail("Missing expected tool(s) on PATH: " + ", ".join(missing))
    for name in EXPECTED_TOOLS:
        print(f"  {name}: {shutil.which(name)}")


def run_inference(core, model, device: str) -> None:
    """Compile for a device and run one real forward pass through the model.

    A successful compile alone does not prove the runtime works. Running a
    pass through the static IR model exercises the plugin, the loader, and the
    driver for that device.
    """
    print(f"  compiling for {device}...")
    try:
        compiled = core.compile_model(model, device)
    except Exception as exc:  # noqa: BLE001 - surface any device failure clearly
        fail(f"Could not compile model for {device}: {exc}")

    input_name = compiled.input(0).get_any_name()
    input_shape = compiled.input(0).shape
    try:
        blob = np.ones(tuple(input_shape), dtype=np.float32)
    except Exception as exc:  # noqa: BLE001 - surface any allocation failure
        fail(f"Could not allocate input for {device}: {exc}")

    print(f"  running one inference pass on {device} ({input_name} {list(input_shape)})...")
    try:
        results = compiled([blob])
    except Exception as exc:  # noqa: BLE001 - surface any inference failure clearly
        fail(f"Inference pass failed on {device}: {exc}")

    out_shape = list(results[compiled.output(0)].shape)
    print(f"  {device} inference OK, output shape {out_shape}")


def main() -> int:
    print(f"OpenVINO: {ov.__version__}")

    core = ov.Core()
    devices = core.available_devices
    print(f"Available devices: {devices}")

    for expected in EXPECTED_DEVICES:
        if expected not in devices:
            fail(f"{expected} is not available to OpenVINO. Devices were {devices}. "
                 "Run this against the -vaapi image with card0 + renderD128 + "
                 "/dev/accel passed through.")

    print(f"Loading model: {MODEL_PATH}")
    try:
        model = core.read_model(MODEL_PATH)
    except Exception as exc:  # noqa: BLE001 - surface any load failure clearly
        fail(f"Could not load model {MODEL_PATH}: {exc}")

    print("Running a real inference pass on every device:")
    for device in devices:
        if any(device.startswith(prefix) for prefix in EXPECTED_DEVICES):
            run_inference(core, model, device)

    check_tooling()

    print("\nSUCCESS: all expected OpenVINO devices run real inference, and all "
          "verification/media tooling is present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
