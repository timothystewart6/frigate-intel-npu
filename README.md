# Frigate 0.17.2 on the Intel NPU (Ubuntu 24.04 + OpenVINO 2026.2.1)

Build and run Frigate's OpenVINO object detector on the **Panther Lake NPU**
(tested on a MINISFORUM MS-03-S386H, Intel Core Ultra 9 386H / NPU50xx).

The **stock Frigate 0.17.2** image (`ghcr.io/blakeblackshear/frigate` at the
0.17.2 tag) bundles an OpenVINO and Intel userspace too old to drive the
NPU50xx, so it only sees the CPU and GPU. This repo is the recipe that rebuilds
Frigate 0.17.2 on Ubuntu 24.04 with the newer Intel NPU stack so
`device: NPU` actually works.

The same image recipe also fixes **GPU compute**. The base image's bundled GPU
runtime (level-zero 1.6, IGC 2.5.6, opencl-icd 24.52 from Jan 2025 GitHub debs)
is newer-generation than a stock Panther Lake host, so OpenVINO cannot drive
`device: GPU` with it. The `-vaapi` image swaps in the modern kobuk-PPA compute
runtime (26.22.38646 / libze-intel-gpu1 / libigc2 2.36.5) plus `/dev/dri/card0`
passthrough, so both NPU and GPU detection work.

> This README is written against **Frigate 0.17.2** specifically. The stock
> image's bundled Intel stack is exactly what made `device: NPU` fail, so once
> Frigate updates its bundled OpenVINO/Intel dependencies in a later release,
> parts of this advice will go stale. Pin an explicit image version rather than
> relying on a moving tag.

### Scope: this is a rebuild, not a fork

This is **not a fork of Frigate** and does **not change Frigate's detector
implementation**. It rebuilds Frigate 0.17.2 on an Ubuntu 24.04 userspace and
updates the Intel/OpenVINO dependencies required for the Panther Lake NPU50xx
tested here.

### Upstream status: prefer the official image when you can

**Before building this image, check whether a newer official Frigate release
already includes a Panther Lake-compatible Intel NPU stack.** If it does,
prefer the official image. Frigate already supports Intel NPUs and recommends
NPU object detection on Core Ultra systems (the [Frigate OpenVINO detector
docs](https://docs.frigate.video/configuration/object_detectors/#openvino-detector)
state the OpenVINO detector runs "on AMD and Intel CPUs, Intel GPUs and Intel
NPUs", and recommend "NPU + GPU Systems... use NPU for object detection"),
so the goal is to stop needing this custom image once upstream catches up.

Note the distinction: Frigate's **software** supports Intel NPUs today, but the
**0.17.2 image** vendors an OpenVINO/Intel userspace too old to drive the
Panther Lake NPU50xx, which is exactly what this repo rebuilds. A newer official
image with a current NPU stack removes the need for this recipe.

### Architecture

**This image recipe currently targets `linux/amd64`.** The Intel packages and
the MS-03 target make that implicit, but it should be explicit: ARM64 has not
been tested and is not supported by this recipe.

Frigate is MIT-licensed, so this repo vendors the **patched Docker build tree**
(`docker/`) so you can rebuild the image yourself, exactly as we did. It ships:

- `docker/main/` - upstream v0.17.2 Frigate build tree with the NPU/Ubuntu 24.04
  changes applied (Frigate is MIT; see LICENSE for attribution)
- `build.sh` - clones official Frigate at a pinned commit, overlays our `docker/main`
  over the clone, generates the version files, and builds the image
- `compose/docker-compose.yml` - device mapping for the NPU + GPU (incl. `card0`)
- `config/config.yml` - the NPU detector config
- `scripts/verify-npu.py` - the authoritative on-NPU checklist, baked into the
  image as `verify-frigate-npu`
- `scripts/verify-gpu.py` - the on-GPU checklist, baked in as `verify-frigate-gpu`
- `README.md` - you are here

---

## Stack

| Component | Version |
| --- | --- |
| OS base | Ubuntu 24.04 |
| Python | 3.11.15 (deadsnakes PPA; wheels are cp311-pinned) |
| glibc | 2.39 |
| OpenVINO | 2026.2.1 |
| level-zero loader | 1.28.2 |
| intel-driver-compiler-npu | 1.35.0 |
| intel-level-zero-npu | 1.35.0 |
| intel-media-va-driver (VAAPI layer) | 26.2.2 (kobuk PPA, `-vaapi` image) |

**intel-fw-npu is intentionally NOT installed** in the image. The host kernel
loads the working `vpu_50xx` firmware, and firmware does not belong inside a
container.

Frigate ships **two images**: `frigate:0.17.2-ubuntu24-npu` (NPU detector only)
and `frigate:0.17.2-ubuntu24-npu-vaapi`. The `-vaapi` image layers the modern
kobuk-PPA media driver **and GPU compute runtime** on top so the Panther Lake
iGPU can do H.264/HEVC hardware decode (`preset-vaapi`) and OpenVINO GPU
detection (`detectors.openvino.device: GPU`). The base NPU image's bundled media
driver (24.3.4 from the Intel apt repo) cannot init VAAPI on Panther Lake and
its GPU compute runtime cannot drive the newer xe GPU, so use the `-vaapi` image
for hardware decode and/or GPU detection. `build.sh` builds both;
`compose/docker-compose.yml` uses the `-vaapi` image.

---

## Tested configuration

This is the exact host environment the recipe was validated on, not a claim
about minimum requirements. Intel's validated NPU combinations are specific
about Ubuntu, kernel, firmware, Level Zero, OpenVINO, and compiler versions.

| Item | Value |
| --- | --- |
| Host | MINISFORUM MS-03 (MS-03-S386H) |
| CPU | Intel Core Ultra 9 386H (Panther Lake) |
| NPU | NPU50xx, 50 INT8 TOPS |
| Host OS | Ubuntu 24.04 (noble) |
| Host kernel | as shipped with the validated Ubuntu 24.04 install (host loads `vpu_50xx` firmware) |
| Frigate image | `frigate:0.17.2-ubuntu24-npu-vaapi` (NPU detector + VAAPI decode + GPU compute) |
| Frigate source | v0.17.2 / `3d4dd3ac4b00e7257bd3412608a783001d7d77ed` |
| OpenVINO | 2026.2.1 |
| level-zero loader | 1.28.6 (kobuk PPA, `-vaapi` image) |
| intel-level-zero-npu | 1.35.0 |
| GPU compute runtime | intel-opencl-icd 26.22.38646 / libze-intel-gpu1 / libigc2 2.36.5 (kobuk PPA, `-vaapi` image) |
| NPU device node | `/dev/accel/accel0` |
| GPU device nodes | `/dev/dri/card0` + `/dev/dri/renderD128` |

If your values differ, you may need different driver/OpenVINO versions than the
ones pinned here; the recipe is validated only for the combination above.

## Build

```bash
./build.sh                    # builds frigate:0.17.2-ubuntu24-npu and -vaapi
TAG=my/frigate:1.0 ./build.sh # custom base tag (derives -vaapi from it)
```

`build.sh` clones `blakeblackshear/frigate` at tag `v0.17.2`, but the **full
commit SHA is authoritative** for reproducibility:

```
FRIGATE_COMMIT=3d4dd3ac4b00e7257bd3412608a783001d7d77ed
```

The script checks the clone out at that exact commit and **fails** if the
checkout does not match it, so the build is pinned to the vendored build tree.
It then overlays the vendored tree at `docker/main` onto the clone, writes the
two gitignored version files, and runs `docker buildx build` against
`docker/main/Dockerfile` with Ubuntu 24.04 bases.

`build.sh` builds **two images**. First the base `$TAG` (NPU detector, Intel-repo
media driver), then `$TAG-vaapi` from `docker/main/Dockerfile.vaapi`, which swaps
in the modern kobuk-PPA Intel media driver for H.264/HEVC VAAPI decode on the
Panther Lake iGPU. Use the `-vaapi` image on hosts that rely on hardware decode;
`compose/docker-compose.yml` points at it.

> Requires Docker with buildx. The build needs network access to GitHub, the
> deadsnakes PPA, and the Intel repos.

---

## Run

```bash
mkdir -p config media model
cp config/config.yml config/
# put your OpenVINO IR (.xml + .bin) into ./model (see model note below)
cd compose
docker compose up -d
```

### Model note

The example config points the detector at `/openvino-model/yolov9t.xml`
(YOLOv9-tiny), mounted read-only from `./model`. The included example was
validated with the supplied YOLOv9-tiny OpenVINO IR at a **static 640x640
input**. Other OpenVINO IR models may work but are **not validated by this
recipe**. Frigate officially lists YOLOv9 as recommended for Intel GPU/NPU
detection, so the choice is sound.

Any IR you use must be converted at a **static square input** (e.g. 640x640):
the NPU and the Intel GPU path cannot compile dynamic shapes.

---

## Frigate config gotchas

These two are silent and easy to trip over:

1. **The `model` block belongs at the top level, not under `detectors`.**
   Frigate nulls out a model block nested under a detector, which breaks
   detection. Instead, point the detector at the IR with `model_path` and put
   the model shape/type at the top level:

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

2. **`model_type` must be `yolo-generic` on the 0.17.x line.** Plain `yolo` is
   not an accepted value, and an invalid `model_type` makes Frigate silently
   fall back to a **CPU** detector. Valid values include `dfine`, `rfdetr`,
   `ssd`, `yolox`, `yolonas`, `yolo-generic`.

### Verifying it's really on the NPU

The stock Frigate image can't drive the Panther Lake NPU50xx, so this custom
image exists to fix the whole stack. The only way to be sure the detector is
really on the NPU is to test the stack, not trust logs or process names (a
silent CPU fallback does not produce the CPU warning line, so its absence
proves nothing).

The authoritative check is the baked-in verification script
`verify-frigate-npu`. If your image was built with `build.sh`, it ships at
`/usr/local/bin/verify-frigate-npu` and compiles the actual model for the NPU
inside the container using the image's own OpenVINO stack:

```bash
docker exec frigate verify-frigate-npu
```

Expected output:

```
OpenVINO: 2026.2.1
Available devices: ['CPU', 'NPU']
Loading model: /openvino-model/yolov9t.xml
Model input/output shapes:
  input  'images': [1,3,640,640] (static=True)
  output 'output0': [1,84,8400] (static=True)
Compiling model for NPU...
Execution devices: ['NPU']
Checking Frigate detector inference metric...
Frigate detector inference metric is active.

SUCCESS: Model is static, compiles for NPU, is placed on the NPU, and the
Frigate detector is active.
```

This is the strongest single check because it verifies the entire stack: the
OpenVINO Python package, the NPU plugin, the Level Zero loader, the Intel
driver, device passthrough, model compatibility with the NPU, static input
shapes, and that Frigate's detector is actively reporting inference time on the
`frigate_detector_inference_speed_seconds` metric. It does not rely on logs or
process names.

If you'd rather run the source directly (e.g. against a container built before
the script was baked in), the same logic lives at `scripts/verify-npu.py`:

```bash
docker exec frigate python3 -c "$(cat scripts/verify-npu.py)"
```

The evidence ladder, weakest to strongest:

| Check | What it confirms |
| --- | --- |
| `/dev/accel/accel0` exists | device was passed into the container |
| `NPU in core.available_devices` | OpenVINO stack can see the NPU |
| `compile_model(model, "NPU")` succeeds | model is compatible with the NPU |
| `execution_devices == ['NPU']` | compiled graph is placed on the NPU |
| all model shapes static | the NPU can compile them (NPU needs static shapes) |
| `frigate_detector_inference_speed_seconds` exports | Frigate's detector is alive and reporting |
| real inference + NPU silicon busy counter climbs | the silicon actually computes it |

The last row is the definitive one. It runs real forward passes and correlates
them with the kernel driver's hardware counters, which OpenVINO cannot fake.

This distinction matters because the whole reason this repo exists is that
"the device exists" was not enough. `verify-frigate-npu` proves the custom
image fixes the entire stack, not merely device passthrough.

For reference, the weaker log-based signals are:
- The absence of `frigate.detectors WARNING : CPU detectors are not
  recommended...` (a silent CPU fallback would not be caught here alone).
- `docker exec frigate ps aux | grep detector` shows a
  `frigate.detector:openvino` process.

#### Definitive verification run (2026-08-07)

Ran 200 forward passes through the production-compiled NPU graph inside the
live `frigate` container (image `frigate:0.17.2-ubuntu24-npu`, the exact image
production runs) while sampling the host NPU silicon counters.

NPU silicon counters from `/sys/class/accel/accel0/device`
(intel_npu kernel driver, not OpenVINO):

| Counter | Before | After |
| --- | --- | --- |
| `npu_busy_time_us` | 118,774 us | 599,210 us |
| `npu_memory_utilization` | 89,669,632 bytes | 89,669,632 bytes |
| `npu_current_frequency_mhz` | - | 950 |

The busy counter climbed roughly 480 ms of on-silicon compute during the 0.95s
run, proving the accelerator did the work. The standalone compile proves the
Intel/OpenVINO/model stack; correlating real forward passes with the kernel
silicon counters proves the silicon actually computes them.

### Verifying VAAPI decode in the `-vaapi` image

The base NPU image cannot do VAAPI on Panther Lake (its bundled media driver,
24.3.4 from the Intel apt repo, does not support the Xe media engine). The
`-vaapi` image fixes that with the kobuk-PPA driver. The quick check is
`vainfo` against the host iGPU inside the built image:

```bash
# swap TEST tag / image name for the one you built
docker run --rm --device /dev/dri/renderD128:/dev/dri/renderD128 \
  --group-add video frigate:0.17.2-ubuntu24-npu-vaapi vainfo
```

On the validated MS-03 build, `vainfo` reports the modern stack and full
H.264/HEVC decode/encode profiles:

```
vainfo: VA-API version: 1.23 (libva 2.23.0)
vainfo: Driver version: Intel iHD driver for Intel(R) Gen Graphics - 26.2.2 ()
    VAProfileH264High               : VAEntrypointVLD / VAEntrypointEncSlice
    VAProfileHEVCMain               : VAEntrypointVLD / VAEntrypointEncSlice
    VAProfileHEVCMain10             : VAEntrypointVLD / VAEntrypointEncSlice
```

The driver version (26.2.2) matches what the production container runs, so a
fresh `./build.sh` reproduces the working hardware-decode stack end to end.

### Verifying it's really on the GPU

The base NPU image cannot do GPU compute on Panther Lake either (its bundled
runtime, 24.52/IGC 2.5.6 from Jan 2025 GitHub debs, predates the newer xe
driver). The `-vaapi` image fixes that with the modern kobuk-PPA compute
runtime. The authoritative check is the baked-in `verify-frigate-gpu`, which
compiles the actual mounted model for the GPU inside the container:

```bash
docker exec frigate verify-frigate-gpu
```

Expected output (note OpenVINO now lists `GPU` in addition to NPU):

```
OpenVINO: 2026.2.1
Available devices: ['CPU', 'GPU', 'NPU']
Loading model: /openvino-model/yolov9t.xml
Model input/output shapes:
  input  'images': [1,3,640,640] (static=True)
  output 'output0': [1,84,8400] (static=True)
Compiling model for GPU...
Execution devices: ['GPU.0']
Checking Frigate detector inference metric...
Frigate detector inference metric is active.

SUCCESS: Model is static, compiles for GPU, is placed on the GPU, and the
Frigate detector is active.
```

GPU compute needs both `/dev/dri/card0` and `/dev/dri/renderD128` passed into
the container (VAAPI decode needs only `renderD128`), so a compose that runs
fine for hardware decode can still be missing `card0` and fail here. The
`-vaapi` example compose in this repo passes both.

To actually run detection on the GPU, set the detector device to `GPU`:

```yaml
detectors:
  openvino:
    type: openvino
    device: GPU
    model_path: /openvino-model/yolov9t.xml
```

On the MS-03 the GPU and NPU deliver near-identical detection throughput
(~80-90 FPS on 4 cams with YOLOv9-tiny at 640x640), but the NPU draws roughly
11W less at the wall for the same work, so NPU remains the most power-efficient
accelerator on always-on hosts. GPU is a valid fallback when the NPU workload
exceeds capacity.

---

## What changed vs upstream

The build tree in `docker/main/` is upstream v0.17.2 with these changes to run
on Ubuntu 24.04 with the Intel NPU stack:

- `Dockerfile` - add deadsnakes PPA + `software-properties-common`, `python3.11-venv`/`distutils`; add `--ignore-installed` to the two get-pip calls and the wheels `pip3 install`.
- `install_deps.sh` - move the `update-alternatives` python3.11 bind to the end; add deadsnakes for Python 3.11; switch the Intel repo from jammy to noble; drop Debian-only `i965-va-driver-shaders`; swap the old level-zero 1.21.9 / NPU 1.17.0 debs for the v1.35.0 tarball install.
- `build_nginx.sh` / `build_sqlite_vec.sh` - enable `deb-src` on the Ubuntu `ubuntu.sources` file (not just Debian's `debian.sources`).
- `requirements-wheels.txt` - bump `openvino` from `2025.3.*` to `2026.2.1`.
- `Dockerfile` / `install_deps.sh` - verify SHA256 hashes on the downloaded
  Intel NPU tarball, the Level Zero `.deb`, and `get-pip.py`, and fail the
  build on a mismatch. This turns "pinned URL" into a supply-chain-verifiable
  download for the artifacts this change introduced.
- `Dockerfile.vaapi` - a second, derived image layer (`-vaapi`) that replaces
  the Intel-repo media driver with the modern kobuk-PPA
  `intel-media-va-driver-non-free` (26.2.x) so the Panther Lake iGPU can do
  H.264/HEVC VAAPI decode, AND swaps the base image's outdated GPU compute
  runtime for the modern kobuk set (`intel-opencl-icd` 26.22.38646 /
  `libze-intel-gpu1` / `libze1` 1.28.6 / `libigc2` 2.36.5 / `libigdgmm12`) so
  OpenVINO `device: GPU` detection works too. The base NPU image's bundled
  media driver (24.3.4) cannot init VAAPI on Panther Lake and its GPU runtime
  (24.52/IGC 2.5.6, Jan 2025) cannot drive the newer xe GPU. `build.sh` builds
  this on top of the NPU image; `compose/docker-compose.yml` uses the `-vaapi`
  image. The PPA key is inlined because the base image's python3 (3.11) lacks
  `apt_pkg`, so `add-apt-repository` breaks.
- `compose/docker-compose.yml` - pass `/dev/dri/card0` in addition to
  `renderD128` and `/dev/accel`, which OpenVINO GPU compute needs.
- `scripts/verify-gpu.py` - new `verify-frigate-gpu` script that compiles the
  model for the GPU, mirroring `verify-frigate-npu`.

---

## Build lessons learned (the hard way)

- **Ubuntu ships Python 3.12**; Frigate 0.17.2 wheels are cp311-pinned. Use the
  deadsnakes Noble PPA for `python3.11*` and bind `python3 -> python3.11`
  *after* all apt/work is done.
- **`--ignore-installed` is required** on both get-pip invocations and the
  final `pip3 install -U` of the wheels. Otherwise pip fails with
  `Cannot uninstall packaging 24.0 / pyparsing: no RECORD file`.
- **`apt-get build-dep` / deb-src** needs `deb-src` enabled, and Ubuntu 24.04
  stores sources in `/etc/apt/sources.list.d/ubuntu.sources`, which the
  upstream scripts didn't handle (only Debian's `debian.sources`).
- **`add-apt-repository` needs `software-properties-common`**; it's not
  installed by default.
- **`frigate/version.py` is gitignored and generated by the Makefile.** For a
  manual build you must create it, or the image crashes at startup with
  `ModuleNotFoundError: No module named 'frigate.version'`. Same for
  `web/.env` (`VITE_GIT_COMMIT_HASH`).
- **level-zero download**: the `+` in the Ubuntu naming must be URL-encoded as
  `%2B` (e.g. `level-zero_1.28.2%2Bu24.04`).
- **Intel NPU v1.35 only publishes a tarball** (not individual debs). Extract it
  and install the `.deb` files, but skip `intel-fw-npu`.
- **The NPU cannot compile dynamic shapes**; convert models (e.g. with `ovc`)
  at a static input, or benchmark_app/compile will fail.
- **VAAPI on Panther Lake needs a modern media driver.** The Intel apt repo's
  `intel-media-va-driver-non-free` (24.3.4) cannot init VAAPI on the Xe iGPU.
  Install the kobuk-PPA build (26.2.x) as a derived `-vaapi` image layer, and
  drop the base image's leftover Intel GPU apt repo first (its key is removed at
  build time, so apt fails with NO_PUBKEY at runtime). Validate with `vainfo`.
- **GPU compute on Panther Lake also needs the modern runtime.** The base
  image's GitHub-deb runtime (level-zero-gpu 1.6, IGC 2.5.6, opencl-icd 24.52,
  Jan 2025) cannot drive the newer xe/Panther Lake host driver, so OpenVINO
  `device: GPU` fails even though the NPU works. Purge the old packages
  (`intel-igc-*`, `intel-level-zero-gpu*`, `intel-opencl-icd*`, `level-zero`)
  and install the identical kobuk-PPA set; it is already an apt source in the
  `-vaapi` layer. Also pass `/dev/dri/card0` - GPU compute needs card0 +
  renderD128, VAAPI needs only renderD128. Validate with `verify-frigate-gpu`.

---

## Live view and detection tuning (demo findings)

These are operational findings from running a live demo on the MS-03, covering
how to feed virtual cameras from local files without copying video into the
container, fix stuttering live view, and tune detection for real camera
behavior. They sit on top of the NPU build above.

### Streaming local footage as virtual cameras (no container copy)

Instead of copying demo clips into `/media/frigate`, run a standalone `go2rtc`
binary on the machine that holds the files and republish them over RTSP. Frigate
then consumes each as a normal RTSP source. On the demo machine the working
config is a `go2rtc.yaml` with `exec` ffmpeg sources that loop the file and copy
the encoded H.264:

```yaml
streams:
  cam1:
    - exec:ffmpeg -re -stream_loop -1 -i cam1-60fps-nob.mp4 -c:v copy -an -f rtsp -rtsp_transport tcp {output}
```

Two transport details matter:

- The standalone go2rtc exec template uses a **single brace** `{output}`. The
  double-brace `{{output}}` form only applies inside Frigate, where template
  substitution consumes one brace first. Using `{{output}}` in standalone
  go2rtc causes `incorrect codec parameters` and a broken pipe.
- Add `-bsf:v h264_mp4toannexb` and `-rtsp_transport tcp` so the RTSP output is
  browser- and Frigate-safe.

In Frigate, keep a `go2rtc.streams` entry per virtual camera and point the
camera `ffmpeg` input back at the local relay
(`rtsp://127.0.0.1:8554/camN`). That structure lets Frigate serve full-resolution
MSE live view. Pointing the camera directly at the external stream instead drops
live view to the low-resolution detect feed.

### MSE jitter from B-frames

Looping the original 4K files with `-c:v copy` produced stalling and jittery MSE
playback because the sources had B-frames (`has_b_frames=2`). go2rtc's MSE
segmenter reorders B-frames poorly. Fix it once with an offline transcode that
strips B-frames, then loop the cleaned file with `-c:v copy` so ongoing CPU stays
near zero:

```bash
ffmpeg -y -i IN.mp4 -c:v libx264 -profile:v high -bf 0 -g 30 -pix_fmt yuv420p -an -preset fast OUT_nob.mp4
```

### Detection tuning for swaying cameras

Real cameras sway slightly, so motion settings need to tolerate that. Working
values are a motion `threshold` of 35 and `contour_area` of 15, plus per-object
`min_score` and `min_area` filters:

```yaml
cameras:
  cam1:
    motion:
      threshold: 35
      contour_area: 15
objects:
  filters:
    person: {min_score: 0.35, min_area: 300}
    car:    {min_score: 0.35, min_area: 500}
```

Frigate tracks up to 80 COCO classes. The same YOLOv9 NPU model flags `person`,
`car`, `bus`, `bicycle`, `motorcycle`, `dog`, `cat`, and `bird` with no extra
model work - just add them to `objects.track` and let filters suppress the noisy
ones. One gotcha: Frigate's labelmap labels COCO index 7 as `car`, but YOLOv9
outputs `truck` there, so do not add a separate `truck` entry or detections
double count.

Events only persist when `record` is enabled on the camera. With `record:
enabled: false` set globally, no events or clips appear even though detection
runs.

### Aerial footage below detection confidence

Detection is content- and resolution-limited. Ground-level footage produced
clean car detections at 0.58-0.74 confidence, while high-altitude aerial or
drone shots showed objects at only 0.21-0.37 confidence and none at all on the
highest shot, because the objects render as tiny specks. Lowering the filters
does not reliably fix that. Treat it as a content limitation, not a config bug.

---

## Source

All of the knowledge encoded here came from building and running this on an
MS-03. The authoritative build ran against
[`blakeblackshear/frigate`](https://github.com/blakeblackshear/frigate) at tag
`v0.17.2`, pinned to commit
`3d4dd3ac4b00e7257bd3412608a783001d7d77ed`. Frigate is MIT-licensed; Intel
drivers and OpenVINO are under their respective Intel licenses.
