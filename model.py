"""UV Yarn Cone Bounding Box Detector & Color Gradation QC Model."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from skimage.feature import peak_local_max
from skimage.segmentation import watershed

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
DEFAULT_WEIGHTS = Path(__file__).resolve().parent / "weights" / "best.onnx"
YOLO_INPUT_SIZE = 640
YOLO_STRIDE = 32


@lru_cache(maxsize=4)
def _load_onnx_session(model_path: str) -> Any:
    import onnxruntime as ort

    return ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])


@dataclass
class ConeDetection:
    bbox: list[int]  # [x1, y1, x2, y2] in original pixel coordinates
    class_name: str
    qc_status: str  # "FAIL_QC" | "PASS_QC"
    gradation_score: float
    confidence: float
    has_core: bool
    metrics: dict[str, float]


def analyze_gradation(
    img_bgr: np.ndarray,
    mask: np.ndarray,
    threshold: float = 0.30,
) -> tuple[str, float, dict[str, float]]:
    """Measure spatial color gradation across a yarn cone mask in CIE Lab & (G-R)/B."""
    eroded = cv2.erode(mask.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    if eroded.sum() < 400:
        eroded = mask > 0

    b, g, r = cv2.split(img_bgr.astype(np.float32))
    # Exclude dark cores/shadows and bright fluorescent stickers/specular glare
    valid_yarn = eroded & (b > 90) & (g > 25)
    if valid_yarn.sum() < 200:
        valid_yarn = eroded
    g_hi = np.percentile(g[valid_yarn], 94)
    clean = valid_yarn & (g <= g_hi)
    if clean.sum() < 120:
        clean = valid_yarn

    yy, xx = np.where(clean)
    if yy.size < 40:
        return "PASS_QC", 0.0, {"sector_delta_ab": 0.0, "radial_delta_ab": 0.0, "sector_delta_gr": 0.0, "iqr_gr": 0.0}

    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    cy, cx = float(yy.mean()), float(xx.mean())
    sec = ((np.arctan2(yy - cy, xx - cx) + np.pi) / (2.0 * np.pi) * 8.0).astype(int) % 8
    rad = np.hypot(xx - cx, yy - cy)
    r_med = float(np.median(rad))

    a_vals = lab[yy, xx, 1]
    b_vals = lab[yy, xx, 2]
    min_sec_px = max(25, yy.size // 40)
    sec_ab = [
        (float(np.median(a_vals[sec == s])), float(np.median(b_vals[sec == s])))
        for s in range(8)
        if (sec == s).sum() >= min_sec_px
    ]
    sec_dab = (
        float(np.linalg.norm(np.array(sec_ab)[:, None, :] - np.array(sec_ab)[None, :, :], axis=-1).max())
        if len(sec_ab) >= 2
        else 0.0
    )

    inner = rad < r_med
    rad_dab = (
        float(
            np.hypot(
                np.median(a_vals[inner]) - np.median(a_vals[~inner]),
                np.median(b_vals[inner]) - np.median(b_vals[~inner]),
            )
        )
        if inner.any() and (~inner).any()
        else 0.0
    )

    gr = (g[yy, xx] - r[yy, xx]) / np.maximum(b[yy, xx], 1.0)
    sec_gr = [float(np.median(gr[sec == s])) for s in range(8) if (sec == s).sum() >= min_sec_px]
    d_gr = float(max(sec_gr) - min(sec_gr)) if len(sec_gr) >= 2 else 0.0
    iqr_gr = float(np.percentile(gr, 75) - np.percentile(gr, 25))

    score = min(
        1.0,
        max(sec_dab / 18.0, d_gr / 0.11, iqr_gr / 0.08, rad_dab / 10.0) * 0.7
        + 0.3 * (0.5 * min(1.0, sec_dab / 14.0) + 0.5 * min(1.0, d_gr / 0.09)),
    )
    status = "FAIL_QC" if score >= threshold else "PASS_QC"
    metrics = {
        "sector_delta_ab": round(sec_dab, 2),
        "radial_delta_ab": round(rad_dab, 2),
        "sector_delta_gr": round(d_gr, 4),
        "iqr_gr": round(iqr_gr, 4),
    }
    return status, round(float(score), 3), metrics


class YarnQCDetector:
    """Detects UV-illuminated yarn cones (bounding boxes) and checks for color gradation defects."""

    def __init__(
        self,
        weights: str | Path | None = None,
        gradation_threshold: float = 0.30,
        yolo_conf: float = 0.30,
    ) -> None:
        self.gradation_threshold = gradation_threshold
        self.yolo_conf = yolo_conf
        self.onnx_session: Any | None = None
        self.onnx_input_name = ""
        self.onnx_input_height = YOLO_INPUT_SIZE
        self.onnx_input_width = YOLO_INPUT_SIZE
        self.onnx_dynamic_spatial = True
        if weights == "":
            resolved = None
        elif weights is not None:
            resolved = Path(weights)
        else:
            resolved = DEFAULT_WEIGHTS if DEFAULT_WEIGHTS.exists() else None
        if resolved is not None:
            if not resolved.is_file():
                raise FileNotFoundError(f"Model file not found: {resolved}")
            if resolved.suffix.lower() != ".onnx":
                raise ValueError("Inference requires an .onnx model; use --export-onnx for a .pt file")
            self.onnx_session = _load_onnx_session(str(resolved.resolve()))
            model_input = self.onnx_session.get_inputs()[0]
            input_shape = model_input.shape
            if len(input_shape) != 4 or input_shape[1] != 3:
                raise ValueError(f"Unsupported ONNX input shape: {input_shape}")
            if isinstance(input_shape[2], int):
                self.onnx_input_height = input_shape[2]
            if isinstance(input_shape[3], int):
                self.onnx_input_width = input_shape[3]
            self.onnx_dynamic_spatial = not (
                isinstance(input_shape[2], int) and isinstance(input_shape[3], int)
            )
            self.onnx_input_name = model_input.name

    def predict(self, image_path: str | Path) -> dict[str, Any]:
        img = cv2.imread(str(image_path))
        if img is None:
            raise FileNotFoundError(f"Could not read image: {image_path}")
        return self.predict_array(img, str(image_path))

    def predict_array(self, img: np.ndarray, image_name: str = "image") -> dict[str, Any]:
        """Run yarn cone detection and gradation QC on an in-memory BGR image."""
        if img is None or img.size == 0:
            raise ValueError("Empty image array provided")
        h, w = img.shape[:2]
        detections = self._detect_with_onnx(img) if self.onnx_session is not None else self._detect_uv_cones(img)
        return {
            "image": image_name,
            "width": w,
            "height": h,
            "detections": [asdict(d) for d in detections],
        }

    def _detect_with_onnx(self, img: np.ndarray) -> list[ConeDetection]:
        h, w = img.shape[:2]
        ratio = min(self.onnx_input_width / w, self.onnx_input_height / h)
        resized_w, resized_h = max(1, int(round(w * ratio))), max(1, int(round(h * ratio)))
        pad_w = self.onnx_input_width - resized_w
        pad_h = self.onnx_input_height - resized_h
        if self.onnx_dynamic_spatial:
            pad_w %= YOLO_STRIDE
            pad_h %= YOLO_STRIDE
        pad_x, pad_y = pad_w / 2.0, pad_h / 2.0

        resized = cv2.resize(img, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
        left, right = int(round(pad_x - 0.1)), int(round(pad_x + 0.1))
        top, bottom = int(round(pad_y - 0.1)), int(round(pad_y + 0.1))
        boxed = cv2.copyMakeBorder(
            resized,
            top,
            bottom,
            left,
            right,
            cv2.BORDER_CONSTANT,
            value=(114, 114, 114),
        )
        tensor = np.ascontiguousarray(boxed[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
        output = self.onnx_session.run(None, {self.onnx_input_name: tensor})[0]
        if output.ndim != 3 or output.shape[0] != 1 or output.shape[1] != 5:
            raise RuntimeError(f"Unsupported ONNX output shape: {output.shape}; expected [1, 5, N]")

        candidates = output[0].T
        candidates = candidates[candidates[:, 4] >= self.yolo_conf]
        if not candidates.size:
            return []

        boxes = [
            [
                float(cx - bw / 2.0),
                float(cy - bh / 2.0),
                float(bw),
                float(bh),
            ]
            for cx, cy, bw, bh, _ in candidates
        ]
        keep = cv2.dnn.NMSBoxes(
            boxes,
            [float(score) for score in candidates[:, 4]],
            self.yolo_conf,
            0.55,
        )
        detections: list[ConeDetection] = []
        for idx in np.asarray(keep).reshape(-1):
            cx, cy, bw, bh, confidence = candidates[int(idx)]
            x1, y1, x2, y2 = [
                int(round(value))
                for value in (
                    (cx - bw / 2.0 - pad_x) / ratio,
                    (cy - bh / 2.0 - pad_y) / ratio,
                    (cx + bw / 2.0 - pad_x) / ratio,
                    (cy + bh / 2.0 - pad_y) / ratio,
                )
            ]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w - 1, x2), min(h - 1, y2)
            if x2 <= x1 or y2 <= y1:
                continue
            roi = img[y1:y2, x1:x2]
            if roi.size == 0:
                continue
            b, g, r = cv2.split(roi.astype(np.float32))
            valid = (b > 100) & (r <= g + 16) & (~(((b - r) < 22) & (g < 140)))
            fluo = np.clip(g + 0.30 * b, 0, 255) * valid
            fluo_u8 = fluo.astype(np.uint8)
            pos = fluo_u8[valid & (fluo_u8 > 35)]
            thr = max(65, int(cv2.threshold(pos, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0] * 0.85)) if pos.size > 200 else 75
            mask = valid & (fluo_u8 >= thr)
            if mask.sum() < 200:
                mask = (b > 90) & (g > 25)
            status, g_score, metrics = analyze_gradation(roi, mask, self.gradation_threshold)
            detections.append(
                ConeDetection(
                    bbox=[x1, y1, x2, y2],
                    class_name="yarn_cone",
                    qc_status=status,
                    gradation_score=g_score,
                    confidence=round(float(confidence), 3),
                    has_core=True,
                    metrics=metrics,
                )
            )
        return detections

    def _detect_uv_cones(self, img: np.ndarray) -> list[ConeDetection]:
        """Zero-label UV-fluorescence + core-first padded-watershed cone detector."""
        h, w = img.shape[:2]
        scale = 600.0 / max(min(h, w), 1)
        scale = min(1.0, scale)
        sw, sh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        small = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA) if scale < 1.0 else img.copy()

        b, g, r = cv2.split(small.astype(np.float32))
        uv_tube = r > (g + 16)
        neutral_bg = ((b - r) < 22) & (g < 140)
        valid = (b > 105) & (~uv_tube) & (~neutral_bg)

        fluo = np.clip(g + 0.30 * b, 0, 255) * valid
        fluo_u8 = fluo.astype(np.uint8)
        pos = fluo_u8[valid & (fluo_u8 > 35)]
        thr = max(72, int(cv2.threshold(pos, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0] * 0.90)) if pos.size > 500 else 85

        fg = ((fluo_u8 >= thr) & valid).astype(np.uint8) * 255
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))

        # Find inner dark cone cores (bridge thin spindle rods first)
        fg_hole = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
        contours, hier = cv2.findContours(fg_hole, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        holes: list[tuple[float, float, float]] = []
        fg_filled = fg.copy()
        if hier is not None:
            for i, h_info in enumerate(hier[0]):
                if h_info[3] != -1:
                    area = cv2.contourArea(contours[i])
                    perim = cv2.arcLength(contours[i], True)
                    circ = 4.0 * np.pi * area / max(perim * perim, 1.0)
                    if 280 < area < 24000 and circ > 0.35:
                        x, y, bw, bh = cv2.boundingRect(contours[i])
                        if 0.45 <= bw / max(bh, 1) <= 2.2:
                            holes.append((x + bw / 2.0, y + bh / 2.0, area))
                            cv2.drawContours(fg_filled, contours, i, 255, -1)

        pad = 60
        fg_pad = cv2.copyMakeBorder(fg_filled, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
        dist = cv2.distanceTransform(fg_pad, cv2.DIST_L2, 5)[pad : pad + sh, pad : pad + sw]
        dist_blur = cv2.GaussianBlur(dist, (19, 19), 0)

        # Seed core-hole centers first so a single large cone is never split around its rim
        kept_peaks: list[tuple[float, int, int]] = []
        hole_sorted = sorted(
            [(float(dist_blur[int(hy), int(hx)]), int(hy), int(hx)) for hx, hy, _ in holes],
            reverse=True,
        )
        for dval, py, px in hole_sorted:
            if dval >= 20 and all(np.hypot(px - kx, py - ky) >= max(55.0, 1.55 * kd) for kd, ky, kx in kept_peaks):
                kept_peaks.append((dval, py, px))

        raw_coords = peak_local_max(dist_blur, min_distance=40, threshold_abs=24, labels=(fg_filled > 0).astype(int))
        raw_sorted = sorted([(float(dist_blur[py, px]), int(py), int(px)) for py, px in raw_coords], reverse=True)
        for dval, py, px in raw_sorted:
            if all(np.hypot(px - kx, py - ky) >= max(55.0, 1.60 * kd) for kd, ky, kx in kept_peaks):
                kept_peaks.append((dval, py, px))

        if not kept_peaks:
            return []

        markers = np.zeros((sh, sw), dtype=np.int32)
        for idx, (_, py, px) in enumerate(kept_peaks, start=1):
            markers[py, px] = idx
        labels = watershed(-dist_blur, markers, mask=(fg_filled > 0))

        # Merge watershed components that share the same inner core hole
        comp_masks: dict[int, np.ndarray] = {}
        for m_id in range(1, len(kept_peaks) + 1):
            comp = (labels == m_id) & (fg > 0)
            if comp.sum() >= 1000:
                comp_masks[m_id] = comp

        for hx, hy, _ in holes:
            owners = []
            for m_id, comp in comp_masks.items():
                ys_m, xs_m = np.where(comp)
                x1m, y1m, x2m, y2m = int(xs_m.min()), int(ys_m.min()), int(xs_m.max()), int(ys_m.max())
                bwm, bhm = x2m - x1m, y2m - y1m
                if x1m + 0.08 * bwm < hx < x2m - 0.08 * bwm and y1m + 0.08 * bhm < hy < y2m - 0.08 * bhm:
                    owners.append(m_id)
            if len(owners) > 1:
                primary = owners[0]
                for other in owners[1:]:
                    comp_masks[primary] = comp_masks[primary] | comp_masks.pop(other)

        cands = []
        for comp in comp_masks.values():
            area_px = int(comp.sum())
            if area_px < 4500:
                continue
            ys, xs = np.where(comp)
            x1, y1, x2, y2 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
            bw, bh = x2 - x1, y2 - y1
            if not (0.45 <= bw / max(bh, 1) <= 2.1):
                continue
            has_hole = any(x1 + 0.12 * bw < hx < x2 - 0.12 * bw and y1 + 0.12 * bh < hy < y2 - 0.12 * bh for hx, hy, _ in holes)
            cnts, _ = cv2.findContours(comp.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            main_cnt = max(cnts, key=cv2.contourArea)
            c_area = cv2.contourArea(main_cnt)
            c_perim = cv2.arcLength(main_cnt, True)
            circ = 4.0 * np.pi * c_area / max(c_perim * c_perim, 1.0)
            solidity = c_area / max(cv2.contourArea(cv2.convexHull(main_cnt)), 1.0)
            touches_edge = x1 <= 4 or x2 >= sw - 5 or y1 <= 4 or y2 >= sh - 5
            fluo_mean = float(fluo[comp].mean())
            cands.append((comp, x1, y1, x2, y2, area_px, has_hole, solidity, circ, touches_edge, fluo_mean))

        max_core_fluo = max((c[10] for c in cands if c[6]), default=0.0)
        inv_scale = 1.0 / scale
        detections: list[ConeDetection] = []
        for comp, x1, y1, x2, y2, area_px, has_hole, solidity, circ, touches_edge, fluo_mean in cands:
            if not has_hole:
                if solidity < 0.78 or circ < 0.50:
                    continue
                if not touches_edge and area_px > 35000:
                    continue
                if fluo_mean < max(thr * 1.15, max_core_fluo * 0.78):
                    continue

            status, g_score, metrics = analyze_gradation(small, comp, self.gradation_threshold)
            conf = min(0.99, (0.82 if has_hole else 0.62) + 0.16 * solidity)
            bx1 = max(0, int(round(x1 * inv_scale)))
            by1 = max(0, int(round(y1 * inv_scale)))
            bx2 = min(w - 1, int(round(x2 * inv_scale)))
            by2 = min(h - 1, int(round(y2 * inv_scale)))
            detections.append(
                ConeDetection(
                    bbox=[bx1, by1, bx2, by2],
                    class_name="yarn_cone",
                    qc_status=status,
                    gradation_score=g_score,
                    confidence=round(conf, 3),
                    has_core=has_hole,
                    metrics=metrics,
                )
            )
        return detections


def draw_detections(img_bgr: np.ndarray, result: dict[str, Any]) -> np.ndarray:
    """Render bounding boxes and QC labels onto a copy of the image."""
    vis = img_bgr.copy()
    for det in result["detections"]:
        x1, y1, x2, y2 = det["bbox"]
        is_fail = det["qc_status"] == "FAIL_QC"
        color = (0, 0, 255) if is_fail else (0, 210, 0)
        cv2.rectangle(vis, (x1, y1), (x2, y2), color, 4)
        label = f"{det['qc_status']} g={det['gradation_score']:.2f}"
        cv2.putText(vis, label, (x1 + 6, max(y1 + 32, 32)), cv2.FONT_HERSHEY_SIMPLEX, 0.85, color, 2)
    return vis


def export_yolo_label(result: dict[str, Any], out_txt: Path) -> None:
    """Write normalized YOLO bounding box pre-labels (class 0 = yarn_cone)."""
    w, h = result["width"], result["height"]
    lines = []
    for det in result["detections"]:
        x1, y1, x2, y2 = det["bbox"]
        xc = ((x1 + x2) / 2.0) / w
        yc = ((y1 + y2) / 2.0) / h
        bw = (x2 - x1) / w
        bh = (y2 - y1) / h
        lines.append(f"0 {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}")
    out_txt.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def train_yolo(data_yaml: str, base_model: str = "yolo11n.pt", epochs: int = 50, imgsz: int = 640) -> Path:
    """Train a supervised YOLO yarn-cone detector once labeled data is available."""
    from ultralytics import YOLO

    model = YOLO(base_model)
    results = model.train(data=data_yaml, epochs=epochs, imgsz=imgsz, project="runs", name="yarn_qc")
    return Path(results.save_dir) / "weights" / "best.pt"


def export_yolo_onnx(weights: str | Path, imgsz: int = YOLO_INPUT_SIZE) -> Path:
    """Export trained YOLO weights for CPU inference without Ultralytics at runtime."""
    from ultralytics import YOLO

    exported = YOLO(str(weights)).export(
        format="onnx",
        imgsz=imgsz,
        dynamic=True,
        nms=False,
        opset=17,
    )
    return Path(exported)


def main() -> None:
    parser = argparse.ArgumentParser(description="UV Yarn Cone Detection & QC Gradation Model")
    parser.add_argument("--input", default="sample", help="Image file or folder path")
    parser.add_argument("--output", default="outputs", help="Output folder for annotated images and JSON")
    parser.add_argument("--weights", default=None, help="Optional ONNX model, or source .pt with --export-onnx")
    parser.add_argument("--threshold", type=float, default=0.30, help="Gradation score threshold for FAIL_QC")
    parser.add_argument("--export-yolo", action="store_true", help="Export YOLO .txt pre-labels")
    parser.add_argument("--export-onnx", action="store_true", help="Export a trained .pt model to ONNX")
    parser.add_argument("--train-data", default=None, help="Train YOLO with dataset.yaml instead of inference")
    parser.add_argument("--epochs", type=int, default=50, help="YOLO training epochs")
    args = parser.parse_args()

    if args.train_data and args.export_onnx:
        parser.error("--train-data and --export-onnx cannot be used together")

    if args.train_data:
        best = train_yolo(args.train_data, epochs=args.epochs)
        print(f"Trained weights saved to: {best}")
        onnx_path = export_yolo_onnx(best)
        print(f"Exported ONNX model saved to: {onnx_path}")
        return

    if args.export_onnx:
        if not args.weights:
            parser.error("--export-onnx requires --weights <trained .pt file>")
        onnx_path = export_yolo_onnx(args.weights)
        print(f"Exported ONNX model saved to: {onnx_path}")
        return

    in_path = Path(args.input)
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.export_yolo:
        (out_dir / "labels").mkdir(parents=True, exist_ok=True)

    files = [in_path] if in_path.is_file() else sorted(p for p in in_path.iterdir() if p.suffix.lower() in IMAGE_EXTS)
    if not files:
        raise FileNotFoundError(f"No images found in {in_path}")

    detector = YarnQCDetector(weights=args.weights, gradation_threshold=args.threshold)
    all_results = []
    for img_path in files:
        res = detector.predict(img_path)
        all_results.append(res)
        vis = draw_detections(cv2.imread(str(img_path)), res)
        cv2.imwrite(str(out_dir / img_path.name), vis)
        if args.export_yolo:
            export_yolo_label(res, out_dir / "labels" / f"{img_path.stem}.txt")
        n_fail = sum(1 for d in res["detections"] if d["qc_status"] == "FAIL_QC")
        print(f"{img_path.name}: {len(res['detections'])} cones detected ({n_fail} FAIL_QC)")

    (out_dir / "predictions.json").write_text(json.dumps(all_results, indent=2), encoding="utf-8")
    print(f"Saved predictions and annotated images to {os.fspath(out_dir)}")


if __name__ == "__main__":
    main()
