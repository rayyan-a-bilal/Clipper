#!/usr/bin/env bash
# clipper model installer — MANUAL RUN ONLY (never invoked by tests).
#
# Downloads model files into <repo>/data/models/. Every model is SKIPped
# if already present (idempotent). Prints the resolved target path of
# each model.
#
# Usage:  bash scripts/install_models.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# 2026-12-08: clipper's storage root moved to the rai-storage HDD
# (config.yaml: faces.model_path = /mnt/rai-storage/clips/models/yunet.onnx).
# Run as: MODELS_DIR=/mnt/rai-storage/clips/models bash scripts/install_models.sh
MODELS_DIR="${MODELS_DIR:-${REPO_ROOT}/data/models}"
mkdir -p "${MODELS_DIR}"

# --- M6b: YuNet face detector (OpenCV Zoo) -------------------------------
# Source: OpenCV Zoo — models/face_detection_yunet (face detection model
# used by cv2.FaceDetectorYN and by our onnxruntime adapter, adapters/faces.py).
YUNET_URL="https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
YUNET_TARGET="${MODELS_DIR}/yunet.onnx"

install_one() {
  local url="$1" target="$2" expected_sha="${3:-}"
  if [[ -f "${target}" && -s "${target}" ]]; then
    echo "[install_models] skip (already present): ${target}"
  else
    echo "[install_models] downloading ${url}"
    local tmp
    tmp="$(mktemp "${target}.XXXXXX")"
    # shellcheck disable=SC2064
    trap "rm -f '${tmp}'" RETURN
    curl -fSL --retry 3 --retry-delay 2 -o "${tmp}" "${url}"
    mv "${tmp}" "${target}"
  fi
  if [[ -n "${expected_sha}" ]]; then
    # UR-2 (subject-track card D-UR-1): checksum PIN is law — verify the
    # file (fresh download OR already-present) before trusting it.
    local actual
    if command -v sha256sum >/dev/null 2>&1; then
      actual="$(sha256sum "${target}" | awk '{print $1}')"
    else
      actual="$(shasum -a 256 "${target}" | awk '{print $1}')"
    fi
    if [[ "${actual}" != "${expected_sha}" ]]; then
      echo "[install_models] ERROR: checksum mismatch for ${target}" >&2
      echo "[install_models]   expected: ${expected_sha}" >&2
      echo "[install_models]   actual:   ${actual}" >&2
      rm -f "${target}"
      return 1
    fi
    echo "[install_models] checksum OK (sha256 ${actual})"
  fi
  echo "[install_models] target: ${target}"
}

install_one "${YUNET_URL}" "${YUNET_TARGET}"

# --- UR-2: YOLO11n universal subject detector (subject-track card 2026-12-14) --
# Source: ultralytics/assets GitHub release v8.4.0 — the OFFICIAL
# Ultralytics ONNX export (first-party; no `ultralytics` package needed).
# Checksum pinned per card D-UR-1 / §UR-2 verdict 1 (2026-12-15):
# verified against real ORT CPU inference before pinning (input
# `images` (1,3,640,640); output `output0` (1,84,8400)).
YOLO_URL="https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n.onnx"
YOLO_TARGET="${MODELS_DIR}/yolo11n.onnx"
YOLO_SHA256="634279b40c07c6391472c51ad45b81ebc48706a9a1fe72dd3396322acd0c053b"

install_one "${YOLO_URL}" "${YOLO_TARGET}" "${YOLO_SHA256}"

echo "[install_models] done."
