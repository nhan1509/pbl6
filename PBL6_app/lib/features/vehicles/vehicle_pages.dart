import 'package:flutter/material.dart';

import '../../design/design_app.dart';

class VehicleListPage extends StatelessWidget {
  const VehicleListPage({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Danh sách xe')),
      body: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          const Text(
            'XEM TRƯỚC GIAO DIỆN',
            style: TextStyle(color: Color(0xFF2563EB)),
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Xe tự hành PBL6',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  const SizedBox(height: 8),
                  const Text('Raspberry Pi 4 + ESP32'),
                  const SizedBox(height: 8),
                  const Chip(label: Text('Chưa kết nối')),
                  const Text('Danh sách thiết bị thật sẽ được tải từ server.'),
                  const SizedBox(height: 16),
                  FilledButton(
                    onPressed: () => Navigator.of(context).push(
                      MaterialPageRoute<void>(
                        builder: (_) => const DesignPreview(),
                      ),
                    ),
                    child: const Text('XEM GIAO DIỆN XE'),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class VehicleDashboard extends StatelessWidget {
  const VehicleDashboard({super.key});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Card(
          color: Color(0xFFE7EFFF),
          child: ListTile(
            leading: Icon(Icons.directions_car_outlined),
            title: Text('Xe tự hành PBL6'),
            subtitle: Text('Raspberry Pi 4 + ESP32 • Xem trước'),
          ),
        ),
        Text(
          'Trạng thái vận hành',
          style: Theme.of(context).textTheme.titleLarge,
        ),
        const Card(
          child: Column(
            children: [
              ListTile(
                leading: Icon(Icons.wifi_off),
                title: Text('Kết nối xe'),
                subtitle: Text('Chưa kết nối'),
              ),
              ListTile(
                leading: Icon(Icons.route),
                title: Text('Chế độ / nhiệm vụ'),
                subtitle: Text('Chưa có dữ liệu'),
              ),
              ListTile(
                leading: Icon(Icons.update),
                title: Text('Cập nhật gần nhất'),
                subtitle: Text('Chưa nhận telemetry'),
              ),
            ],
          ),
        ),
        Text(
          'Cảm biến và động cơ',
          style: Theme.of(context).textTheme.titleLarge,
        ),
        const Card(
          child: Column(
            children: [
              ListTile(
                title: Text('Sonar trước / trái / phải'),
                subtitle: Text('— / — / — cm'),
              ),
              ListTile(
                title: Text('Encoder trái / phải'),
                subtitle: Text('— / —'),
              ),
              ListTile(title: Text('PWM trái / phải'), subtitle: Text('— / —')),
              ListTile(
                title: Text('Cảm biến line'),
                subtitle: Text('Chưa có dữ liệu'),
              ),
            ],
          ),
        ),
        const Card(
          child: ListTile(
            leading: Icon(Icons.info_outline),
            title: Text('Chờ dữ liệu thiết bị'),
            subtitle: Text(
              'Thông số khả dụng sẽ phụ thuộc firmware và phần cứng thực tế.',
            ),
          ),
        ),
      ],
    );
  }
}
