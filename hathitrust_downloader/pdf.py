"""Image-to-PDF assembly."""
from __future__ import annotations

import contextlib
import os

def images_to_pdf(folder: str, start_seq: int, end_seq: int, output_path: str) -> None:
    import img2pdf

    image_files = []
    for seq in range(start_seq, end_seq + 1):
        img_path = os.path.join(folder, f"seq{seq:04d}.jpg")
        if os.path.exists(img_path) and os.path.getsize(img_path) > 0:
            image_files.append(img_path)
    if not image_files:
        raise RuntimeError("没有可转换的有效图片文件")
    import time
    tmp_output = output_path + ".tmp"
    try:
        with open(tmp_output, "wb") as file:
            file.write(img2pdf.convert(image_files))
        for attempt in range(5):
            try:
                os.replace(tmp_output, output_path)
                break
            except (PermissionError, OSError):
                time.sleep(0.1 * (attempt + 1))
                if attempt == 4:
                    if os.path.exists(output_path):
                        with contextlib.suppress(OSError):
                            os.remove(output_path)
                    os.replace(tmp_output, output_path)
        for img_path in image_files:
            with contextlib.suppress(OSError):
                os.remove(img_path)
    finally:
        if os.path.exists(tmp_output):
            with contextlib.suppress(OSError):
                os.remove(tmp_output)
