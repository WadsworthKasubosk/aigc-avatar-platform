import json
import os
from io import BytesIO

import numpy as np
from PIL import Image


def _clamp(value, low=0, high=100):
    return max(low, min(high, float(value)))


def _to_int_score(value):
    return int(round(_clamp(value)))


def _grade_for_score(score):
    if score >= 92:
        return "S"
    if score >= 85:
        return "A"
    if score >= 75:
        return "B"
    if score >= 65:
        return "C"
    return "D"


def _level_for_score(score):
    if score >= 80:
        return "优秀"
    if score >= 65:
        return "良好"
    if score >= 50:
        return "中等"
    return "待提升"


def score_image_bytes(image_bytes):
    with Image.open(BytesIO(image_bytes)) as image:
        rgb = image.convert("RGB")
        width, height = rgb.size

    rgb_np = np.asarray(rgb, dtype=np.float32)
    gray = (
        rgb_np[:, :, 0] * 0.299
        + rgb_np[:, :, 1] * 0.587
        + rgb_np[:, :, 2] * 0.114
    )

    grad_x = np.abs(np.diff(gray, axis=1))
    grad_y = np.abs(np.diff(gray, axis=0))
    detail_strength = float((grad_x.mean() + grad_y.mean()) / 2.0)
    contrast = float(gray.std())
    brightness = float(gray.mean())
    clipped_ratio = float(((gray <= 10) | (gray >= 245)).mean())

    hsv = np.asarray(rgb.convert("HSV"), dtype=np.float32)
    saturation = float(hsv[:, :, 1].mean())

    clarity_score = _to_int_score((detail_strength - 5.0) * 5.2)
    contrast_score = _to_int_score((contrast - 18.0) * 2.1)
    color_score = _to_int_score((saturation - 20.0) * 0.9)
    exposure_score = _to_int_score(100.0 - abs(brightness - 145.0) * 1.1 - clipped_ratio * 260.0)

    overall = _to_int_score(
        clarity_score * 0.35
        + contrast_score * 0.25
        + color_score * 0.20
        + exposure_score * 0.20
    )

    metrics = [
        {"key": "clarity", "label": "清晰度", "score": clarity_score},
        {"key": "contrast", "label": "对比度", "score": contrast_score},
        {"key": "color", "label": "色彩表现", "score": color_score},
        {"key": "exposure", "label": "曝光平衡", "score": exposure_score},
    ]

    summary = "，".join(
        f"{metric['label']}{_level_for_score(metric['score'])}" for metric in metrics
    )

    return {
        "overall": overall,
        "grade": _grade_for_score(overall),
        "summary": summary,
        "metrics": metrics,
        "size": {"width": width, "height": height},
    }


def metadata_path_for_image(image_path):
    root, _ = os.path.splitext(image_path)
    return root + ".json"


def save_score_metadata(image_path, score_data):
    payload = dict(score_data)
    payload["image_name"] = os.path.basename(image_path)
    meta_path = metadata_path_for_image(image_path)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return payload


def load_score_metadata(image_path):
    meta_path = metadata_path_for_image(image_path)
    if not os.path.isfile(meta_path):
        return None
    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_or_create_score_metadata(image_path):
    payload = load_score_metadata(image_path)
    if payload:
        return payload

    with open(image_path, "rb") as f:
        image_bytes = f.read()

    payload = score_image_bytes(image_bytes)
    return save_score_metadata(image_path, payload)
