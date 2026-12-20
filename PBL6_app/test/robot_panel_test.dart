import 'package:flutter/material.dart';

import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:pbl6_app/connected/robot_panel.dart';
import 'package:pbl6_app/data/backend_client.dart';

class RobotTestApi extends BackendClient {
  bool online = false;
  int cameraRequests = 0;
  @override
  Future<Uint8List> cameraFrame(String vehicle) async {
    cameraRequests++;
    throw const ApiException('No frame', status: 503);
  }

  final sent = <Map<String, dynamic>>[];
  @override
  Future<Map<String, dynamic>> robotState(String vehicle) async => {
    'online': online,
    'robot': {
      'payload': {'xe_san_sang': true, 'goc_z_da_xac_nhan': true},
    },
    'jobs': [],
  };
  @override
  Future<Map<String, dynamic>> robotCommand(
    String vehicle,
    Map<String, dynamic> command,
  ) async {
    sent.add(command);
    return {'id': 'test-job'};
  }
}

void main() {
  testWidgets(
    'Camera preview stops polling and camera actions send web payloads',
    (tester) async {
      final api = RobotTestApi()..online = true;
      addTearDown(api.close);
      tester.view.physicalSize = const Size(480, 2600);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: RobotPanel(api: api, vehicle: 'vehicle', camera: true),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(api.cameraRequests, greaterThan(0));
      await tester.ensureVisible(find.text('Toàn màn hình'));
      await tester.tap(find.text('Toàn màn hình'));
      await tester.pumpAndSettle();
      expect(find.text('Camera toàn màn hình'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Tắt xem'));
      await tester.tap(find.text('Tắt xem'));
      await tester.pumpAndSettle();
      final before = api.cameraRequests;
      await tester.pump(const Duration(seconds: 2));
      await tester.pumpAndSettle();
      expect(api.cameraRequests, before);
      expect(find.text('Đã tắt xem camera'), findsOneWidget);
      for (final entry in [(0, '7'), (1, '150'), (2, '90')]) {
        await tester.enterText(find.byType(TextField).at(entry.$1), entry.$2);
      }
      await tester.ensureVisible(find.text('ĐẶT TƯ THẾ'));
      await tester.tap(find.text('ĐẶT TƯ THẾ'));
      await tester.pumpAndSettle();
      expect(api.sent, isEmpty);
      await tester.tap(find.text('Gửi'));
      await tester.pumpAndSettle();
      expect(api.sent.single, {
        'loai': 'tu_the',
        'z': 7.0,
        'pan': 150.0,
        'tilt': 90.0,
        'tram': 'thu_tay',
        'giay': 5,
      });
      await tester.ensureVisible(find.text('CHỤP TẠI TƯ THẾ HIỆN TẠI'));
      await tester.tap(find.text('CHỤP TẠI TƯ THẾ HIỆN TẠI'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Gửi'));
      await tester.pumpAndSettle();
      expect(api.sent.last, {'loai': 'chup'});
      await tester.ensureVisible(find.text('QUÉT PHẢI → TRÁI'));
      await tester.tap(find.text('QUÉT PHẢI → TRÁI'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Gửi'));
      await tester.pumpAndSettle();
      expect(api.sent.last, {
        'loai': 'quet',
        'z': 7.0,
        'tram': 'thu_tay',
        'giay': 5,
      });
      await tester.pumpWidget(const SizedBox());
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'Offline blocks movement; online sends route only after confirmation',
    (tester) async {
      final api = RobotTestApi();
      addTearDown(api.close);
      tester.view.physicalSize = const Size(480, 1800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: RobotPanel(api: api, vehicle: 'vehicle'),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('PI OFFLINE'), findsOneWidget);
      await tester.tap(find.text('BẮT ĐẦU CHUYẾN'));
      await tester.pumpAndSettle();
      expect(api.sent, isEmpty);
      expect(find.byType(AlertDialog), findsNothing);
      api.online = true;
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
      await tester.tap(find.text('BẮT ĐẦU CHUYẾN'));
      await tester.pumpAndSettle();
      expect(api.sent, isEmpty);
      await tester.tap(find.text('Gửi'));
      await tester.pumpAndSettle();
      expect(api.sent.single['loai'], 'BAT_DAU_CHUYEN');
      expect(api.sent.single['tram'], [
        'tram_01',
        'tram_02',
        'tram_03',
        'tram_04',
        'tram_05',
        'tram_06',
      ]);
      expect(find.textContaining('Chờ Pi xác nhận'), findsOneWidget);
      await tester.ensureVisible(find.text('XÁC NHẬN GỐC Z=0'));
      await tester.tap(find.text('XÁC NHẬN GỐC Z=0'));
      await tester.pumpAndSettle();
      expect(api.sent.length, 1);
      expect(find.textContaining('đặt cụm Z đúng mốc gốc'), findsOneWidget);
      await tester.tap(find.text('Gửi'));
      await tester.pumpAndSettle();
      expect(api.sent.last, {'loai': 'home', 'xac_nhan_dat_tay': true});
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(seconds: 2));
      expect(tester.takeException(), isNull);
    },
  );
}
