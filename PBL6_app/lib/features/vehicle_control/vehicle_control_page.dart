import 'package:flutter/material.dart';

class VehicleControlPage extends StatelessWidget {
  const VehicleControlPage({super.key});

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('Trạng thái xe', style: textTheme.titleLarge),
        const Card(
          child: Column(
            children: [
              ListTile(
                leading: Icon(Icons.wifi_off),
                title: Text('Kết nối'),
                subtitle: Text('Chưa cấu hình kết nối với xe'),
              ),
              Divider(height: 1),
              ListTile(
                leading: Icon(Icons.route_outlined),
                title: Text('Hoạt động'),
                subtitle: Text('Chưa xác định'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 24),
        Text('Nhiệm vụ chạy theo line', style: textTheme.titleLarge),
        const SizedBox(height: 8),
        const Text('Các lệnh sẽ khả dụng sau khi tích hợp điều khiển xe.'),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: null,
          icon: const Icon(Icons.play_arrow),
          label: const Text('Bắt đầu'),
        ),
        OutlinedButton.icon(
          onPressed: null,
          icon: const Icon(Icons.pause),
          label: const Text('Tạm dừng'),
        ),
        OutlinedButton.icon(
          onPressed: null,
          icon: const Icon(Icons.play_arrow_outlined),
          label: const Text('Tiếp tục'),
        ),
        OutlinedButton.icon(
          onPressed: null,
          icon: const Icon(Icons.stop_outlined),
          label: const Text('Kết thúc nhiệm vụ'),
        ),
      ],
    );
  }
}
