import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/foundation.dart';

class ApiException implements Exception {
  const ApiException(this.message, {this.status = 0});
  final String message;
  final int status;
  @override
  String toString() => message;
}

class BackendClient {
  BackendClient({String? baseUrl})
    : base = Uri.parse(
        baseUrl ??
            const String.fromEnvironment(
              'API_BASE_URL',
              defaultValue: 'http://10.0.2.2:8000',
            ),
      );

  final Uri base;
  final HttpClient _http = HttpClient()
    ..connectionTimeout = const Duration(seconds: 10);
  String? _access;
  String? _refresh;
  Future<void>? _refreshing;
  int _session = 0;

  Future<Map<String, dynamic>> login(String email, String password) async {
    clearSession();
    final generation = _session;
    final result = await _request(
      'POST',
      '/api/v1/auth/login',
      body: {'email': email.trim(), 'password': password},
      authenticated: false,
    );
    if (generation != _session) {
      throw const ApiException('Phiên đăng nhập đã thay đổi.', status: 401);
    }
    _access = result['access_token'] as String;
    _refresh = result['refresh_token'] as String;
    return user();
  }

  Future<Map<String, dynamic>> user() async =>
      Map<String, dynamic>.from(await _request('GET', '/api/v1/auth/me'));

  Future<List<Map<String, dynamic>>> vehicles() async {
    final items = <Map<String, dynamic>>[];
    var offset = 0;
    while (true) {
      final page = List<Map<String, dynamic>>.from(
        await _request('GET', '/api/v1/vehicles?limit=100&offset=$offset'),
      );
      items.addAll(page);
      if (page.length < 100) return items;
      offset += page.length;
    }
  }

  Future<Map<String, dynamic>> createVehicle(String code, String name) async =>
      Map<String, dynamic>.from(
        await _request(
          'POST',
          '/api/v1/vehicles',
          body: {'code': code, 'name': name},
        ),
      );

  Future<Map<String, dynamic>> history(
    String vehicle, {
    String? cursor,
    String? mission,
  }) async {
    final query = Uri(
      queryParameters: {
        'limit': '20',
        'cursor': ?cursor,
        'mission_id': ?mission,
      },
    ).query;
    return Map<String, dynamic>.from(
      await _request('GET', '/api/v1/vehicles/$vehicle/ai-detections?$query'),
    );
  }

  Future<Map<String, dynamic>> detection(String vehicle, String id) async =>
      Map<String, dynamic>.from(
        await _request('GET', '/api/v1/vehicles/$vehicle/ai-detections/$id'),
      );

  Future<List<Map<String, dynamic>>> missions(String vehicle) async =>
      List<Map<String, dynamic>>.from(
        await _request('GET', '/api/v1/vehicles/$vehicle/missions'),
      );

  Future<Uint8List> image(String path) async =>
      await _request('GET', path, binary: true) as Uint8List;

  Future<Map<String, dynamic>> robotState(String vehicle) async =>
      Map<String, dynamic>.from(
        await _request('GET', '/api/trang_thai?vehicle_id=$vehicle'),
      );

  Future<Map<String, dynamic>> robotCommand(
    String vehicle,
    Map<String, dynamic> command,
  ) async => Map<String, dynamic>.from(
    await _request('POST', '/api/lenh?vehicle_id=$vehicle', body: command),
  );

  Future<Uint8List> cameraFrame(String vehicle) async {
    await _request('POST', '/api/live/xem?vehicle_id=$vehicle', body: {});
    return image('/api/live/frame?vehicle_id=$vehicle');
  }

  Future<void> logout() async {
    final generation = _session;
    try {
      await _request('POST', '/api/v1/auth/logout');
    } finally {
      if (generation == _session) clearSession();
    }
  }

  void clearSession() {
    _session++;
    _access = null;
    _refresh = null;
    _refreshing = null;
  }

  void close() {
    clearSession();
    _http.close(force: true);
  }

  Future<void> _rotate() async {
    final generation = _session;
    final refresh = _refresh;
    if (refresh == null) {
      throw const ApiException('Vui lòng đăng nhập lại.', status: 401);
    }
    final tokens = await _request(
      'POST',
      '/api/v1/auth/refresh',
      body: {'refresh_token': refresh},
      authenticated: false,
    );
    if (generation != _session) {
      throw const ApiException('Phiên đăng nhập đã kết thúc.', status: 401);
    }
    _access = tokens['access_token'] as String;
    _refresh = tokens['refresh_token'] as String;
  }

  Future<dynamic> _request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    bool authenticated = true,
    bool binary = false,
    bool retry = true,
  }) async {
    final uri = base.resolve(path);
    if (uri.origin != base.origin || (!kDebugMode && uri.scheme != 'https')) {
      throw const ApiException(
        'Cần cấu hình địa chỉ API HTTPS hợp lệ cho bản phát hành.',
      );
    }
    final generation = _session;
    final token = _access;
    try {
      final request = await _http
          .openUrl(method, uri)
          .timeout(const Duration(seconds: 15));
      request.headers.set(
        HttpHeaders.acceptHeader,
        binary ? 'image/*' : 'application/json',
      );
      if (authenticated && token != null) {
        request.headers.set(HttpHeaders.authorizationHeader, 'Bearer $token');
      }
      if (body != null) {
        request.headers.contentType = ContentType.json;
        request.write(jsonEncode(body));
      }
      final response = await request.close().timeout(
        const Duration(seconds: 30),
      );
      final bytes = await response
          .fold<BytesBuilder>(BytesBuilder(), (buffer, chunk) {
            buffer.add(chunk);
            return buffer;
          })
          .timeout(const Duration(seconds: 30));
      if (generation != _session && authenticated) {
        throw const ApiException('Phiên đăng nhập đã kết thúc.', status: 401);
      }
      if (response.statusCode == 401 &&
          authenticated &&
          retry &&
          _refresh != null) {
        // A concurrent request may already have refreshed this access token.
        if (token == _access) {
          final refreshTask = _refreshing ??= _rotate();
          try {
            await refreshTask;
          } finally {
            if (identical(_refreshing, refreshTask)) _refreshing = null;
          }
        }
        return await _request(
          method,
          path,
          body: body,
          authenticated: true,
          binary: binary,
          retry: false,
        );
      }
      if (response.statusCode >= 400) {
        var message = 'Yêu cầu thất bại (${response.statusCode}).';
        try {
          message =
              (jsonDecode(utf8.decode(bytes.toBytes())) as Map)['message']
                  as String? ??
              message;
        } on FormatException {
          /* Use the HTTP status for non-JSON responses. */
        }
        if (response.statusCode == 401 && authenticated) clearSession();
        throw ApiException(message, status: response.statusCode);
      }
      if (binary) return bytes.takeBytes();
      if (response.statusCode == 204) return null;
      return jsonDecode(utf8.decode(bytes.toBytes()));
    } on SocketException {
      throw const ApiException(
        'Không kết nối được backend. Hãy chạy start-pbl6.ps1 và thử lại.',
      );
    } on TimeoutException {
      throw const ApiException('Backend phản hồi quá lâu. Vui lòng thử lại.');
    } on HttpException {
      throw const ApiException(
        'Kết nối backend bị gián đoạn. Vui lòng thử lại.',
      );
    }
  }
}
