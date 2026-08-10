# Frigate 0.17.2 on Intel Panther Lake

Run Frigate 0.17.2 with Intel NPU object detection, Intel GPU inference, and VAAPI hardware video decode on Panther Lake / Intel Core Ultra Series 3.

Validated on a MINISFORUM MS-03-S386H with an Intel Core Ultra 9 386H and Intel NPU50xx.

> This is a compatibility build of Frigate 0.17.2. It does **not** add a new detector to Frigate and it does **not** modify Frigate's OpenVINO detector implementation.

---

## Why this repo exists

Frigate 0.17.2 already supports Intel NPUs.

Its OpenVINO detector accepts:

```yaml
detectors:
  openvino:
    type: openvino
    device: NPU
```

Frigate's own documentation also recommends using the NPU for object detection on systems that have both an Intel NPU and GPU.

The problem on Panther Lake is not Frigate's detector code.

The problem is the Intel software stack bundled inside the Frigate 0.17.2 container.

Frigate 0.17.2 ships with:

| Component | Frigate 0.17.2 |
| --- | --- |
| OpenVINO | 2025.3 |
| Intel NPU userspace | linux-npu-driver 1.17.0 |
| Level Zero | 1.21.9 |

Intel added Panther Lake / NPU50xx support later.

That creates an important distinction:

```text
Frigate supports Intel NPU detection:        YES
Frigate 0.17.2's bundled runtime supports
this Panther Lake NPU50xx generation:        NO
```

On a working Panther Lake host, Linux can expose the NPU as:

```text
/dev/accel/accel0
```

while OpenVINO inside the stock Frigate 0.17.2 image still cannot use it.

This repo rebuilds the same Frigate 0.17.2 source with a newer Intel userspace stack so Frigate's existing:

```yaml
device: NPU
```

support can actually drive Panther Lake.

That is the main reason this project exists.

---

## The stack

There are two halves to making the NPU work in a container.

```text
HOST
Linux kernel
intel_vpu kernel driver
NPU50xx firmware
/dev/accel/accel0
        |
        v
CONTAINER
Level Zero loader
Intel NPU userspace/compiler
OpenVINO NPU plugin
        |
        v
FRIGATE
OpenVINO detector
device: NPU
```

Frigate already had the bottom layer.

The host was eventually working too.

The missing piece was a Panther Lake-compatible Intel userspace stack inside the container.

---

## What this repo changes

Frigate itself is unchanged.

This repo rebuilds Frigate 0.17.2 on Ubuntu 24.04 and updates the Intel/OpenVINO pieces needed by the Panther Lake hardware tested here.

| Component | This build |
| --- | --- |
| Base OS | Ubuntu 24.04 |
| Python | 3.11 |
| OpenVINO | 2026.2.1 |
| Level Zero | 1.28.x |
| Intel NPU userspace/compiler | 1.35.0 |
| Intel media driver | modern Panther Lake-capable build |
| Intel GPU compute runtime | modern Panther Lake-capable build |

The NPU firmware is **not** installed inside the container.

The host kernel owns the device and loads the NPU firmware. The container receives the device node and supplies the userspace runtime, compiler, and OpenVINO stack.

---

## Upstream status

Use the official Frigate image when it supports your hardware.

This repo exists to bridge the gap between:

- Frigate 0.17.2 having Intel NPU support at the application level
- the Frigate 0.17.2 container shipping Intel dependencies from before Panther Lake support

A future Frigate release with a sufficiently new Intel NPU stack should remove the need for this compatibility build.

The same applies to the GPU/media fixes in this repo. They are here because the Intel packages inherited by Frigate 0.17.2 were not sufficient for the Panther Lake iGPU tested here.

---

## Scope

This is a rebuild, not a fork.

It does not change Frigate's OpenVINO detector implementation.

The build process:

1. clones Frigate v0.17.2
2. verifies the exact pinned commit
3. overlays the patched Docker build tree from this repository
4. builds Frigate against Ubuntu 24.04
5. installs the newer Intel NPU/OpenVINO stack
6. builds a derived Panther Lake GPU/media image
7. bakes in verification helpers for NPU and GPU

The build is currently intended for:

```text
linux/amd64
```

ARM64 is not validated by this project.

---

## Tested system

This is the environment actually used for validation. It is not a claim that every other combination will work.

| Item | Value |
| --- | --- |
| System | MINISFORUM MS-03-S386H |
| CPU | Intel Core Ultra 9 386H |
| Platform | Panther Lake |
| NPU | Intel NPU50xx |
| Host OS | Ubuntu Server 24.04 |
| Host kernel | Linux 6.17 |
| GPU kernel driver | `xe` |
| NPU kernel driver | `intel_vpu` |
| GPU render node | `/dev/dri/renderD128` |
| NPU node | `/dev/accel/accel0` |
| Frigate | 0.17.2 |
| OpenVINO | 2026.2.1 |
| Detection model | YOLOv9-tiny 640x640 OpenVINO IR |

---

# Build

```bash
./build.sh
```

The build is pinned to Frigate v0.17.2 at:

```text
3d4dd3ac4b00e7257bd3412608a783001d7d77ed
```

`build.sh` checks that the cloned tag resolves to that exact commit and fails if it does not.

A custom image name can also be used:

```bash
TAG=my/frigate:1.0 ./build.sh
```

---

## Images produced by this repo

This repo currently builds two images.

### Base NPU image

```text
frigate:0.17.2-ubuntu24-npu
```

This contains the updated Panther Lake NPU/OpenVINO stack.

### Panther Lake GPU/media image

```text
frigate:0.17.2-ubuntu24-npu-vaapi
```

Despite the current name, this second image now does more than VAAPI.

It adds the newer Intel media and GPU compute stack needed by the validated Panther Lake system for:

- VAAPI hardware video decode
- OpenVINO GPU inference
- OpenVINO NPU inference

For the MS-03 validation and benchmark runs, this is the image used.

---

# Running Frigate

The example Compose file exposes the Intel GPU and NPU devices to the container.

On the validated MS-03 configuration:

```yaml
group_add:
  - "44"
  - "993"

devices:
  - /dev/dri/card0:/dev/dri/card0
  - /dev/dri/renderD128:/dev/dri/renderD128
  - /dev/accel:/dev/accel
```

`/dev/accel` exposes the Intel NPU.

`renderD128` is used by the Intel GPU/media stack.

`card0` was also required by the OpenVINO GPU compute path on the validated MS-03 configuration.

Do not assume those group IDs are identical on every host. Check the actual `video` and `render` group IDs on your system.

---

# Frigate NPU configuration

The validated detector configuration is:

```yaml
detectors:
  openvino:
    type: openvino
    device: NPU
    model_path: /openvino-model/yolov9t.xml

model:
  model_type: yolo-generic
  width: 640
  height: 640
```

The model used for validation is YOLOv9-tiny exported as a static 640x640 OpenVINO IR.

The model file is not included in this repository.

---

## Important Frigate model configuration detail

The global `model:` block belongs at the top level.

Frigate builds each detector's final model configuration from the top-level model settings and a detector-specific `model_path`.

So use:

```yaml
detectors:
  openvino:
    type: openvino
    device: NPU
    model_path: /openvino-model/yolov9t.xml

model:
  model_type: yolo-generic
  width: 640
  height: 640
```

Do not try to place the full model configuration under the detector.

For YOLO models in Frigate 0.17.x, the valid model type used here is:

```yaml
model_type: yolo-generic
```

Plain:

```yaml
model_type: yolo
```

is not a valid Frigate 0.17.2 model type.

---

## Static shapes on the NPU

The Panther Lake NPU path used here requires a model with static shapes.

The validated YOLOv9-tiny model uses:

```text
input:  [1, 3, 640, 640]
output: [1, 84, 8400]
```

A dynamically shaped model may load on CPU but fail when compiling for the NPU.

---

# Proving the NPU actually works

A device node existing inside Docker is not enough.

This project includes a verification helper:

```bash
docker exec frigate verify-frigate-npu
```

The tool checks the actual OpenVINO installation inside the running Frigate container and the actual mounted model.

A successful validation reports output similar to:

```text
OpenVINO: 2026.2.1
Available devices: ['CPU', 'NPU']
Loading model: /openvino-model/yolov9t.xml
Compiling model for NPU...
Execution devices: ['NPU']

SUCCESS
```

The important line is:

```text
Execution devices: ['NPU']
```

That confirms OpenVINO compiled and placed the model on the NPU.

---

## Stronger proof: silicon busy counters

Compilation proves that OpenVINO accepted the NPU.

It does not, by itself, prove that real inference work is reaching the silicon.

For that reason, the production validation also correlated actual forward passes with the NPU driver's hardware counters.

A 200-inference burst through the same YOLOv9-tiny graph produced:

```text
Ran 200 inferences in 0.953s
209.8 inf/s
Output shape: [1, 84, 8400]
Contains NaN: False
```

During the same run:

```text
NPU busy counter:
118,774 us -> 599,210 us

NPU frequency:
950 MHz
```

The busy counter increased by roughly 480 ms while the inference run was active.

That is the strongest proof in this project that the NPU silicon was actually executing the graph.

---

# Panther Lake VAAPI decode

Getting NPU inference working did not automatically make the entire Intel media stack work.

The Intel media driver inherited by the base Frigate 0.17.2 build could not initialize VAAPI correctly on this Panther Lake iGPU.

The derived image installs a newer Intel media driver.

Validation:

```bash
docker run --rm   --device /dev/dri/renderD128:/dev/dri/renderD128   --group-add video   frigate:0.17.2-ubuntu24-npu-vaapi   vainfo
```

On the validated machine, `vainfo` reported the modern Intel iHD driver and H.264 / HEVC hardware decode support.

That allowed Frigate to use:

```yaml
ffmpeg:
  hwaccel_args: preset-vaapi
```

for hardware video decoding.

---

# Panther Lake GPU inference

The NPU was not the only part of the Intel stack that needed newer userspace.

The Intel GPU compute runtime inherited from the Frigate 0.17.2 build could not drive the Panther Lake `xe` GPU on the validated MS-03. The Panther Lake image replaces that runtime with a newer Intel GPU compute stack.

With the updated runtime, OpenVINO inside the Frigate container reports:

```text
['CPU', 'GPU', 'NPU']
```

and the same YOLOv9-tiny model can compile for:

```yaml
device: GPU
```

---

## Proving GPU inference works

The image includes:

```bash
docker exec frigate verify-frigate-gpu
```

A successful run reports output similar to:

```text
OpenVINO: 2026.2.1
Available devices: ['CPU', 'GPU', 'NPU']
Loading model: /openvino-model/yolov9t.xml
Compiling model for GPU...
Execution devices: ['GPU.0']

SUCCESS
```

This proves the same model and the same Frigate container can drive the integrated GPU through OpenVINO.

---

# Real Frigate validation

The final validation was not a synthetic benchmark.

Frigate 0.17.2 was run with:

- 4 live camera feeds
- real-time event detection
- YOLOv9-tiny 640x640
- GPU hardware video decode
- detector switched between CPU, GPU, and NPU
- 180-second captures
- one sample every 5 seconds
- 3 repetitions per engine

Measurements came from:

- Frigate `/api/stats`
- `topswatch`
- Intel GPU/NPU telemetry
- Workbench Plug 1 smart plug wall power

### The compose file used for the runs

The three engine variants (CPU, GPU, NPU) did **not** use three different
compose files. The exact same compose file was in place for every run - the
only thing that changed between engine runs was the `detectors.openvino.device`
line in the Frigate config, which the harness rewrote and then recreated the
container around (`docker compose up -d --force-recreate`).

The compose file used for all three runs was:

```yaml
services:
  frigate:
    container_name: frigate
    restart: unless-stopped
    stop_grace_period: 30s
    image: frigate:0.17.2-ubuntu24-npu-vaapi-gpu
    shm_size: "512mb"
    group_add:
      - "44"   # video
      - "993"  # render
    devices:
      - /dev/dri/renderD128:/dev/dri/renderD128
      - /dev/dri/card0:/dev/dri/card0
      - /dev/accel:/dev/accel
    volumes:
      - /etc/localtime:/etc/localtime:ro
      - /opt/stacks/frigate/config:/config
      - /opt/stacks/frigate/media:/media/frigate
      - /opt/stacks/frigate/model:/openvino-model:ro
      - type: tmpfs
        target: /tmp/cache
        tmpfs:
          size: 1000000000
    ports:
      - "8971:8971"
      - "8554:8554"
      - "8555:8555/tcp"
      - "8555:8555/udp"
    environment:
      FRIGATE_RTSP_PASSWORD: "password"
      GO2RTC_ALLOW_ARBITRARY_EXEC: "true"
```

There is no `privileged: true`. Device passthrough plus the `video`/`render`
group memberships is enough for both the NPU and VAAPI/GPU paths.

So when comparing the three runs, the only variable that changed was the
detector device. The relevant config lines per run were:

```yaml
# CPU run
detectors:
  openvino:
    type: openvino
    device: CPU

# GPU run
detectors:
  openvino:
    type: openvino
    device: GPU

# NPU run
detectors:
  openvino:
    type: openvino
    device: NPU
```

Everything else in the config - the four camera blocks (`cam1`-`cam4`),
`preset-vaapi` hardware decode, the YOLOv9-tiny model at `/openvino-model/
yolov9t.xml`, the object filters, and the motion/record settings - was identical
across all three engines.

---

## Frigate CPU vs GPU vs NPU

Averaged over 3 runs:

| Metric | CPU | GPU | NPU |
| --- | ---: | ---: | ---: |
| Detector inference latency | 30.74 ms | 8.11 ms | 8.18 ms |
| Detection throughput, all cameras | 32.15 FPS | 82.9 FPS | 87.92 FPS |
| Wall power | 52.26 W | 32.27 W | 21.41 W |
| CPU package power | 37.2 W | 17.17 W | 9.1 W |
| NPU power | 0.0 W | 0.0 W | 0.64 W |
| GPU utilization | 25.95% | 100% | 30.64% |
| GPU frequency | 550 MHz | 2500 MHz | n/a |

Per-run values:

```text
CPU r1: 30.79 ms / 32.37 FPS / 51.1 W wall / 37.2 W cpuP
CPU r2: 30.80 ms / 31.96 FPS / 52.8 W wall / 37.0 W cpuP
CPU r3: 30.63 ms / 32.12 FPS / 52.8 W wall / 37.4 W cpuP

GPU r1:  8.26 ms / 78.28 FPS / 30.58 W wall
GPU r2:  7.98 ms / 91.32 FPS / 31.26 W wall
GPU r3:  8.10 ms / 79.11 FPS / 34.93 W wall

NPU r1:  8.26 ms / 87.11 FPS / 21.7 W wall / 9.2 W cpuP / 0.63 W npuP
NPU r2:  8.02 ms / 88.64 FPS / 20.9 W wall / 9.0 W cpuP / 0.65 W npuP
NPU r3:  8.27 ms / 88.01 FPS / 21.5 W wall / 9.1 W cpuP / 0.64 W npuP
```

---

## What the Frigate test shows

The GPU and NPU are effectively tied on detector latency:

```text
GPU: 8.11 ms
NPU: 8.18 ms
```

The NPU's advantage is efficiency.

At nearly identical real Frigate detection performance:

```text
GPU wall power: 32.27 W
NPU wall power: 21.41 W
```

That is about 11 W less total system power while doing the same Frigate detection workload.

Compared with CPU detection:

```text
CPU wall power: 52.26 W
NPU wall power: 21.41 W
```

The NPU also leaves the integrated GPU available for video decode and other workloads.

This is the main practical finding from the project.

The NPU is not interesting because it always beats the GPU on raw inference speed.

It is interesting because it can perform this always-on detection workload at GPU-class speed with substantially lower system power.

---

# Earlier OpenVINO benchmarks

Before testing full Frigate, the hardware was also exercised with direct OpenVINO benchmarks.

These are useful as lower-level accelerator tests, but they should not be confused with the full Frigate wall-power measurements above.

---

## Tiny synthetic convolution

A small synthetic convolution model was used first as a compatibility smoke test.

Observed latency:

| Device | Latency |
| --- | ---: |
| CPU | 0.56 ms |
| GPU | 0.25 ms |
| NPU | 0.23 ms |

Observed throughput:

| Device | Throughput |
| --- | ---: |
| CPU | 1161.9 FPS |
| GPU | 2247.0 FPS |
| NPU | 2246.2 FPS |

Reported power during that test:

| Device | Power |
| --- | ---: |
| CPU | 25.46 W |
| GPU | 5.97 W |
| NPU | 0.62 W |

This model is intentionally tiny and is not a useful real-world detector benchmark.

Its purpose was to prove that all three OpenVINO execution devices worked.

---

## YOLOv9-tiny direct OpenVINO benchmark

The same YOLOv9-tiny model later used in Frigate was also benchmarked directly.

Observed latency:

| Device | Latency |
| --- | ---: |
| CPU | 28.27 ms |
| GPU | 3.81 ms |
| NPU | 2.21 ms |

Observed throughput:

| Device | Throughput |
| --- | ---: |
| CPU | 35.08 FPS |
| GPU | 250.86 FPS |
| NPU | 293.41 FPS |

Reported power during that benchmark:

| Device | Power |
| --- | ---: |
| CPU | 40.03 W |
| GPU | 12.23 W |
| NPU | 4.06 W |

These earlier power figures came from local telemetry, not the external wall meter used for the Frigate test, so the absolute wattages should not be compared directly across the two test methods.

---

# What the three tests tell us

The progression is useful:

```text
tiny synthetic model
        |
        v
real YOLOv9-tiny model
        |
        v
full four-camera Frigate workload
```

The raw performance story changes as the workload becomes more realistic.

### Tiny model

GPU and NPU are essentially tied.

### Direct YOLO benchmark

The NPU is faster than the GPU.

### Full Frigate workload

GPU and NPU are effectively tied again on detector latency.

The result that survives all three tests is efficiency.

That is the practical reason the NPU makes sense in an always-on NVR workload.

---

# Virtual camera test workflow

The live demo used prerecorded footage as repeatable virtual cameras.

A standalone `go2rtc` instance republishes local clips over RTSP so Frigate consumes them like normal cameras.

Example:

```yaml
streams:
  cam1:
    - exec:ffmpeg -re -stream_loop -1 -i cam1-60fps-nob.mp4 -c:v copy -an -f rtsp -rtsp_transport tcp {output}
```

When using standalone go2rtc, the template uses:

```text
{output}
```

not:

```text
{{output}}
```

The double-brace form applies when Frigate itself is performing template substitution.

For reliable H.264 RTSP output, the working pipeline also used:

```text
-bsf:v h264_mp4toannexb
-rtsp_transport tcp
```

---

## MSE jitter and B-frames

The original 4K clips had B-frames and produced jittery/stalling MSE playback.

The clips were transcoded once to remove B-frames:

```bash
ffmpeg -y   -i IN.mp4   -c:v libx264   -profile:v high   -bf 0   -g 30   -pix_fmt yuv420p   -an   -preset fast   OUT_nob.mp4
```

The cleaned files can then be looped with stream copy, keeping ongoing CPU usage low.

---

# Detection tuning from the demo

Real footage exposed a few practical Frigate tuning points.

The working motion values were:

```yaml
motion:
  threshold: 35
  contour_area: 15
```

Example object filters:

```yaml
objects:
  filters:
    person:
      min_score: 0.35
      min_area: 300
    car:
      min_score: 0.35
      min_area: 500
```

The same YOLOv9 model was used to track:

```text
person
car
bus
bicycle
motorcycle
dog
cat
bird
```

No different NPU model is needed for those classes.

---

## Content matters

The detector behaved very differently depending on camera framing.

Ground-level footage produced usable car detections.

High-altitude aerial footage often produced much lower confidence because the objects occupied very few pixels in the frame.

That is a content/resolution limitation, not an NPU or Frigate failure.

Lowering confidence thresholds cannot reliably recover detail that is not present in the image.

---

# Useful validation commands

## Host NPU

```bash
ls -l /dev/accel
```

Expected:

```text
/dev/accel/accel0
```

## Host GPU

```bash
ls -l /dev/dri
```

Expected on the validated MS-03:

```text
card0
renderD128
```

## OpenVINO devices in the container

```bash
docker exec frigate python3 - <<'PY'
import openvino as ov
print(ov.Core().available_devices)
PY
```

Expected in the final Panther Lake image:

```text
['CPU', 'GPU', 'NPU']
```

## Verify NPU

```bash
docker exec frigate verify-frigate-npu
```

## Verify GPU

```bash
docker exec frigate verify-frigate-gpu
```

## Verify VAAPI

```bash
docker exec frigate vainfo
```

---

# What this repo does not do

This project does **not**:

- add Intel NPU support to Frigate
- replace Frigate's detector code
- add a custom object-detection engine
- install NPU firmware inside Docker
- claim that every Intel Core Ultra system needs this image
- claim that every future Frigate release will need this image

Frigate already has Intel NPU support.

This repo updates the container environment needed to make that support work on the Panther Lake hardware tested here.

---

# Why this is still useful after upstream catches up

Even after Frigate eventually ships a Panther Lake-compatible Intel stack, this repository remains useful as a record of:

- the dependency gap that prevented NPU50xx from working
- the exact Panther Lake stack that was validated
- NPU and GPU verification methods
- direct OpenVINO results
- real Frigate CPU vs GPU vs NPU results
- VAAPI issues and fixes
- GPU compute issues and fixes
- repeatable virtual-camera testing
- actual power measurements from an always-on NVR workload

The goal is not just to provide a build.

The goal is to document **why the build was needed, how it works, how to prove it is actually using the hardware, and what the hardware does once Frigate is running for real.**

---

# Source and attribution

This project builds from Frigate v0.17.2 at:

```text
3d4dd3ac4b00e7257bd3412608a783001d7d77ed
```

Frigate is MIT licensed.

See `LICENSE` for attribution and licensing details.

Intel drivers, OpenVINO, Level Zero, and related packages remain under their respective licenses.
