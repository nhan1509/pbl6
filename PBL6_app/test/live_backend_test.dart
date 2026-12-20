import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:pbl6_app/data/backend_client.dart';

void main() {
  final configFile = Platform.environment['PBL6_INTEGRATION_CONFIG'];
  test(
    'Flutter API client reads Pi uploads from real PostgreSQL backend',
    () async {
      final config = jsonDecode(File(configFile!).readAsStringSync()) as Map;
      final client = BackendClient(baseUrl: 'http://127.0.0.1:8000');
      try {
        final user = await client.login(
          config['email'] as String,
          config['password'] as String,
        );
        expect(user['role'], 'VIEWER');
        final vehicles = await client.vehicles();
        expect(vehicles, hasLength(1));
        expect(vehicles.single['id'], config['vehicle_id']);
        final state = await client.robotState(config['vehicle_id'] as String);
        expect(state['online'], false);
        expect(state['jobs'], isEmpty);
        await expectLater(
          client.robotCommand(config['vehicle_id'] as String, {'loai': 'DUNG'}),
          throwsA(isA<ApiException>().having((e) => e.status, 'status', 403)),
        );
        final history = await client.history(config['vehicle_id'] as String);
        final items = List<Map<String, dynamic>>.from(history['items'] as List);
        expect(items, hasLength(2));
        final detail = await client.detection(
          config['vehicle_id'] as String,
          items.first['id'] as String,
        );
        expect(detail['disease_name'], startsWith('INTEGRATION TEST'));
        final image = await client.image(detail['image_url'] as String);
        expect(image.take(3), [255, 216, 255]);
        await client.logout();
        await expectLater(client.vehicles(), throwsA(isA<ApiException>()));
      } finally {
        client.close();
      }
    },
    skip: configFile == null
        ? 'Run backend/tests/run_app_integration.py for the live backend test.'
        : false,
  );
}
