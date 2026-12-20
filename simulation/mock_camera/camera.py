class MockCamera:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def capture(self) -> bytes:
        if self.fail:
            raise OSError("CAMERA_FAILED")
        # 1 × 1 PPM fixture, requiring no cameras or image libraries.
        return b"P6\n1 1\n255\n\x00\x80\x00"
