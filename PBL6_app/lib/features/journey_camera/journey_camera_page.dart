import 'package:flutter/material.dart';

class JourneyCameraPage extends StatelessWidget {
  const JourneyCameraPage({super.key});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        AspectRatio(
          aspectRatio: 16 / 9,
          child: Card(
            color: theme.colorScheme.surfaceContainerHighest,
            child: Center(
              child: Icon(
                Icons.videocam_off_outlined,
                size: 48,
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
          ),
        ),
        const ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text('Chưa cấu hình luồng camera'),
          subtitle: Text('Video hành trình sẽ phát tại đây sau khi kết nối.'),
        ),
        const Card(
          child: ListTile(
            leading: Icon(Icons.usb),
            title: Text('USB webcam trên Raspberry Pi'),
            subtitle: Text('Camera hành trình'),
          ),
        ),
        const Card(
          child: ListTile(
            leading: Icon(Icons.control_camera),
            title: Text('Camera chụp lá • Pan / Tilt'),
            subtitle: Text('Chờ kết nối cơ cấu servo và thông số giới hạn góc'),
          ),
        ),
        OutlinedButton.icon(
          onPressed: null,
          icon: const Icon(Icons.fullscreen),
          label: const Text('Toàn màn hình'),
        ),
      ],
    );
  }
}
