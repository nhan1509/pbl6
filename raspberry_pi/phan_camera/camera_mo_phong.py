"""Ảnh giả để kiểm thử mà không mở camera vật lý."""

class CameraMoPhong:
    def preview(self):
        import io, time
        from PIL import Image, ImageDraw

        im = Image.new("RGB", (640, 360), "#194438")
        ImageDraw.Draw(im).text(
            (20, 20), "LIVE MO PHONG " + str(round(time.time(), 1)), fill="white"
        )
        buf = io.BytesIO()
        im.save(buf, format="JPEG")
        return buf.getvalue()

    def chup(self, path):
        from PIL import Image, ImageDraw

        im = Image.new("RGB", (640, 480), "#194438")
        ImageDraw.Draw(im).text(
            (30, 30), "MO PHONG - KHONG PHAI ANH LA THAT", fill="white"
        )
        im.save(path)

    def close(self):
        pass
