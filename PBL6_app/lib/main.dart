import 'package:flutter/material.dart';

import 'design/design_app.dart';
import 'design/design_widgets.dart';
import 'connected/connected_app.dart';
import 'data/backend_client.dart';

void main() => runApp(const OrchardPatrolApp());

class OrchardPatrolApp extends StatelessWidget {
  const OrchardPatrolApp({super.key, this.preview = false, this.client});
  final bool preview;
  final BackendClient? client;

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'PBL6 Robot Control',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: primary,
        primary: primary,
        surface: Colors.white,
      ),
      scaffoldBackgroundColor: background,
      fontFamily: 'Roboto',
      textTheme: ThemeData.light().textTheme.apply(
        bodyColor: ink,
        displayColor: ink,
      ),
      inputDecorationTheme: const InputDecorationTheme(
        border: InputBorder.none,
        enabledBorder: InputBorder.none,
        focusedBorder: InputBorder.none,
        isDense: true,
        contentPadding: EdgeInsets.symmetric(vertical: 8),
        hintStyle: TextStyle(color: muted, fontSize: 16),
      ),
    ),
    home: preview ? const DesignPreview() : ConnectedApp(client: client),
  );
}
