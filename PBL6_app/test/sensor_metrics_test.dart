import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pbl6_app/connected/sensor_metrics.dart';
import 'package:pbl6_app/design/design_widgets.dart';

void main() {
  testWidgets('Missing sensors stay missing, real zero and false stay valid', (
    tester,
  ) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: SensorMetrics(
              robot: {
                'esp32': {'l': 0, 'r': 27, 'held': false, 'quiet': true},
              },
            ),
          ),
        ),
      ),
    );
    final metrics = tester.widgetList<Metric>(find.byType(Metric)).toList();
    String value(String label) =>
        metrics.singleWhere((m) => m.label == label).value;
    expect(value('Encoder trái'), '0 xung');
    expect(value('Encoder phải'), '27 xung');
    expect(value('Giữ dừng'), 'Không');
    expect(value('Encoder đứng yên'), 'Có');
    expect(value('Lỗi ESP32'), 'Chưa được cung cấp');
    for (final label in [
      'Trước',
      'RPM trái',
      'PWM trái',
      'Pan thực tế',
      'Tín hiệu từng mắt line',
    ]) {
      expect(value(label), 'Chưa được cung cấp');
    }
    expect(tester.takeException(), isNull);
  });
  testWidgets('Only explicitly supplied extended telemetry appears', (
    tester,
  ) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: SensorMetrics(
              robot: {
                'sensors': {
                  'sonar': {'front_cm': 0, 'left_cm': null},
                  'motor': {'left_pwm': 95},
                  'line': {
                    'values': [0, 1, 1, 0],
                  },
                  'encoder': {'left_rpm': 22.5},
                },
              },
            ),
          ),
        ),
      ),
    );
    final metrics = tester.widgetList<Metric>(find.byType(Metric)).toList();
    String value(String label) =>
        metrics.singleWhere((m) => m.label == label).value;
    expect(value('Trước'), '0 cm');
    expect(value('Trái'), 'Chưa được cung cấp');
    expect(value('PWM trái'), '95');
    expect(value('PWM phải'), 'Chưa được cung cấp');
    expect(value('Mắt 4'), '0');
    expect(value('RPM trái'), '22.5 RPM');
    expect(tester.takeException(), isNull);
  });
}
