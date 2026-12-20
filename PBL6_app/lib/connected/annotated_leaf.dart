import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import '../data/backend_client.dart';

class AnnotatedLeaf extends StatefulWidget {
  const AnnotatedLeaf({
    super.key,
    required this.api,
    required this.path,
    required this.objects,
  });
  final BackendClient api;
  final String path;
  final List<dynamic> objects;
  @override
  State<AnnotatedLeaf> createState() => _AnnotatedLeafState();
}

class _AnnotatedLeafState extends State<AnnotatedLeaf> {
  ui.Image? _image;
  bool _failed = false;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final bytes = await widget.api.image(widget.path);
      final codec = await ui.instantiateImageCodec(bytes);
      final frame = await codec.getNextFrame();
      codec.dispose();
      if (!mounted) {
        frame.image.dispose();
        return;
      }
      setState(() => _image = frame.image);
    } catch (_) {
      if (mounted) setState(() => _failed = true);
    }
  }

  @override
  void dispose() {
    _image?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => _image == null
      ? SizedBox(
          height: 180,
          child: Center(
            child: _failed
                ? const Text('Không tải được ảnh')
                : const CircularProgressIndicator(),
          ),
        )
      : AspectRatio(
          aspectRatio: _image!.width / _image!.height,
          child: CustomPaint(painter: _LeafPainter(_image!, widget.objects)),
        );
}

class _LeafPainter extends CustomPainter {
  _LeafPainter(this.image, this.objects);
  final ui.Image image;
  final List<dynamic> objects;
  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawImageRect(
      image,
      Rect.fromLTWH(0, 0, image.width.toDouble(), image.height.toDouble()),
      Offset.zero & size,
      Paint(),
    );
    final sx = size.width / image.width, sy = size.height / image.height;
    for (final object in objects) {
      final box = object['bounding_box'];
      if (box is! List || box.length != 4 || box.any((v) => v is! num)) {
        continue;
      }
      final rect = Rect.fromLTRB(
        (box[0] as num) * sx,
        (box[1] as num) * sy,
        (box[2] as num) * sx,
        (box[3] as num) * sy,
      ).intersect(Offset.zero & size);
      canvas.drawRect(
        rect,
        Paint()
          ..color = Colors.amber
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2,
      );
      final text = TextPainter(
        text: TextSpan(
          text: object['class_name'].toString(),
          style: const TextStyle(
            color: Colors.black,
            backgroundColor: Colors.amber,
            fontSize: 11,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout(maxWidth: size.width);
      text.paint(
        canvas,
        Offset(
          rect.left.clamp(0, size.width - text.width),
          rect.top.clamp(0, size.height - text.height),
        ),
      );
    }
  }

  @override
  bool shouldRepaint(covariant _LeafPainter old) =>
      old.image != image || old.objects != objects;
}
