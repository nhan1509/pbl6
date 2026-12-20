"""Render a single preview canvas from the same frame and result."""

import cv2
import numpy as np

from .models import ScanlineState


def overlay(debug, result):
    image = debug.original.copy()
    width, height = result.resolution
    cv2.line(image, (min(width - 1, round(result.reference_center_x)), 0),
             (min(width - 1, round(result.reference_center_x)), height - 1), (0, 210, 255), 1)
    cv2.line(image, (0, result.evaluation_y), (width - 1, result.evaluation_y), (255, 175, 0), 1)
    for row in result.scanline_results:
        color = (100, 180, 100) if row.state == ScanlineState.NORMAL_LINE else (100, 100, 180)
        cv2.line(image, (0, row.y), (width - 1, row.y), color, 1)
        for edge in (row.left_edge, row.right_edge):
            if edge is not None:
                cv2.circle(image, (edge, row.y), 3, (0, 255, 0), -1)
        if row.center_x is not None:
            cv2.circle(image, (round(row.center_x), row.y), 3, (255, 255, 0), -1)
    if result.center_x is not None:
        cv2.circle(image, (round(result.center_x), result.evaluation_y), 5, (255, 255, 255), 1)
    return image


def preview_image(debug, result):
    width, height = result.resolution
    size = min(320, width), min(240, height)
    panels = (
        ("Original", debug.original), ("Grayscale", debug.grayscale),
        ("Line tracking", overlay(debug, result)), ("Binary before morphology", debug.binary_raw),
        ("Binary after morphology", debug.binary_clean),
    )
    tiles = []
    for label, image in panels:
        tile = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        if tile.ndim == 2:
            tile = cv2.cvtColor(tile, cv2.COLOR_GRAY2BGR)
        tile = cv2.copyMakeBorder(tile, 23, 0, 0, 0, cv2.BORDER_CONSTANT)
        cv2.putText(tile, label, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)
        tiles.append(tile)
    tiles.append(np.zeros_like(tiles[0]))
    return np.vstack((np.hstack(tiles[:3]), np.hstack(tiles[3:])))


def encode_png(image):
    try:
        ok, data = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    except cv2.error as error:
        raise OSError("Could not encode PNG") from error
    if not ok:
        raise OSError("Could not encode PNG")
    return data.tobytes()


def write_images(directory, debug, result):
    directory.mkdir()
    for name, image in (
        ("original.png", debug.original), ("grayscale.png", debug.grayscale),
        ("binary_raw.png", debug.binary_raw), ("binary_clean.png", debug.binary_clean),
        ("overlay.png", overlay(debug, result)),
    ):
        data = encode_png(image)
        with (directory / name).open("xb") as file:
            file.write(data)
    (directory / "result.json").write_text(result.to_json() + "\n", encoding="utf-8")
