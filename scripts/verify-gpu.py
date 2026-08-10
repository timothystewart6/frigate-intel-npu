#!/usr/bin/env python3
"""Verify Frigate can execute OpenVINO inference on the Intel GPU.

This complements verify-npu.py for the Panther Lake (Xe) iGPU. It only passes
in the -vaapi image, which carries the modern kobuk GPU compute runtime
(libze-intel-gpu1 / IGC 2.36.5) and runs with card0 passed through. On the base
NPU image (old GitHub-deb GPU runtime, no card0) it correctly fails.

Runs against the Frigate container's own OpenVINO stack (Python package, GPU
plugin, Level Zero loader, Intel driver) and the mounted IR model, so it tests
the exact userspace built into the image rather than relying on logs or process
names.

Usage inside the container (after a build that baked it in):
    verify-frigate-gpu

Or manually against a running container with card0 + renderD128 passed through:
    docker exec frigate verify-frigate-gpu

Prerequisite: the container must expose /dev/dri/card0 and /dev/dri/renderD128
(OpenVINO GPU compute needs card0 + renderD128; VAAPI decode needs only
renderD128).

Exits 0 on success and non-zero with a clear message on the first failure.
"""

import os
import sys
import urllib.request

import openvino as ov
from openvino import properties

# Path to the OpenVINO IR model mounted into the container. Override with the
# MODEL_PATH env var if you use a different model or location.
MODEL_PATH = os.environ.get("MODEL_PATH", "/openvino-model/yolov9t.xml")

# Frigate exposes Prometheus metrics at /api/metrics. The detector inference
# time gauge is frigate_detector_inference_speed_seconds{name="<detector>"}.
FRIGATE_METRICS_URL = os.environ.get("FRIGATE_METRICS_URL", "http://127.0.0.1:5000/api/metrics")

# OpenVINO device name for the Intel integrated GPU.
DEVICE = "GPU"


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def check_shapes_static(model) -> None:
    """Print model input/output shapes and require all are static.

    The Intel execution path in OpenVINO (like the NPU) requires static (fully
    defined) input and output shapes, so report them rather than assuming a CPU
    model will also drive the GPU.
    """
    for name, pshape in model.inputs:
        shape = pshape.partial_shape
        print(f"  input  '{name}': {shape} (static={shape.is_static})")
    for name, pshape in model.outputs:
        shape = pshape.partial_shape
        print(f"  output '{name}': {shape} (static={shape.is_static})")

    all_static = all(
        p.partial_shape.is_static for p in list(model.inputs) + list(model.outputs)
    )
    if not all_static:
        fail("Model has dynamic shapes. Compile the model at a static square "
             "input (e.g. 640x640) for Intel GPU detection.")


def check_dri_nodes() -> None:
    """Confirm the GPU device nodes are present in the container.

    OpenVINO GPU compute (Level Zero/OpenCL) needs card0 (DRM master/control)
    plus renderD128. VAAPI media decode needs only renderD128, so a container
    that runs fine for decode can still be missing card0 and fail here.
    """
    missing = [p for p in ("/dev/dri/card0", "/dev/dri/renderD128") if not os.path.exists(p)]
    if missing:
        fail("Missing GPU device node(s) in container: "
             + ", ".join(missing)
             + ". Pass /dev/dri/card0 and /dev/dri/renderD128 to the container.")


def check_frigate_metric() -> None:
    """Confirm Frigate itself is sending inference work through its detector."""
    print("Checking Frigate detector inference metric...")
    try:
        with urllib.request.urlopen(FRIGATE_METRICS_URL, timeout=10) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001 - surface any fetch failure clearly
        fail(f"Could not reach Frigate metrics at {FRIGATE_METRICS_URL}: {exc}")

    if "frigate_detector_inference_speed_seconds{" not in body:
        fail("Frigate detector inference metric not found in /api/metrics. "
             "Is the openvino detector actually running?")
    print("Frigate detector inference metric is active.")


def main() -> int:
    print(f"OpenVINO: {ov.__version__}")

    check_dri_nodes()

    core = ov.Core()
    devices = core.available_devices
    print(f"Available devices: {devices}")

    if DEVICE not in devices:
        fail(f"{DEVICE} is not available to OpenVINO. Is the GPU runtime modern "
             "(use the -vaapi image) and /dev/dri/card0 passed through?")

    print(f"Loading model: {MODEL_PATH}")
    try:
        model = core.read_model(MODEL_PATH)
    except Exception as exc:  # noqa: BLE001 - surface any load failure clearly
        fail(f"Could not load model {MODEL_PATH}: {exc}")

    print("Model input/output shapes:")
    check_shapes_static(model)

    print(f"Compiling model for {DEVICE}...")
    try:
        compiled = core.compile_model(model, DEVICE)
    except Exception as exc:  # noqa: BLE001 - surface any compile failure clearly
        fail(f"Could not compile model for {DEVICE}: {exc}")

    execution_devices = compiled.get_property(properties.execution_devices)
    print(f"Execution devices: {execution_devices}")

    if DEVICE not in execution_devices:
        fail(f"Model did not compile for {DEVICE} (reported {execution_devices}).")

    check_frigate_metric()

    print(f"\nSUCCESS: Model is static, compiles for {DEVICE}, is placed on the "
          f"{DEVICE}, and the Frigate detector is active.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
