import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../data/backend_client.dart';
import '../design/design_widgets.dart';
import 'sensor_metrics.dart';

class PiConnectionBadge extends StatefulWidget {
  const PiConnectionBadge({
    super.key,
    required this.api,
    required this.vehicle,
  });
  final BackendClient api;
  final String vehicle;
  @override
  State<PiConnectionBadge> createState() => _PiConnectionBadgeState();
}

class _PiConnectionBadgeState extends State<PiConnectionBadge> {
  Timer? _timer;
  bool _loading = false;
  bool? _online;
  String? _error;
  DateTime? _received;
  @override
  void initState() {
    super.initState();
    _load();
    _timer = Timer.periodic(const Duration(seconds: 2), (_) {
      if (mounted &&
          _received != null &&
          DateTime.now().difference(_received!).inSeconds > 5) {
        setState(() => _online = false);
      }
      _load();
    });
  }

  Future<void> _load() async {
    if (_loading) return;
    _loading = true;
    try {
      final data = await widget.api.robotState(widget.vehicle);
      if (mounted) {
        setState(() {
          _online = data['online'] == true;
          _received = DateTime.now();
          _error = null;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _online = false;
          _error = 'Không tải được trạng thái Pi';
        });
      }
    } finally {
      _loading = false;
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => DesignBadge(
    _error ??
        (_online == null
            ? 'Đang kiểm tra Pi'
            : _online!
            ? 'PI ONLINE'
            : 'PI OFFLINE'),
    color: _online == true ? Colors.green : muted,
    fill: background,
  );
}

class RobotPanel extends StatefulWidget {
  const RobotPanel({
    super.key,
    required this.api,
    required this.vehicle,
    this.controls = true,
    this.sensors = false,
    this.onHistory,
    this.camera = false,
    this.fullscreen = false,
  });
  final BackendClient api;
  final String vehicle;
  final bool controls;
  final bool sensors;
  final VoidCallback? onHistory;
  final bool camera;
  final bool fullscreen;
  @override
  State<RobotPanel> createState() => _RobotPanelState();
}

class _RobotPanelState extends State<RobotPanel> with WidgetsBindingObserver {
  final _z = TextEditingController(text: '0');
  final _poseZ = TextEditingController();
  final _pan = TextEditingController();
  final _tilt = TextEditingController();
  bool _watching = true;
  final _stations = TextEditingController(
    text: 'tram_01,tram_02,tram_03,tram_04,tram_05,tram_06',
  );
  Timer? _timer;
  Map<String, dynamic>? _state;
  Uint8List? _frame;
  DateTime? _frameAt;
  DateTime? _stateAt;
  String? _error;
  String? _notice;
  bool _polling = false, _sending = false, _active = true;
  int _generation = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _poll();
    _timer = Timer.periodic(
      Duration(milliseconds: widget.camera ? 250 : 1000),
      (_) {
        if (mounted &&
            _active &&
            ((_frameAt != null &&
                    DateTime.now().difference(_frameAt!).inSeconds >= 3) ||
                (_stateAt != null &&
                    DateTime.now().difference(_stateAt!).inSeconds > 5))) {
          setState(() {
            if (_frameAt != null &&
                DateTime.now().difference(_frameAt!).inSeconds >= 3) {
              _frame = null;
            }
          });
        }
        _poll();
      },
    );
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _active = state == AppLifecycleState.resumed;
    if (!_active) {
      _generation++;
      _frame = null;
    } else {
      _poll();
    }
  }

  @override
  void dispose() {
    _generation++;
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    _stations.dispose();
    _z.dispose();
    _poseZ.dispose();
    _pan.dispose();
    _tilt.dispose();
    super.dispose();
  }

  bool get _online =>
      _state?['online'] == true &&
      _error == null &&
      _stateAt != null &&
      DateTime.now().difference(_stateAt!).inSeconds <= 5;

  Future<void> _fullscreen() async {
    _active = false;
    _generation++;
    await Navigator.push(
      context,
      MaterialPageRoute<void>(
        builder: (_) => Scaffold(
          backgroundColor: Colors.black,
          appBar: AppBar(title: const Text('Camera toàn màn hình')),
          body: Center(
            child: RobotPanel(
              api: widget.api,
              vehicle: widget.vehicle,
              camera: true,
              fullscreen: true,
            ),
          ),
        ),
      ),
    );
    if (mounted) {
      _active = true;
      _poll();
    }
  }

  Future<void> _poll() async {
    if (_polling || !_active) return;
    _polling = true;
    final generation = _generation;
    try {
      final state = await widget.api.robotState(widget.vehicle);
      final fetchedAt = DateTime.now();
      Uint8List? frame;
      if (widget.camera && _watching) {
        try {
          frame = await widget.api.cameraFrame(widget.vehicle);
        } on ApiException catch (e) {
          if (e.status != 503) rethrow;
        }
      }
      if (mounted && generation == _generation) {
        setState(() {
          _state = state;
          _stateAt = fetchedAt;
          _frame = frame;
          _frameAt = frame == null ? null : DateTime.now();
          _error = null;
        });
      }
    } catch (e) {
      if (mounted && generation == _generation) {
        setState(() {
          _error = e.toString();
          _frame = null;
        });
      }
    } finally {
      _polling = false;
    }
  }

  Future<void> _send(String kind) async {
    final stop = kind == 'DUNG' || kind == 'TAM_DUNG';
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(stop ? 'Gửi yêu cầu dừng?' : 'Gửi lệnh cho xe?'),
        content: Text(
          kind == 'home'
              ? 'Chỉ xác nhận khi bạn đã đặt cụm Z đúng mốc gốc thực tế. Lệnh này xác nhận Z=0, không tự tìm gốc.'
              : kind == 'BAT_DAU_CHUYEN'
              ? 'Xe sẽ bắt đầu chuyến theo danh sách trạm. Tuyến phải khớp cấu hình trên Pi.'
              : 'Lệnh chỉ được xác nhận khi Pi phản hồi. Dừng qua mạng phụ thuộc kết nối, không thay thế nút dừng trên xe.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Hủy'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Gửi'),
          ),
        ],
      ),
    );
    if (!mounted || confirmed != true) return;
    setState(() {
      _sending = true;
      _notice = null;
    });
    try {
      final command = <String, dynamic>{'loai': kind};
      if (kind == 'home') command['xac_nhan_dat_tay'] = true;
      if (kind == 'DAT_Z_QUET') {
        final z = double.tryParse(_z.text);
        if (z == null || !z.isFinite || z < 0) {
          throw const ApiException('Chiều cao Z không hợp lệ.');
        }
        command['z'] = z;
      }
      if (['tu_the', 'quet'].contains(kind)) {
        final z = double.tryParse(_poseZ.text);
        if (z == null || !z.isFinite || z < 0) {
          throw const ApiException('Nhập Z mục tiêu hợp lệ.');
        }
        final robot = _decode((_state?['robot'] as Map?)?['payload']);
        if (robot['z_max_mm'] is num && z > (robot['z_max_mm'] as num)) {
          throw const ApiException('Z vượt giới hạn Pi cung cấp.');
        }
        command.addAll({'z': z, 'tram': 'thu_tay', 'giay': 5});
        if (kind != 'quet') {
          final pan = double.tryParse(_pan.text),
              tilt = double.tryParse(_tilt.text);
          if (pan == null || tilt == null || !pan.isFinite || !tilt.isFinite) {
            throw const ApiException('Nhập Pan và Tilt mục tiêu hợp lệ.');
          }
          command.addAll({'pan': pan, 'tilt': tilt});
        }
      }
      if (kind == 'BAT_DAU_CHUYEN') {
        final stations = _stations.text
            .split(',')
            .map((s) => s.trim())
            .where((s) => s.isNotEmpty)
            .toList();
        if (stations.isEmpty) {
          throw const ApiException('Cần nhập danh sách trạm.');
        }
        command['tram'] = stations;
      }
      final result = await widget.api.robotCommand(widget.vehicle, command);
      if (mounted) {
        setState(
          () => _notice = 'Đã gửi yêu cầu ${result['id']}. Chờ Pi xác nhận.',
        );
      }
      await _poll();
    } catch (e) {
      if (mounted) setState(() => _notice = e.toString());
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Map<String, dynamic> _decode(dynamic value) {
    if (value is Map) return Map<String, dynamic>.from(value);
    try {
      return Map<String, dynamic>.from(jsonDecode(value as String) as Map);
    } catch (_) {
      return {};
    }
  }

  Widget _picture() => AspectRatio(
    aspectRatio: 4 / 3,
    child: ColoredBox(
      color: const Color(0xFF1D324D),
      child:
          _frame != null &&
              _frameAt != null &&
              DateTime.now().difference(_frameAt!).inSeconds < 3
          ? Image.memory(
              _frame!,
              fit: BoxFit.contain,
              gaplessPlayback: true,
              errorBuilder: (_, _, _) => const Center(
                child: Text(
                  'Không đọc được ảnh camera',
                  style: TextStyle(color: Colors.white),
                ),
              ),
            )
          : Center(
              child: Text(
                _watching
                    ? 'Chưa có ảnh camera mới từ Pi'
                    : 'Đã tắt xem camera',
                style: TextStyle(color: Colors.white),
              ),
            ),
    ),
  );

  Widget _jobsCard() => DesignCard(
    children: [
      const Text('Lệnh gần đây', style: TextStyle(fontWeight: FontWeight.w600)),
      if ((_state?['jobs'] as List? ?? []).isEmpty) const Text('Chưa có lệnh.'),
      for (final job in (_state?['jobs'] as List? ?? []).take(10)) ...[
        const Divider(),
        Text(
          '${robotLabel(_decode(job['payload'])['loai'] ?? 'Kết quả nhận diện')} · ${robotLabel(job['state'])}',
        ),
        if (job['result'] != null)
          Text(
            _decode(job['result'])['loi']?.toString() ??
                'Đã nhận phản hồi từ xe',
            style: const TextStyle(fontSize: 12),
          ),
      ],
    ],
  );

  @override
  Widget build(BuildContext context) {
    if (widget.fullscreen) return _picture();
    final robot = _decode((_state?['robot'] as Map?)?['payload']);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        DesignCard(
          children: [
            DesignBadge(
              _online ? 'PI ONLINE' : 'PI OFFLINE',
              color: _online ? Colors.green : muted,
            ),
            const SizedBox(height: 12),
            Text(
              robot['trang_thai'] == null
                  ? 'Chưa nhận trạng thái từ Pi'
                  : robotLabel(robot['trang_thai']),
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            if (!_online && robot.isNotEmpty)
              const Text(
                'Trạng thái cũ — không phản ánh xe hiện tại.',
                style: TextStyle(color: danger),
              ),
            if (_error != null)
              Text(_error!, style: const TextStyle(color: danger)),
            Metric(
              'Trạm hiện tại',
              robot['tram']?.toString() ?? 'Chưa tới trạm',
            ),
            Metric(
              'Chuyến',
              robot['ma_chuyen']?.toString() ?? 'Chưa có chuyến',
            ),
            Metric(
              'ESP32',
              robot['esp32'] == null
                  ? 'Chưa có phản hồi'
                  : 'Đã nhận trạng thái',
            ),
            Metric(
              'Giữ dừng / encoder đứng yên',
              '${(robot['esp32'] as Map?)?['held'] ?? '—'} / ${(robot['esp32'] as Map?)?['quiet'] ?? '—'}',
            ),
            Metric(
              'Gốc Z',
              robot['goc_z_da_xac_nhan'] == true
                  ? 'Đã xác nhận'
                  : 'Chưa xác nhận',
            ),
            Metric(
              'Z quét tiếp theo',
              '${robot['z_quet_ke_tiep_mm'] ?? '—'} mm',
            ),
            Metric(
              'Hiệu chỉnh xe',
              robot['da_hieu_chinh'] == true
                  ? 'Đã hiệu chỉnh'
                  : 'Chưa xác nhận hiệu chỉnh',
            ),
            const SizedBox(height: 8),
            const Text(
              'START → chạy tới trạm → giữ dừng → chụp phải / trái → trạm tiếp → END',
              style: TextStyle(color: muted),
            ),
          ],
        ),
        if (widget.sensors) SensorMetrics(robot: robot),
        if (widget.camera) ...[
          _picture(),
          Row(
            children: [
              TextButton(
                onPressed: _watching
                    ? null
                    : () {
                        setState(() {
                          _generation++;
                          _watching = true;
                        });
                        _poll();
                      },
                child: const Text('Bật xem'),
              ),
              TextButton(
                onPressed: !_watching
                    ? null
                    : () {
                        setState(() {
                          _generation++;
                          _watching = false;
                          _frame = null;
                          _frameAt = null;
                        });
                      },
                child: const Text('Tắt xem'),
              ),
            ],
          ),
          TextButton.icon(
            onPressed: _watching ? _fullscreen : null,
            icon: const Icon(Icons.fullscreen),
            label: const Text('Toàn màn hình'),
          ),
          const Text(
            'Camera USB trên xe. Hình ảnh có thể tạm dừng trong lúc chụp và nhận diện lá.',
            style: TextStyle(color: muted),
          ),
          DesignCard(
            children: [
              const Text(
                'Tư thế mục tiêu của cụm camera',
                style: TextStyle(fontWeight: FontWeight.w600),
              ),
              const Text(
                'Ô nhập là yêu cầu điều khiển, không phải góc hoặc vị trí đo thực tế. Pi kiểm tra giới hạn cấu hình.',
                style: TextStyle(color: muted, fontSize: 12),
              ),
              TextField(
                controller: _poseZ,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Z mục tiêu (mm)'),
              ),
              TextField(
                controller: _pan,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                  labelText: 'Pan mục tiêu (độ)',
                ),
              ),
              TextField(
                controller: _tilt,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                  labelText: 'Tilt mục tiêu (độ)',
                ),
              ),
              const SizedBox(height: 12),
              for (final action in const [
                ('home', 'XÁC NHẬN GỐC Z=0'),
                ('tu_the', 'ĐẶT TƯ THẾ'),
                ('chup', 'CHỤP TẠI TƯ THẾ HIỆN TẠI'),
                ('quet', 'QUÉT PHẢI → TRÁI'),
              ]) ...[
                DesignButton(
                  action.$2,
                  onPressed:
                      _sending ||
                          !_online ||
                          (action.$1 != 'home' &&
                              robot['goc_z_da_xac_nhan'] != true)
                      ? null
                      : () => _send(action.$1),
                ),
                const SizedBox(height: 8),
              ],
              const Text(
                'Thao tác camera có thể yêu cầu xe giữ dừng và không tự chạy lại. Quét hai bên dùng góc trong cấu hình Pi.',
                style: TextStyle(color: muted, fontSize: 12),
              ),
            ],
          ),
          if (_notice != null) Text(_notice!),
          _jobsCard(),
          if (widget.onHistory != null)
            TextButton(
              onPressed: widget.onHistory,
              child: const Text('Xem ảnh và kết quả gần đây'),
            ),
        ] else if (widget.controls) ...[
          DesignCard(
            children: [
              const Text(
                'Nhiệm vụ tự hành',
                style: TextStyle(fontWeight: FontWeight.w600),
              ),
              TextField(
                controller: _stations,
                decoration: const InputDecoration(
                  labelText: 'Danh sách trạm (phân cách bằng dấu phẩy)',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _z,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                  labelText: 'Chiều cao quét Z (mm)',
                ),
              ),
              for (final action in const [
                ('home', 'XÁC NHẬN GỐC Z=0'),
                ('DAT_Z_QUET', 'ĐẶT CHIỀU CAO QUÉT'),
                ('BAT_DAU_CHUYEN', 'BẮT ĐẦU CHUYẾN'),
                ('TAM_DUNG', 'TẠM DỪNG'),
                ('TIEP_TUC', 'TIẾP TỤC'),
                ('DUNG', 'DỪNG NHIỆM VỤ'),
              ]) ...[
                DesignButton(
                  action.$2,
                  onPressed:
                      _sending ||
                          (action.$1 == 'BAT_DAU_CHUYEN' &&
                              (robot['xe_san_sang'] != true ||
                                  robot['goc_z_da_xac_nhan'] != true)) ||
                          (!_online &&
                              action.$1 != 'DUNG' &&
                              action.$1 != 'TAM_DUNG')
                      ? null
                      : () => _send(action.$1),
                ),
                const SizedBox(height: 8),
              ],
              const Text(
                'Dừng nhiệm vụ giữ xe tại chỗ, không tự quay về START.',
                style: TextStyle(color: muted, fontSize: 12),
              ),
              const SizedBox(height: 12),
              const DesignButton('ĐẾN TRẠM RIÊNG', onPressed: null),
              const DesignButton('HỦY VÀ VỀ', onPressed: null),
              const Text(
                'Bản web có hai thao tác này, nhưng adapter xe thật hiện chỉ chạy đủ tuyến và chưa có đường quay về. Chưa hỗ trợ trên xe thật.',
                style: TextStyle(color: muted, fontSize: 12),
              ),
            ],
          ),
          if (_notice != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 16),
              child: Text(_notice!),
            ),
          _jobsCard(),
        ],
      ],
    );
  }
}

String robotLabel(dynamic value) =>
    const {
      'SAN_SANG': 'Sẵn sàng',
      'DANG_DI': 'Đang di chuyển',
      'DANG_CAMERA': 'Đang chụp và nhận diện',
      'DANG_DI_END': 'Đang tới điểm END',
      'DANG_DUNG': 'Đang giữ dừng',
      'TAM_DUNG': 'Tạm dừng',
      'LOI': 'Có lỗi — kiểm tra xe',
      'CHO': 'Chờ Pi nhận',
      'DANG_LAM': 'Pi đang xử lý',
      'XONG': 'Pi đã phản hồi',
      'HET_HAN': 'Đã hết hạn',
      'DA_HUY': 'Đã hủy',
      'BAT_DAU_CHUYEN': 'Bắt đầu chuyến',
      'TIEP_TUC': 'Tiếp tục',
      'DUNG': 'Dừng nhiệm vụ',
      'home': 'Xác nhận gốc Z',
      'DAT_Z_QUET': 'Đặt chiều cao quét',
      'tu_the': 'Đặt tư thế camera',
      'chup': 'Chụp một góc',
      'quet': 'Quét hai bên',
      'BAO_CAO_TU_PI': 'Báo cáo từ xe',
    }[value] ??
    value.toString();
