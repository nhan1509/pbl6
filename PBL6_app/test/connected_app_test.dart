import 'package:flutter/material.dart';

import 'dart:async';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:pbl6_app/data/backend_client.dart';
import 'package:pbl6_app/main.dart';

class TestBackend extends BackendClient {
  @override
  Future<Map<String, dynamic>> robotState(String vehicle) async => {
    'online': false,
    'robot': null,
    'jobs': [],
  };
  bool rejectLogin = true;
  bool expiredHistory = false;
  @override
  Future<Map<String, dynamic>> login(String email, String password) async {
    if (rejectLogin) {
      throw const ApiException('Email hoặc mật khẩu không đúng.', status: 401);
    }
    return {'email': email, 'role': 'ADMIN'};
  }

  @override
  Future<List<Map<String, dynamic>>> vehicles() async => [
    {'id': 'vehicle', 'name': 'Xe kiểm thử', 'code': 'TEST'},
  ];
  @override
  Future<Map<String, dynamic>> history(
    String vehicle, {
    String? cursor,
    String? mission,
  }) async {
    if (expiredHistory) throw const ApiException('Expired', status: 401);
    return {'items': <Map<String, dynamic>>[], 'next_cursor': null};
  }
}

class SlowHistoryBackend extends TestBackend {
  final pending = Completer<Map<String, dynamic>>();
  @override
  Future<Map<String, dynamic>> history(
    String vehicle, {
    String? cursor,
    String? mission,
  }) => pending.future;
  @override
  Future<Uint8List> cameraFrame(String vehicle) async =>
      throw const ApiException('Camera offline', status: 503);
}

class MultipleVehicleBackend extends TestBackend {
  String? requestedVehicle;
  @override
  Future<List<Map<String, dynamic>>> vehicles() async => [
    {'id': 'first', 'name': 'Xe thứ nhất', 'code': 'ONE'},
    {'id': 'second', 'name': 'Xe thứ hai', 'code': 'TWO'},
  ];
  @override
  Future<Map<String, dynamic>> robotState(String vehicle) async {
    requestedVehicle = vehicle;
    return {'online': false, 'robot': null, 'jobs': []};
  }
}

void main() {
  testWidgets(
    'Single offline vehicle opens controls from menu without first viewing status',
    (tester) async {
      final api = TestBackend()..rejectLogin = false;
      addTearDown(api.close);
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(OrchardPatrolApp(client: api));
      await tester.enterText(find.byType(TextField).last, 'password');
      await tester.tap(find.text('ĐĂNG NHẬP'));
      await tester.pumpAndSettle();
      expect(find.text('Danh sách xe'), findsOneWidget);
      await tester.tap(find.text('MENU'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Điều khiển nhiệm vụ'));
      await tester.pumpAndSettle();
      expect(find.text('Điều khiển nhiệm vụ'), findsOneWidget);
      expect(find.text('Danh sách xe'), findsNothing);
      expect(find.text('PI OFFLINE'), findsOneWidget);
      await tester.tap(find.text('Giám sát'));
      await tester.pumpAndSettle();
      expect(find.text('Giám sát cảm biến'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Multiple offline vehicles ask selection and keep requested destination',
    (tester) async {
      final api = MultipleVehicleBackend()..rejectLogin = false;
      addTearDown(api.close);
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(OrchardPatrolApp(client: api));
      await tester.enterText(find.byType(TextField).last, 'password');
      await tester.tap(find.text('ĐĂNG NHẬP'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Giám sát'));
      await tester.pumpAndSettle();
      expect(find.text('Chọn xe để mở chức năng'), findsOneWidget);
      await tester.tap(find.text('Xe thứ hai').last);
      await tester.pumpAndSettle();
      expect(find.text('Giám sát cảm biến'), findsOneWidget);
      expect(api.requestedVehicle, 'second');
      expect(find.text('PI OFFLINE'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'Offline Pi and pending history never block fixed tabs; late error stays on old view',
    (tester) async {
      final api = SlowHistoryBackend()..rejectLogin = false;
      addTearDown(api.close);
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(OrchardPatrolApp(client: api));
      await tester.enterText(find.byType(TextField).last, 'password');
      await tester.tap(find.text('ĐĂNG NHẬP'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('XEM TRẠNG THÁI'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Lịch sử'));
      await tester.pump();
      expect(find.byType(LinearProgressIndicator), findsOneWidget);
      await tester.tap(find.text('Giám sát'));
      await tester.pumpAndSettle();
      expect(find.text('Giám sát cảm biến'), findsOneWidget);
      expect(find.byType(LinearProgressIndicator), findsNothing);
      // Long sensor content must not scroll the navigation out of view.
      expect(
        tester.getBottomRight(find.text('Camera')).dy,
        lessThanOrEqualTo(844),
      );
      await tester.tap(find.text('Camera'));
      await tester.pumpAndSettle();
      expect(find.text('Camera USB / cụm chụp lá'), findsOneWidget);
      api.pending.completeError(const ApiException('Late history failure'));
      await tester.pumpAndSettle();
      expect(find.text('Late history failure'), findsNothing);
      expect(find.text('Camera USB / cụm chụp lá'), findsOneWidget);
      await tester.tap(find.text('Điều khiển'));
      await tester.pumpAndSettle();
      expect(find.text('Điều khiển nhiệm vụ'), findsOneWidget);
      await tester.tap(find.text('Tổng quan'));
      await tester.pumpAndSettle();
      expect(find.text('Chưa nhận trạng thái từ Pi'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'Invalid login stays on login; real history has no sample values',
    (tester) async {
      final api = TestBackend();
      addTearDown(api.close);
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(OrchardPatrolApp(client: api));
      expect(find.text('DESIGN DEMO'), findsNothing);
      expect(find.text('Xem thiết kế mẫu'), findsNothing);
      await tester.enterText(find.byType(TextField).last, 'password');
      await tester.ensureVisible(find.text('ĐĂNG NHẬP').last);
      await tester.tap(find.text('ĐĂNG NHẬP').last);
      await tester.pumpAndSettle();
      expect(find.text('Email hoặc mật khẩu không đúng.'), findsOneWidget);
      expect(find.text('Danh sách xe'), findsNothing);
      api.rejectLogin = false;
      await tester.tap(find.text('ĐĂNG NHẬP').last);
      await tester.pumpAndSettle();
      expect(find.text('Xe kiểm thử'), findsOneWidget);
      await tester.tap(find.text('XEM TRẠNG THÁI'));
      await tester.pumpAndSettle();
      expect(find.text('35.2 cm'), findsNothing);
      expect(find.text('Chưa nhận trạng thái từ Pi'), findsOneWidget);
      await tester.tap(find.text('MENU'));
      await tester.pumpAndSettle();
      expect(find.text('Điều khiển thủ công'), findsNothing);
      expect(find.text('Telemetry'), findsNothing);
      expect(find.text('Cài đặt'), findsNothing);
      await tester.scrollUntilVisible(
        find.text('Lịch sử nhận diện'),
        200,
        scrollable: find.byType(Scrollable).last,
      );
      await tester.tap(find.text('Lịch sử nhận diện'));
      await tester.pumpAndSettle();
      expect(find.text('Chưa có kết quả nhận diện.'), findsOneWidget);
      api.expiredHistory = true;
      await tester.tap(find.text('LÀM MỚI'));
      await tester.pumpAndSettle();
      expect(
        find.text('Phiên đã hết hạn. Vui lòng đăng nhập lại.'),
        findsOneWidget,
      );
      expect(find.text('Đăng nhập'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
}
