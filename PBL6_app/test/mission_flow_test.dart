import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pbl6_app/connected/mission_history.dart';
import 'package:pbl6_app/data/backend_client.dart';

class MissionFixtureApi extends BackendClient {
  String? filteredMission;
  @override
  Future<List<Map<String, dynamic>>> missions(String vehicle) async => [
    {
      'id': 'fixture-mission',
      'status': 'COMPLETED',
      'stations': ['tram_01'],
      'start_time': null,
      'end_time': null,
    },
  ];
  @override
  Future<Map<String, dynamic>> history(
    String vehicle, {
    String? cursor,
    String? mission,
  }) async {
    filteredMission = mission;
    return {
      'items': [
        {
          'id': 'fixture-image',
          'station_code': 'tram_01',
          'side': 'phai',
          'disease_name': 'TEST ONLY disease',
          'confidence': .9,
        },
      ],
      'next_cursor': null,
    };
  }

  @override
  Future<Map<String, dynamic>> detection(String vehicle, String id) async => {
    'id': id,
    'image_url': '/test-only-image',
    'disease_name': 'TEST ONLY disease',
    'confidence': .9,
    'captured_at': '2026-01-01T00:00:00Z',
    'received_at': '2026-01-01T00:00:01Z',
    'mission_id': 'fixture-mission',
    'station_code': 'tram_01',
    'side': 'phai',
    'objects': [
      {
        'class_name': 'TEST ONLY disease',
        'confidence': .9,
        'bounding_box': [0, 0, 1, 1],
      },
      {
        'class_name': 'Tomato__healthy',
        'confidence': .8,
        'bounding_box': [0, 0, 1, 1],
      },
    ],
  };
  @override
  Future<Uint8List> image(String path) async => base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==',
  );
}

void main() {
  testWidgets(
    'Mission -> station image -> detail and disease filter retain full result',
    (tester) async {
      final api = MissionFixtureApi();
      addTearDown(api.close);
      tester.view.physicalSize = const Size(480, 1800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(
        MaterialApp(
          home: MissionHistory(api: api, vehicle: 'fixture-vehicle'),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('COMPLETED · fixture-mission'));
      await tester.pumpAndSettle();
      expect(api.filteredMission, 'fixture-mission');
      expect(find.text('tram_01'), findsOneWidget);
      await tester.tap(find.text('tram_01 · phai'));
      await tester.pump();
      await tester.pump();
      // Native image codecs need real async time, not the widget test clock.
      await tester.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 150)),
      );
      await tester.pumpAndSettle();
      expect(find.text('Kết quả nhận diện'), findsOneWidget);
      expect(find.text('Tomato__healthy'), findsOneWidget);
      await tester.tap(find.byType(SwitchListTile));
      await tester.pumpAndSettle();
      expect(find.text('Tomato__healthy'), findsNothing);
      expect(find.text('TEST ONLY disease'), findsWidgets);
      await tester.tap(find.byType(SwitchListTile));
      await tester.pumpAndSettle();
      expect(find.text('Tomato__healthy'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      expect(tester.takeException(), isNull);
    },
  );
}
