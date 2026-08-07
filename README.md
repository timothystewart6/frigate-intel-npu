# Frigate on the Intel NPU (Ubuntu 24.04 + OpenVINO 2026.2.1)

Build and run Frigate's OpenVINO object detector on the **Panther Lake NPU**
(tested on a MINISFORUM MS-03-S386H, Intel Core Ultra 9 386H / NPU50xx).

The stock `ghcr.io/blakeblackshear/frigate` image bundles an OpenVINO and
Intel userspace too old to drive the NPU50xx, so it only sees the CPU and GPU.
This repo is the recipe that rebuilds Frigate on Ubuntu 24.04 with the newer
Intel NPU stack so `device: NPU` actually works.

Frigate is MIT-licensed, so this repo vendors the **patched Docker build tree**
(`docker/`) so you can rebuild the image yourself, exactly as we did. It ships:

- `docker/main/` - upstream v0.17.2 Frigate build tree with the NPU/Ubuntu 24.04
  patches already applied (Frigate is MIT; see LICENSE for attribution)
- `patches/` - the raw diffs behind those changes, as reference
- `build.sh` - clones official Frigate at a pinned tag, overlays our `docker/main`
  over the clone, generates the version files, and builds the image
- `compose/docker-compose.yml` - device mapping for the GPU + NPU
- `config/config.yml` - the NPU detector config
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

**intel-fw-npu is intentionally NOT installed** in the image. The host kernel
loads the working `vpu_50xx` firmware, and firmware does not belong inside a
container.

---

## Build

```bash
./build.sh                    # image tag frigate:0.17.2-ubuntu24-npu
TAG=my/frigate:1.0 ./build.sh # custom tag
```

`build.sh` clones `blakeblackshear/frigate` at `v0.17.2` (commit
`3d4dd3ac4`), overlays the vendored patched build tree at `docker/main` onto
the clone, writes the two gitignored version files, and runs
`docker buildx build` against `docker/main/Dockerfile` with Ubuntu 24.04 bases.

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
(YOLOv9-tiny), mounted read-only from `./model`. Use the `yolov9t.xml` +
`yolov9t.bin` OpenVINO IR pair, or point `model_path` at your own IR. It must
be converted at a **static square input** (e.g. 640x640) - the NPU cannot
compile dynamic shapes.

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

The tell that the detector is on the NPU (and not silently on CPU) is the
absence of this log line:

```
frigate.detectors WARNING : CPU detectors are not recommended...
```

`docker exec frigate ps aux | grep detector` should show a
`frigate.detector:openvino` process, and `ls /dev/accel` inside the container
should list `accel0`.

---

## What each patch does

The files under `patches/` are the raw diffs behind the vendored build tree.
The same changes are already applied to the files in `docker/main/`, so you
don't need to apply them yourself; keep them here as reference for what was
changed relative to upstream v0.17.2.

| Patch | Why |
| --- | --- |
| `Dockerfile.patch` | add deadsnakes PPA + `software-properties-common`, `python3.11-venv`/`distutils`; add `--ignore-installed` to the two get-pip calls and the wheels `pip3 install`. |
| `install_deps.sh.patch` | move the `update-alternatives` python3.11 bind to the end; add deadsnakes for Python 3.11; switch the Intel repo from jammy to noble; drop Debian-only `i965-va-driver-shaders`; swap the old level-zero 1.21.9 / NPU 1.17.0 debs for the v1.35.0 tarball install. |
| `build_nginx.sh.patch` | enable `deb-src` on the Ubuntu `ubuntu.sources` file (not just Debian's `debian.sources`). |
| `build_sqlite_vec.sh.patch` | same deb-src fix for the sqlite-vec build. |
| `requirements-wheels.txt.patch` | bump `openvino` from `2025.3.*` to `2026.2.1`. |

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

---

## Source

All of the knowledge encoded here came from building and running this on an
MS-03. The authoritative build ran against
[`blakeblackshear/frigate`](https://github.com/blakeblackshear/frigate) at
`v0.17.2` / `3d4dd3ac4`. Frigate is MIT-licensed; Intel drivers and OpenVINO
are under their respective Intel licenses.
