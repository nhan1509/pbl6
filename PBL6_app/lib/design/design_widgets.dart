import 'package:flutter/material.dart';

const primary = Color(0xFF2563EB);
const background = Color(0xFFF4F7FB);
const ink = Color(0xFF1B2C44);
const muted = Color(0xFF7187A5);
const paleBlue = Color(0xFFE7EFFF);
const danger = Color(0xFFC92B3A);

class DesignCard extends StatelessWidget {
  const DesignCard({required this.children, super.key});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    margin: const EdgeInsets.only(bottom: 16),
    child: Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(20),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: children,
        ),
      ),
    ),
  );
}

class DesignBadge extends StatelessWidget {
  const DesignBadge(
    this.label, {
    this.color = primary,
    this.fill = paleBlue,
    super.key,
  });
  final String label;
  final Color color;
  final Color fill;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
    decoration: BoxDecoration(
      color: fill,
      borderRadius: BorderRadius.circular(30),
    ),
    child: Text(
      label,
      style: TextStyle(color: color, fontSize: 10, fontWeight: FontWeight.w600),
    ),
  );
}

class DesignButton extends StatelessWidget {
  const DesignButton(
    this.label, {
    required this.onPressed,
    this.fill = primary,
    this.textColor = Colors.white,
    super.key,
  });
  final String label;
  final VoidCallback? onPressed;
  final Color fill;
  final Color textColor;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: double.infinity,
    height: 44,
    child: TextButton(
      style: TextButton.styleFrom(
        backgroundColor: fill,
        foregroundColor: textColor,
        padding: const EdgeInsets.symmetric(horizontal: 12),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        textStyle: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
      ),
      onPressed: onPressed,
      child: Text(label, textAlign: TextAlign.center),
    ),
  );
}

class Metric extends StatelessWidget {
  const Metric(this.label, this.value, {super.key});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 5),
    child: Wrap(
      spacing: 16,
      runSpacing: 4,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Text(label, style: const TextStyle(color: muted, fontSize: 12)),
        Text(
          value,
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
        ),
      ],
    ),
  );
}

class VideoPlaceholder extends StatelessWidget {
  const VideoPlaceholder({this.dashboard = false, super.key});
  final bool dashboard;

  @override
  Widget build(BuildContext context) => AspectRatio(
    aspectRatio: dashboard ? 1.8 : 1.55,
    child: Container(
      decoration: BoxDecoration(
        color: const Color(0xFF1D324D),
        borderRadius: BorderRadius.circular(12),
      ),
      alignment: Alignment.center,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            dashboard ? 'LIVE CAMERA · 24 FPS' : '◉ LIVE CAMERA',
            style: const TextStyle(
              color: Colors.white,
              fontSize: 14,
              fontWeight: FontWeight.w600,
            ),
          ),
          if (!dashboard)
            const Text(
              'WebRTC / Raspberry Pi',
              style: TextStyle(color: Color(0xFFBDCEE3), fontSize: 11),
            ),
        ],
      ),
    ),
  );
}
