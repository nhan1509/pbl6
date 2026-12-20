import cv2


def segment(blurred, config):
    inverse = cv2.THRESH_BINARY_INV
    if config.threshold_mode == "adaptive":
        block = max(3, round(min(blurred.shape) * config.adaptive_block_fraction) | 1)
        raw = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                    inverse, block, config.adaptive_c)
    else:
        mode = inverse | cv2.THRESH_OTSU if config.threshold_mode == "otsu" else inverse
        _, raw = cv2.threshold(blurred, config.fixed_threshold, 255, mode)
    clean = raw
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (config.morphology_kernel,) * 2)
    if config.opening:
        clean = cv2.morphologyEx(clean, cv2.MORPH_OPEN, kernel)
    if config.closing:
        clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, kernel)
    return raw, clean
