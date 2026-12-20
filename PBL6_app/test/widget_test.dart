import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pbl6_app/main.dart';
import 'package:pbl6_app/design/design_app.dart';

void main() {
  testWidgets('Preview login and navigation never imply real authentication', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const OrchardPatrolApp(preview: true));
    expect(find.text('Đăng nhập'), findsOneWidget);
    expect(find.text('DESIGN DEMO'), findsOneWidget);
    await tester.tap(find.text('ĐĂNG NHẬP'));
    await tester.pumpAndSettle();
    expect(find.text('Danh sách xe'), findsOneWidget);
    expect(find.textContaining('Đang xem thiết kế'), findsOneWidget);
    await tester.tap(find.text('XEM TRẠNG THÁI'));
    await tester.pumpAndSettle();
    expect(find.text('Dashboard'), findsOneWidget);
    await tester.tap(find.text('Camera'));
    await tester.pumpAndSettle();
    expect(find.text('Camera PTZ'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('All twelve design screens are accessible at narrow width', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(360, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const OrchardPatrolApp(preview: true));
    for (final screen in DemoScreen.values) {
      await tester.tap(find.text('DESIGN DEMO'));
      await tester.pumpAndSettle();
      final choice = find.widgetWithText(ListTile, screen.title);
      await tester.scrollUntilVisible(
        choice,
        180,
        scrollable: find.byType(Scrollable).last,
      );
      await Scrollable.ensureVisible(tester.element(choice), alignment: .5);
      await tester.pumpAndSettle();
      await tester.tap(choice);
      await tester.pumpAndSettle();
      expect(
        find.byWidgetPredicate(
          (widget) =>
              widget is Text &&
              widget.data == screen.title &&
              widget.style?.fontSize == 24,
        ),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    }
  });
}
