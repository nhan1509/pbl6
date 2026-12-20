import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../data/backend_client.dart';
import 'robot_panel.dart';
import 'annotated_leaf.dart';
import 'mission_history.dart';
import '../design/design_app.dart';
import '../design/design_widgets.dart';

class ConnectedApp extends StatefulWidget {
  const ConnectedApp({super.key, this.client});
  final BackendClient? client;

  @override
  State<ConnectedApp> createState() => _ConnectedAppState();
}

class _ConnectedAppState extends State<ConnectedApp> {
  late final BackendClient _api = widget.client ?? BackendClient();
  final _email = TextEditingController(
    text: const String.fromEnvironment('LOGIN_EMAIL', defaultValue: 'admin'),
  );
  final _password = TextEditingController();
  DemoScreen _screen = DemoScreen.login;
  Map<String, dynamic>? _user;
  Map<String, dynamic>? _vehicle;
  List<Map<String, dynamic>> _vehicles = [];
  List<Map<String, dynamic>> _results = [];
  String? _cursor;
  String? _error;
  bool _busy = false;
  bool _loggingOut = false;
  int _generation = 0;

  @override
  void dispose() {
    _generation++;
    _email.dispose();
    _password.dispose();
    if (widget.client == null) _api.close();
    super.dispose();
  }

  bool _current(int generation) => mounted && generation == _generation;

  Future<void> _run(Future<void> Function(int) task) async {
    if (_busy) return;
    final generation = _generation;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await task(generation);
    } on ApiException catch (error) {
      if (!_current(generation)) return;
      setState(() {
        _error = error.message;
        if (error.status == 401 && _user != null) {
          _reset();
          _error = 'Phiên đã hết hạn. Vui lòng đăng nhập lại.';
        }
      });
    } catch (_) {
      if (_current(generation)) {
        setState(() => _error = 'Không thể tải dữ liệu. Vui lòng thử lại.');
      }
    } finally {
      if (mounted && generation == _generation) setState(() => _busy = false);
    }
  }

  void _reset() {
    _generation++;
    _api.clearSession();
    _user = null;
    _vehicle = null;
    _vehicles = [];
    _results = [];
    _cursor = null;
    _screen = DemoScreen.login;
    _password.clear();
    _busy = false;
  }

  Future<void> _login() => _run((generation) async {
    if (_email.text.trim().isEmpty || _password.text.isEmpty) {
      throw const ApiException('Nhập tài khoản và mật khẩu để đăng nhập.');
    }
    FocusManager.instance.primaryFocus?.unfocus();
    final user = await _api.login(_email.text, _password.text);
    if (!_current(generation)) return;
    setState(() {
      _user = user;
      _password.clear();
      _screen = DemoScreen.vehicles;
    });
    final vehicles = await _api.vehicles();
    if (_current(generation)) setState(() => _acceptVehicles(vehicles));
  });

  Future<void> _loadVehicles() => _run((generation) async {
    final vehicles = await _api.vehicles();
    if (_current(generation)) setState(() => _acceptVehicles(vehicles));
  });

  void _acceptVehicles(List<Map<String, dynamic>> vehicles) {
    _vehicles = vehicles;
    if (_vehicle == null && vehicles.length == 1) {
      _vehicle = vehicles.single;
    }
  }

  Future<void> _loadHistory({bool more = false}) => _run((generation) async {
    final vehicle = _vehicle;
    if (vehicle == null) return;
    final page = await _api.history(
      vehicle['id'] as String,
      cursor: more ? _cursor : null,
    );
    if (!_current(generation)) return;
    setState(() {
      final rows = List<Map<String, dynamic>>.from(page['items'] as List);
      _results = more ? [..._results, ...rows] : rows;
      _cursor = page['next_cursor'] as String?;
    });
  });

  Future<void> _open(DemoScreen screen) async {
    if (_loggingOut || _user == null) return;
    if (screen == DemoScreen.login) {
      _logout();
      return;
    }
    if (screen != DemoScreen.vehicles &&
        screen != DemoScreen.account &&
        _vehicle == null) {
      if (_vehicles.length == 1) {
        _vehicle = _vehicles.single;
      } else if (_vehicles.isNotEmpty) {
        final selected = await showModalBottomSheet<Map<String, dynamic>>(
          context: context,
          showDragHandle: true,
          builder: (sheetContext) => SafeArea(
            child: ListView(
              shrinkWrap: true,
              children: [
                const ListTile(title: Text('Chọn xe để mở chức năng')),
                for (final vehicle in _vehicles)
                  ListTile(
                    title: Text(vehicle['name'] as String),
                    subtitle: Text(vehicle['code'] as String),
                    onTap: () => Navigator.pop(sheetContext, vehicle),
                  ),
              ],
            ),
          ),
        );
        if (!mounted || selected == null || _user == null) return;
        _vehicle = selected;
      } else {
        setState(
          () => _error = 'Chưa có xe được cấp quyền. Hãy tải lại danh sách xe.',
        );
        return;
      }
    }
    setState(() {
      // Navigation supersedes the old view's request, without ending the
      // authenticated session. Late results/errors cannot change this screen.
      _generation++;
      _busy = false;
      _screen = screen;
      _error = null;
    });
    if (screen == DemoScreen.history) _loadHistory();
    if (screen == DemoScreen.vehicles) _loadVehicles();
  }

  Future<void> _logout() async {
    if (_loggingOut) return;
    setState(() {
      _generation++;
      _busy = false;
      _loggingOut = true;
    });
    try {
      await _run((generation) async {
        try {
          await _api.logout();
        } finally {
          if (_current(generation)) setState(_reset);
        }
      });
    } finally {
      if (mounted) setState(() => _loggingOut = false);
    }
  }

  Future<void> _createVehicle() async {
    var code = '';
    var name = '';
    final save = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Thêm xe'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              onChanged: (value) => code = value,
              decoration: const InputDecoration(
                labelText: 'Mã xe, ví dụ PBL6-01',
              ),
            ),
            TextField(
              onChanged: (value) => name = value,
              decoration: const InputDecoration(labelText: 'Tên xe'),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Hủy'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            child: const Text('Lưu'),
          ),
        ],
      ),
    );
    final codeValue = code.trim();
    final nameValue = name.trim();
    if (!mounted || save != true) return;
    await _run((generation) async {
      if (codeValue.isEmpty || nameValue.isEmpty) {
        throw const ApiException('Cần nhập mã và tên xe.');
      }
      await _api.createVehicle(codeValue, nameValue);
      final vehicles = await _api.vehicles();
      if (_current(generation)) setState(() => _acceptVehicles(vehicles));
    });
  }

  void _menu() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(
        child: SizedBox(
          height: MediaQuery.sizeOf(context).height * .7,
          child: ListView(
            children: [
              for (final screen in const [
                DemoScreen.vehicles,
                DemoScreen.dashboard,
                DemoScreen.auto,
                DemoScreen.sensors,
                DemoScreen.camera,
                DemoScreen.history,
                DemoScreen.account,
              ])
                ListTile(
                  title: Text(
                    screen == DemoScreen.history
                        ? 'Lịch sử nhận diện'
                        : screen == DemoScreen.camera
                        ? 'Camera USB / cụm chụp lá'
                        : screen == DemoScreen.sensors
                        ? 'Giám sát cảm biến'
                        : screen == DemoScreen.auto
                        ? 'Điều khiển nhiệm vụ'
                        : screen.title,
                  ),
                  selected: screen == _screen,
                  onTap: () {
                    Navigator.pop(sheetContext);
                    _open(screen);
                  },
                ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    bottomNavigationBar:
        _user != null && (_vehicle != null || _vehicles.isNotEmpty)
        ? SafeArea(
            top: false,
            child: Center(
              heightFactor: 1,
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 480),
                child: _navigation(),
              ),
            ),
          )
        : null,
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 480),
          child: ListView(
            key: ValueKey(_screen),
            padding: const EdgeInsets.fromLTRB(24, 28, 24, 24),
            children: [
              FittedBox(
                fit: BoxFit.scaleDown,
                alignment: Alignment.centerLeft,
                child: Row(
                  children: [
                    const Text(
                      'PBL6',
                      style: TextStyle(
                        color: primary,
                        fontSize: 18,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(width: 16),
                    const Text(
                      'ROBOT CONTROL',
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    if (_user != null) const SizedBox(width: 16),
                    if (_user != null)
                      InkWell(
                        onTap: _user != null && !_loggingOut ? _menu : null,
                        child: DesignBadge(
                          _user == null ? 'ĐĂNG NHẬP' : 'MENU',
                        ),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              Text(
                _screen == DemoScreen.history
                    ? 'Lịch sử nhận diện'
                    : _screen == DemoScreen.camera
                    ? 'Camera USB / cụm chụp lá'
                    : _screen == DemoScreen.sensors
                    ? 'Giám sát cảm biến'
                    : _screen == DemoScreen.auto
                    ? 'Điều khiển nhiệm vụ'
                    : _screen.title,
                style: const TextStyle(
                  fontSize: 24,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 14),
              Text(
                _vehicle == null
                    ? 'Xe kiểm tra vườn cây và nhận diện bệnh lá'
                    : '${_vehicle!['name']} • Raspberry Pi 4 + ESP32',
                style: const TextStyle(color: muted, fontSize: 12),
              ),
              const SizedBox(height: 16),
              if (_busy)
                const Padding(
                  padding: EdgeInsets.only(bottom: 16),
                  child: LinearProgressIndicator(),
                ),
              if (_error != null)
                DesignCard(
                  children: [
                    Text(_error!, style: const TextStyle(color: danger)),
                    if (_user != null)
                      TextButton(
                        onPressed: _busy ? null : () => _open(_screen),
                        child: const Text('Thử lại'),
                      ),
                  ],
                ),
              ..._content(),
            ],
          ),
        ),
      ),
    ),
  );

  Widget _navigation() => Container(
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(14),
    ),
    child: Row(
      children: [
        _nav('Tổng quan', DemoScreen.dashboard),
        _nav('Điều khiển', DemoScreen.auto),
        _nav('Giám sát', DemoScreen.sensors),
        _nav('Camera', DemoScreen.camera),
        _nav('Lịch sử', DemoScreen.history),
      ],
    ),
  );

  Widget _nav(String label, DemoScreen screen) => Expanded(
    child: TextButton(
      style: TextButton.styleFrom(
        foregroundColor: _screen == screen ? primary : muted,
        padding: EdgeInsets.zero,
        textStyle: const TextStyle(fontSize: 10),
      ),
      onPressed: _loggingOut ? null : () => _open(screen),
      child: Text(label),
    ),
  );

  List<Widget> _content() {
    switch (_screen) {
      case DemoScreen.login:
        return [
          Container(
            padding: const EdgeInsets.all(16),
            margin: const EdgeInsets.only(bottom: 16),
            decoration: BoxDecoration(
              color: paleBlue,
              borderRadius: BorderRadius.circular(20),
            ),
            child: const Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Quản lý xe tự hành',
                  style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700),
                ),
                SizedBox(height: 10),
                Text(
                  'Đăng nhập để kết nối hệ thống',
                  style: TextStyle(color: muted, fontSize: 13),
                ),
              ],
            ),
          ),
          DesignCard(
            children: [
              const Text(
                'Tài khoản',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
              ),
              TextField(
                controller: _email,
                enabled: !_busy,
                keyboardType: TextInputType.text,
                autofillHints: const [AutofillHints.username],
                decoration: const InputDecoration(hintText: 'Tài khoản'),
              ),
              const SizedBox(height: 6),
              const Text(
                'Mật khẩu',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
              ),
              TextField(
                controller: _password,
                enabled: !_busy,
                obscureText: true,
                autofillHints: const [AutofillHints.password],
                onSubmitted: (_) {
                  if (!_busy) _login();
                },
                decoration: const InputDecoration(hintText: 'Mật khẩu'),
              ),
            ],
          ),
          DesignButton('ĐĂNG NHẬP', onPressed: _busy ? null : _login),
        ];
      case DemoScreen.vehicles:
        return [
          DesignButton(
            'LÀM MỚI DANH SÁCH',
            onPressed: _busy ? null : _loadVehicles,
          ),
          const SizedBox(height: 16),
          if (!_busy && _vehicles.isEmpty)
            const DesignCard(
              children: [
                Text('Chưa có xe được cấp quyền.'),
                SizedBox(height: 8),
                Text(
                  'Quản trị viên có thể thêm xe và cấp quyền cho tài khoản.',
                  style: TextStyle(color: muted),
                ),
              ],
            ),
          for (final vehicle in _vehicles)
            DesignCard(
              children: [
                Text(
                  vehicle['name'] as String,
                  style: const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 10),
                Text(
                  vehicle['code'] as String,
                  style: const TextStyle(color: muted),
                ),
                const SizedBox(height: 10),
                PiConnectionBadge(
                  key: ValueKey(vehicle['id']),
                  api: _api,
                  vehicle: vehicle['id'] as String,
                ),
                const SizedBox(height: 12),
                DesignButton(
                  'XEM TRẠNG THÁI',
                  onPressed: _busy
                      ? null
                      : () {
                          setState(() {
                            _vehicle = vehicle;
                            _results = [];
                            _cursor = null;
                            _screen = DemoScreen.dashboard;
                          });
                        },
                ),
              ],
            ),
          if (_user?['role'] == 'ADMIN')
            DesignButton('THÊM XE', onPressed: _busy ? null : _createVehicle),
          const SizedBox(height: 16),
          TextButton(
            onPressed: _busy ? null : () => _open(DemoScreen.account),
            child: const Text('Tài khoản'),
          ),
        ];
      case DemoScreen.dashboard:
        return [
          RobotPanel(
            key: ValueKey('dashboard-${_vehicle!['id']}'),
            controls: false,
            api: _api,
            vehicle: _vehicle!['id'] as String,
          ),
          TextButton(
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute<void>(
                builder: (_) => MissionHistory(
                  api: _api,
                  vehicle: _vehicle!['id'] as String,
                ),
              ),
            ),
            child: const Text('Lịch sử chuyến'),
          ),
          DesignButton(
            'XEM KẾT QUẢ NHẬN DIỆN',
            onPressed: () => _open(DemoScreen.history),
          ),
          const SizedBox(height: 16),
        ];
      case DemoScreen.history:
        return [
          DesignButton(
            'LÀM MỚI',
            onPressed: _busy ? null : () => _loadHistory(),
          ),
          const SizedBox(height: 16),
          if (!_busy && _results.isEmpty && _error == null)
            const DesignCard(
              children: [
                Icon(Icons.eco_outlined, color: primary, size: 40),
                SizedBox(height: 12),
                Text('Chưa có kết quả nhận diện.'),
                SizedBox(height: 8),
                Text(
                  'Khi Raspberry Pi gửi ảnh và kết quả lên server, dữ liệu sẽ hiển thị tại đây.',
                  style: TextStyle(color: muted),
                ),
              ],
            ),
          for (final result in _results)
            DesignCard(
              children: [
                ProtectedImage(api: _api, path: result['image_url'] as String),
                const SizedBox(height: 12),
                Text(
                  result['disease_name'] as String,
                  style: const TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                Metric('Độ tin cậy', confidenceText(result['confidence'])),
                Metric(
                  'Chuyến',
                  result['mission_id']?.toString() ?? 'Dữ liệu cũ / chụp riêng',
                ),
                Metric(
                  'Trạm / Bên',
                  '${result['station_code'] ?? '—'} / ${result['side'] ?? '—'}',
                ),
                Metric('Chụp lúc', timeText(result['captured_at'] as String)),
                TextButton(
                  onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute<void>(
                      builder: (_) => DetectionDetail(
                        api: _api,
                        vehicle: _vehicle!['id'] as String,
                        id: result['id'] as String,
                      ),
                    ),
                  ),
                  child: const Text('Xem chi tiết'),
                ),
              ],
            ),
          if (_cursor != null)
            DesignButton(
              'TẢI THÊM',
              onPressed: _busy ? null : () => _loadHistory(more: true),
            ),
          const SizedBox(height: 16),
        ];
      case DemoScreen.account:
        return [
          DesignCard(
            children: [
              Text(
                _user?['email'] as String? ?? '',
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 12),
              DesignBadge(_user?['role'] as String? ?? ''),
            ],
          ),
          DesignCard(
            children: [
              const Metric('API', 'Đã xác thực'),
              if (_vehicle != null)
                PiConnectionBadge(api: _api, vehicle: _vehicle!['id'] as String)
              else
                const Metric('Raspberry Pi', 'Chọn xe để xem kết nối'),
            ],
          ),
          DesignButton(
            'ĐĂNG XUẤT',
            onPressed: _busy ? null : _logout,
            fill: const Color(0xFFFFE1E3),
            textColor: danger,
          ),
          const SizedBox(height: 16),
          TextButton(
            onPressed: _busy ? null : () => _open(DemoScreen.vehicles),
            child: const Text('Danh sách xe'),
          ),
        ];
      case DemoScreen.auto:
        return [
          RobotPanel(
            key: ValueKey('auto-${_vehicle!['id']}'),
            api: _api,
            vehicle: _vehicle!['id'] as String,
          ),
        ];
      case DemoScreen.camera:
        return [
          RobotPanel(
            key: ValueKey('camera-${_vehicle!['id']}'),
            onHistory: () => _open(DemoScreen.history),
            api: _api,
            vehicle: _vehicle!['id'] as String,
            camera: true,
          ),
        ];
      case DemoScreen.sensors:
        return [
          RobotPanel(
            api: _api,
            vehicle: _vehicle!['id'] as String,
            controls: false,
            sensors: true,
          ),
        ];
      case DemoScreen.manual:
      case DemoScreen.telemetry:
      case DemoScreen.alerts:
      case DemoScreen.settings:
        return [];
    }
  }
}

String confidenceText(dynamic value) => value == null
    ? 'Chưa cung cấp'
    : '${((value as num) * 100).toStringAsFixed(1)}%';

String timeText(String value) {
  final date = DateTime.parse(value).toLocal();
  String two(int number) => number.toString().padLeft(2, '0');
  return '${two(date.day)}/${two(date.month)}/${date.year} ${two(date.hour)}:${two(date.minute)}';
}

class ProtectedImage extends StatefulWidget {
  const ProtectedImage({required this.api, required this.path, super.key});
  final BackendClient api;
  final String path;
  @override
  State<ProtectedImage> createState() => _ProtectedImageState();
}

class _ProtectedImageState extends State<ProtectedImage> {
  late Future<Uint8List> _image = widget.api.image(widget.path);
  @override
  void didUpdateWidget(covariant ProtectedImage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.path != widget.path || oldWidget.api != widget.api) {
      _image = widget.api.image(widget.path);
    }
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<Uint8List>(
    future: _image,
    builder: (context, snapshot) {
      if (snapshot.hasData) {
        return ClipRRect(
          borderRadius: BorderRadius.circular(12),
          child: Image.memory(
            snapshot.data!,
            height: 180,
            width: double.infinity,
            fit: BoxFit.cover,
            errorBuilder: (_, _, _) => const Text('Không đọc được ảnh.'),
          ),
        );
      }
      if (snapshot.hasError) {
        return TextButton(
          onPressed: () =>
              setState(() => _image = widget.api.image(widget.path)),
          child: const Text('Ảnh chưa tải được · Thử lại'),
        );
      }
      return const SizedBox(
        height: 90,
        child: Center(child: CircularProgressIndicator()),
      );
    },
  );
}

class DetectionDetail extends StatefulWidget {
  const DetectionDetail({
    required this.api,
    required this.vehicle,
    required this.id,
    super.key,
  });
  final BackendClient api;
  final String vehicle;
  final String id;
  @override
  State<DetectionDetail> createState() => _DetectionDetailState();
}

class _DetectionDetailState extends State<DetectionDetail> {
  bool _diseaseOnly = false;
  late Future<Map<String, dynamic>> _data = widget.api.detection(
    widget.vehicle,
    widget.id,
  );
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Kết quả nhận diện')),
    body: FutureBuilder<Map<String, dynamic>>(
      future: _data,
      builder: (context, snapshot) {
        if (snapshot.hasError) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(snapshot.error.toString(), textAlign: TextAlign.center),
                TextButton(
                  onPressed: () => setState(
                    () =>
                        _data = widget.api.detection(widget.vehicle, widget.id),
                  ),
                  child: const Text('Thử lại'),
                ),
              ],
            ),
          );
        }
        if (!snapshot.hasData) {
          return const Center(child: CircularProgressIndicator());
        }
        final result = snapshot.data!;
        final objects = (result['objects'] as List? ?? [])
            .where((o) => !_diseaseOnly || o['class_name'] != 'Tomato__healthy')
            .toList();
        return ListView(
          padding: const EdgeInsets.all(24),
          children: [
            DesignCard(
              children: [
                SwitchListTile(
                  title: const Text('Chỉ hiện đối tượng bệnh'),
                  value: _diseaseOnly,
                  onChanged: (value) => setState(() => _diseaseOnly = value),
                ),
                AnnotatedLeaf(
                  api: widget.api,
                  path: result['image_url'] as String,
                  objects: objects,
                ),
                if (objects.isEmpty)
                  const Text(
                    'Không có đối tượng phù hợp để hiển thị. Kết quả trống không khẳng định lá khỏe.',
                  ),
                for (final object in objects)
                  ListTile(
                    title: Text(object['class_name'] as String),
                    subtitle: Text(
                      '${confidenceText(object['confidence'])} · bbox: ${object['bounding_box'] ?? 'Chưa có dữ liệu'}',
                    ),
                  ),
                if (result['model'] != null)
                  Metric(
                    'Model',
                    '${result['model']['name']} · ${result['model']['version']}',
                  ),
                if (result['inference_ms'] != null)
                  Metric('Thời gian suy luận', '${result['inference_ms']} ms'),
                const SizedBox(height: 16),
                Text(
                  result['disease_name'] as String,
                  style: const TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                Metric('Độ tin cậy', confidenceText(result['confidence'])),
                Metric(
                  'Chuyến',
                  result['mission_id']?.toString() ?? 'Dữ liệu cũ / chụp riêng',
                ),
                Metric(
                  'Trạm / Bên',
                  '${result['station_code'] ?? '—'} / ${result['side'] ?? '—'}',
                ),
                Metric('Chụp lúc', timeText(result['captured_at'] as String)),
                Metric(
                  'Server nhận lúc',
                  timeText(result['received_at'] as String),
                ),
                SelectableText(
                  'ID ${result['id']}',
                  style: const TextStyle(color: muted, fontSize: 11),
                ),
              ],
            ),
          ],
        );
      },
    ),
  );
}
