import 'package:flutter/material.dart';

import '../design/design_widgets.dart';

/// Only fields reported by Pi are shown. Missing values never become zero.
class SensorMetrics extends StatelessWidget {
  const SensorMetrics({super.key, required this.robot});
  final Map<String, dynamic> robot;
  Map<String, dynamic> _map(dynamic value) =>
      value is Map ? Map<String, dynamic>.from(value) : {};
  String _value(dynamic value, [String unit = '']) =>
      value is num && value.isFinite ? '$value$unit' : 'Chưa được cung cấp';
  String _flag(dynamic value) => value == true
      ? 'Có'
      : value == false
      ? 'Không'
      : 'Chưa được cung cấp';
  @override
  Widget build(BuildContext context) {
    final esp = _map(robot['esp32']), sensors = _map(robot['sensors']);
    final sonar = _map(sensors['sonar']), line = _map(sensors['line']);
    final motor = _map(sensors['motor']), encoder = _map(sensors['encoder']);
    final pose = _map(sensors['camera_feedback']);
    final lineValues = line['values'];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text(
          'Giá trị bên dưới chỉ lấy từ bản tin Pi. Chưa có dữ liệu không đồng nghĩa bằng 0.',
          style: TextStyle(color: muted),
        ),
        const SizedBox(height: 12),
        DesignCard(
          children: [
            const Text(
              'Encoder và bộ điều khiển',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            Metric('Encoder trái', _value(esp['l'], ' xung')),
            Metric('Encoder phải', _value(esp['r'], ' xung')),
            Metric('RPM trái', _value(encoder['left_rpm'], ' RPM')),
            Metric('RPM phải', _value(encoder['right_rpm'], ' RPM')),
            Metric('Giữ dừng', _flag(esp['held'])),
            Metric('Encoder đứng yên', _flag(esp['quiet'])),
            Metric('Lỗi ESP32', _flag(esp['fault'])),
            Metric('Mã chế độ ESP32', _value(esp['mode'])),
            const Metric('Thời gian đo cảm biến', 'Chưa được cung cấp'),
            const Text(
              'Số xung không phải RPM. App không quy đổi khi thiếu thông số và thời gian đo.',
              style: TextStyle(color: muted, fontSize: 12),
            ),
          ],
        ),
        DesignCard(
          children: [
            const Text(
              'Khoảng cách sonar',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            Metric('Trước', _value(sonar['front_cm'], ' cm')),
            Metric('Trái', _value(sonar['left_cm'], ' cm')),
            Metric('Phải', _value(sonar['right_cm'], ' cm')),
            if (sonar.isEmpty)
              const Text(
                'Bản tin STATE hiện tại chưa truyền số đo sonar.',
                style: TextStyle(color: muted, fontSize: 12),
              ),
          ],
        ),
        DesignCard(
          children: [
            const Text(
              'Phản hồi vị trí camera',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            Metric('Z thực tế', _value(pose['z_mm'], ' mm')),
            Metric('Pan thực tế', _value(pose['pan_deg'], '°')),
            Metric('Tilt thực tế', _value(pose['tilt_deg'], '°')),
            const Text(
              'Vị trí mục tiêu đã gửi không được coi là vị trí đo thực tế.',
              style: TextStyle(color: muted, fontSize: 12),
            ),
          ],
        ),
        DesignCard(
          children: [
            const Text(
              'Mắt dò line và động cơ',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            if (lineValues is List && lineValues.isNotEmpty)
              for (var i = 0; i < lineValues.length; i++)
                Metric(
                  'Mắt ${i + 1}',
                  lineValues[i] is num
                      ? '${lineValues[i]}'
                      : 'Chưa được cung cấp',
                )
            else
              const Metric('Tín hiệu từng mắt line', 'Chưa được cung cấp'),
            Metric('PWM trái', _value(motor['left_pwm'])),
            Metric('PWM phải', _value(motor['right_pwm'])),
            const Text(
              'Không lấy PWM từ ô nhập lệnh và không tự suy ra số mắt line.',
              style: TextStyle(color: muted, fontSize: 12),
            ),
          ],
        ),
      ],
    );
  }
}
