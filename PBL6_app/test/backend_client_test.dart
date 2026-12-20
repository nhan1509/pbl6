import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:pbl6_app/data/backend_client.dart';

void main() {
  test(
    'Concurrent 401 responses share one refresh and retry with the new token',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final client = BackendClient(baseUrl: 'http://127.0.0.1:${server.port}');
      var refreshCount = 0;
      final subscription = server.listen((request) async {
        final path = request.uri.path;
        request.response.headers.contentType = ContentType.json;
        if (path.endsWith('/login')) {
          request.response.write(
            jsonEncode({'access_token': 'old', 'refresh_token': 'refresh'}),
          );
        } else if (path.endsWith('/me')) {
          request.response.write(
            jsonEncode({'email': 'test@example.test', 'role': 'ADMIN'}),
          );
        } else if (path.endsWith('/refresh')) {
          refreshCount++;
          await Future<void>.delayed(const Duration(milliseconds: 30));
          request.response.write(
            jsonEncode({'access_token': 'new', 'refresh_token': 'rotated'}),
          );
        } else if (path.endsWith('/vehicles')) {
          if (request.headers.value(HttpHeaders.authorizationHeader) ==
              'Bearer new') {
            request.response.write(
              jsonEncode([
                {'id': 'vehicle', 'name': 'Test', 'code': 'T'},
              ]),
            );
          } else {
            request.response.statusCode = 401;
            request.response.write(jsonEncode({'message': 'Expired'}));
          }
        } else if (path.endsWith('/logout')) {
          request.response.statusCode = 204;
        }
        await request.response.close();
      });
      try {
        await client.login('test@example.test', 'password');
        final result = await Future.wait([
          client.vehicles(),
          client.vehicles(),
        ]);
        expect(refreshCount, 1);
        expect(
          result.every((items) => items.single['id'] == 'vehicle'),
          isTrue,
        );
        await client.logout();
      } finally {
        client.close();
        await subscription.cancel();
        await server.close(force: true);
      }
    },
  );

  test(
    'Logout during token refresh cannot restore the ended session',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final client = BackendClient(baseUrl: 'http://127.0.0.1:${server.port}');
      final refreshStarted = Completer<void>();
      final finishRefresh = Completer<void>();
      final subscription = server.listen((request) async {
        final path = request.uri.path;
        request.response.headers.contentType = ContentType.json;
        if (path.endsWith('/login')) {
          request.response.write(
            jsonEncode({'access_token': 'old', 'refresh_token': 'refresh'}),
          );
        } else if (path.endsWith('/me')) {
          request.response.write(
            jsonEncode({'email': 'test@example.test', 'role': 'ADMIN'}),
          );
        } else if (path.endsWith('/refresh')) {
          refreshStarted.complete();
          await finishRefresh.future;
          request.response.write(
            jsonEncode({'access_token': 'new', 'refresh_token': 'rotated'}),
          );
        } else if (path.endsWith('/logout')) {
          request.response.statusCode = 204;
        } else {
          request.response.statusCode = 401;
          request.response.write(jsonEncode({'message': 'Expired'}));
        }
        await request.response.close();
      });
      try {
        await client.login('test@example.test', 'password');
        final pending = expectLater(
          client.vehicles(),
          throwsA(isA<ApiException>()),
        );
        await refreshStarted.future.timeout(const Duration(seconds: 5));
        await client.logout();
        finishRefresh.complete();
        await pending;
        await expectLater(client.vehicles(), throwsA(isA<ApiException>()));
      } finally {
        if (!finishRefresh.isCompleted) finishRefresh.complete();
        client.close();
        await subscription.cancel();
        await server.close(force: true);
      }
    },
  );
}
