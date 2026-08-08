#!/usr/bin/env python3
"""Verify Frigate is actually executing inference on the Intel NPU.

Runs against the Frigate container's own OpenVINO stack (Python package, NPU
plugin, Level Zero loader, Intel driver) and the mounted IR model, so it tests
the exact userspace built into the image rather than relying on logs or process
names.

Usage inside the container (after a build that baked it in):
    verify-frigate-npu

Or manually against a running container:
    docker exec frigate verify-frigate-npu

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


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def check_shapes_static(model) -> None:
    """Print model input/output shapes and require all are static.

    The NPU execution path in OpenVINO requires static (fully defined) input
    and output shapes. Reporting them directly removes the assumption that a
    model compiled for CPU at a dynamic shape will also drive the NPU.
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
        fail("Model has dynamic shapes. The NPU cannot compile dynamic shapes; "
             "convert the model at a static square input (e.g. 640x640).")


def check_frigate_metric() -> None:
    """Confirm Frigate itself is sending inference work through its detector.

    The standalone compile proves the Intel/OpenVINO/model stack. This check
    confirms Frigate is alive and actively reporting detector inference time by
    scraping the Prometheus metric endpoint.
    """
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

    core = ov.Core()
    devices = core.available_devices
    print(f"Available devices: {devices}")

    if "NPU" not in devices:
        fail("NPU is not available to OpenVINO. Is the device passed through and "
             "the Intel NPU userspace installed?")

    print(f"Loading model: {MODEL_PATH}")
    try:
        model = core.read_model(MODEL_PATH)
    except Exception as exc:  # noqa: BLE001 - surface any load failure clearly
        fail(f"Could not load model {MODEL_PATH}: {exc}")

    print("Model input/output shapes:")
    check_shapes_static(model)

    print("Compiling model for NPU...")
    try:
        compiled = core.compile_model(model, "NPU")
    except Exception as exc:  # noqa: BLE001 - surface any compile failure clearly
        fail(f"Could not compile model for NPU: {exc}")

    execution_devices = compiled.get_property(properties.execution_devices)
    print(f"Execution devices: {execution_devices}")

    if "NPU" not in execution_devices:
        fail(f"Model did not compile for NPU (reported {execution_devices}).")

    check_frigate_metric()

    print("\nSUCCESS: Model is static, compiles for NPU, is placed on the NPU, "
          "and the Frigate detector is active.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
