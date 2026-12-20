import 'package:flutter/material.dart';

import 'design_widgets.dart';

enum DemoScreen {
  login('Đăng nhập'),
  vehicles('Danh sách xe'),
  dashboard('Dashboard'),
  manual('Điều khiển thủ công'),
  auto('Chế độ tự hành'),
  camera('Camera PTZ'),
  sensors('Cảm biến'),
  telemetry('Telemetry'),
  history('Lịch sử'),
  alerts('Cảnh báo'),
  settings('Cài đặt'),
  account('Tài khoản');

  const DemoScreen(this.title);
  final String title;
}

class DesignPreview extends StatefulWidget {
  const DesignPreview({super.key});

  @override
  State<DesignPreview> createState() => _DesignPreviewState();
}

class _DesignPreviewState extends State<DesignPreview> {
  DemoScreen _screen = DemoScreen.login;
  bool _holding = false;
  String _direction = '';

  void _open(DemoScreen screen) => setState(() {
    _screen = screen;
    _holding = false;
    _direction = '';
  });

  void _notice(String text) {
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  void _previewAction() =>
      _notice('DESIGN DEMO · Thao tác xem trước, chưa kết nối xe.');

  void _showScreens() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(
        child: SizedBox(
          height: MediaQuery.sizeOf(context).height * .75,
          child: ListView(
            children: [
              const ListTile(
                title: Text('Các màn hình thiết kế'),
                subtitle: Text(
                  'Dữ liệu minh họa · Chưa kết nối xe hoặc server',
                ),
              ),
              for (final screen in DemoScreen.values)
                ListTile(
                  selected: screen == _screen,
                  title: Text(screen.title),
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
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(24, 28, 24, 24),
              children: [
                FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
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
                      const SizedBox(width: 16),
                      Semantics(
                        button: true,
                        label: 'Mở các màn hình thiết kế',
                        child: Tooltip(
                          message: 'Mở các màn hình thiết kế',
                          child: InkWell(
                            onTap: _showScreens,
                            borderRadius: BorderRadius.circular(30),
                            child: const DesignBadge('DESIGN DEMO'),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                Text(
                  _screen.title,
                  style: const TextStyle(
                    fontSize: 24,
                    fontWeight: FontWeight.w700,
                    height: 1.25,
                  ),
                ),
                const SizedBox(height: 14),
                const Text(
                  'Vehicle 01   •   Raspberry Pi 4 + ESP32',
                  style: TextStyle(color: muted, fontSize: 12),
                ),
                const SizedBox(height: 16),
                ..._content(),
                if (_screen != DemoScreen.login) _navigation(),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _navigation() => Container(
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(14),
    ),
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      children: [
        _navItem('Tổng quan', DemoScreen.dashboard),
        _navItem('Điều khiển', DemoScreen.manual),
        _navItem('Camera', DemoScreen.camera),
        _navItem('Lịch sử', DemoScreen.history),
      ],
    ),
  );

  Widget _navItem(String label, DemoScreen screen) => Expanded(
    child: TextButton(
      style: TextButton.styleFrom(
        foregroundColor: screen == _screen ? primary : muted,
        padding: EdgeInsets.zero,
        minimumSize: const Size(0, 40),
        textStyle: const TextStyle(fontSize: 10),
      ),
      onPressed: () => _open(screen),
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
                  'Đăng nhập để kết nối hệ thống VPS',
                  style: TextStyle(color: muted, fontSize: 13),
                ),
              ],
            ),
          ),
          DesignCard(
            children: [
              const Text(
                'Email',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
              ),
              const TextField(
                keyboardType: TextInputType.emailAddress,
                decoration: InputDecoration(hintText: 'operator@pbl6.vn'),
              ),
              const SizedBox(height: 6),
              const Text(
                'Mật khẩu',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
              ),
              const TextField(
                obscureText: true,
                decoration: InputDecoration(hintText: '••••••••••••'),
              ),
            ],
          ),
          DesignButton(
            'ĐĂNG NHẬP',
            onPressed: () {
              FocusManager.instance.primaryFocus?.unfocus();
              _open(DemoScreen.vehicles);
              _notice('DESIGN DEMO · Đang xem thiết kế với dữ liệu mẫu.');
            },
          ),
          const SizedBox(height: 16),
          const Text(
            'Quên mật khẩu? Liên hệ quản trị viên',
            style: TextStyle(color: muted, fontSize: 12),
          ),
        ];
      case DemoScreen.vehicles:
        return [
          DesignCard(
            children: [
              const Wrap(
                spacing: 14,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(
                    'Vehicle 01',
                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
                  ),
                  DesignBadge(
                    'ONLINE',
                    color: Color(0xFF008568),
                    fill: Color(0xFFDBF8ED),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              const Text(
                'Đang dò line • Mạng ổn định',
                style: TextStyle(color: muted, fontSize: 13),
              ),
              const SizedBox(height: 12),
              DesignButton(
                'XEM TRẠNG THÁI',
                onPressed: () => _open(DemoScreen.dashboard),
              ),
            ],
          ),
          const DesignCard(
            children: [
              Wrap(
                spacing: 14,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(
                    'Vehicle 02',
                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
                  ),
                  DesignBadge('OFFLINE', color: muted, fill: Color(0xFFE9EEF5)),
                ],
              ),
              SizedBox(height: 10),
              Text(
                'Gateway chưa kết nối',
                style: TextStyle(color: muted, fontSize: 13),
              ),
            ],
          ),
        ];
      case DemoScreen.dashboard:
        return [
          const Wrap(
            spacing: 10,
            children: [
              DesignBadge(
                '● ONLINE',
                color: Color(0xFF008568),
                fill: Color(0xFFDBF8ED),
              ),
              DesignBadge('AUTO'),
              DesignBadge('FOLLOW_LINE'),
            ],
          ),
          const SizedBox(height: 16),
          const DesignCard(children: [VideoPlaceholder(dashboard: true)]),
          const DesignCard(
            children: [
              Metric('Khoảng cách trước', '35.2 cm'),
              Metric('Sonar trái', '42.0 cm'),
              Metric('Sonar phải', 'OUT_OF_RANGE'),
            ],
          ),
          const DesignCard(
            children: [
              Metric('PWM trái', '90'),
              Metric('PWM phải', '120'),
              Metric('Encoder RPM', '84.5 / 96.2'),
            ],
          ),
        ];
      case DemoScreen.manual:
        return [
          Container(
            padding: const EdgeInsets.all(16),
            margin: const EdgeInsets.only(bottom: 16),
            decoration: BoxDecoration(
              color: const Color(0xFFFFF4D8),
              borderRadius: BorderRadius.circular(20),
            ),
            child: const Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'ĐIỀU KHIỂN CÓ GIÁM SÁT',
                  style: TextStyle(
                    color: Color(0xFFB77900),
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                SizedBox(height: 8),
                Text(
                  'Giữ nút để di chuyển. Nhả nút = dừng.',
                  style: TextStyle(color: muted, fontSize: 11),
                ),
              ],
            ),
          ),
          DesignCard(
            children: [
              const Text(
                'Bảng điều khiển hướng',
                style: TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 12),
              _directionButton('↑ TIẾN'),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(child: _directionButton('← TRÁI')),
                  const SizedBox(width: 8),
                  Expanded(child: _directionButton('PHẢI →')),
                ],
              ),
              const SizedBox(height: 10),
              _directionButton('↓ LÙI'),
              const SizedBox(height: 10),
              DesignButton(
                '■ DỪNG KHẨN CẤP',
                fill: danger,
                onPressed: () {
                  setState(() {
                    _holding = false;
                    _direction = '';
                  });
                  _previewAction();
                },
              ),
            ],
          ),
          DesignCard(
            children: [
              const Metric('Giới hạn PWM', '80 / 255'),
              const Metric('Chế độ', 'MANUAL'),
              const Metric('Heartbeat', 'Bắt buộc'),
              if (_holding) Metric('Xem trước thao tác', _direction),
            ],
          ),
        ];
      case DemoScreen.auto:
        return [
          const DesignCard(
            children: [
              DesignBadge(
                'AUTO ACTIVE',
                color: Color(0xFF008568),
                fill: Color(0xFFDBF8ED),
              ),
              SizedBox(height: 12),
              Text(
                'FOLLOW_LINE',
                style: TextStyle(
                  color: primary,
                  fontSize: 24,
                  fontWeight: FontWeight.w600,
                ),
              ),
              SizedBox(height: 10),
              Text(
                'Hệ thống giám sát dò line, sonar và encoder.',
                style: TextStyle(color: muted, fontSize: 12),
              ),
            ],
          ),
          const DesignCard(
            children: [
              Metric('01', 'FOLLOW_LINE • ACTIVE'),
              Metric('02', 'OBSTACLE_DETECTED'),
              Metric('03', 'AVOIDANCE'),
              Metric('04', 'SEARCH_LINE'),
            ],
          ),
          DesignButton('DỪNG TỰ HÀNH', fill: danger, onPressed: _previewAction),
          const SizedBox(height: 16),
        ];
      case DemoScreen.camera:
        return [
          const DesignCard(
            children: [
              VideoPlaceholder(),
              SizedBox(height: 12),
              Wrap(
                spacing: 12,
                children: [DesignBadge('PAN 90°'), DesignBadge('TILT 60°')],
              ),
            ],
          ),
          DesignCard(
            children: [
              const Text(
                'PAN / TILT',
                style: TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 12),
              _cameraButton('↑ TILT UP'),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(child: _cameraButton('← PAN')),
                  const SizedBox(width: 8),
                  Expanded(child: _cameraButton('PAN →')),
                ],
              ),
              const SizedBox(height: 10),
              _cameraButton('↓ TILT DOWN'),
              const SizedBox(height: 10),
              DesignButton('ĐƯA VỀ VỊ TRÍ GỐC', onPressed: _previewAction),
            ],
          ),
        ];
      case DemoScreen.sensors:
        return const [
          DesignCard(
            children: [
              Metric('Front HC-SR04', '35.2 cm'),
              Metric('Left HC-SR04', '42.0 cm'),
              Metric('Right HC-SR04', 'OUT_OF_RANGE'),
            ],
          ),
          DesignCard(
            children: [
              Metric('LINE LEFT / GPIO16', '0'),
              Metric('LINE CENTER / GPIO32', '1'),
              Metric('LINE RIGHT / GPIO17', '0'),
              Metric('Line error', '0'),
            ],
          ),
          DesignCard(
            children: [
              Metric('Encoder trái', '84.5 RPM'),
              Metric('Encoder phải', '96.2 RPM'),
            ],
          ),
        ];
      case DemoScreen.telemetry:
        return [
          for (final title in [
            'Tốc độ hai bánh (RPM)',
            'Khoảng cách sonar (cm)',
            'PWM động cơ',
          ])
            DesignCard(
              children: [
                Text(
                  title,
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 12),
                const SizedBox(
                  height: 64,
                  width: double.infinity,
                  child: CustomPaint(painter: _ChartPlaceholder()),
                ),
                const SizedBox(height: 10),
                const Text(
                  '1 giờ  •  24 giờ  •  7 ngày',
                  style: TextStyle(color: muted, fontSize: 10),
                ),
              ],
            ),
        ];
      case DemoScreen.history:
        return [
          for (var number = 104; number >= 101; number--)
            DesignCard(
              children: [
                Text(
                  'Mission #$number • ${number == 102 ? 'Đã dừng' : 'Hoàn thành'}',
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 12),
                const Text(
                  'AUTO · 12 phút 18 giây',
                  style: TextStyle(color: muted, fontSize: 12),
                ),
                const SizedBox(height: 12),
                const Text(
                  'Dò line / Tránh vật cản / Event log',
                  style: TextStyle(color: muted, fontSize: 12),
                ),
              ],
            ),
        ];
      case DemoScreen.alerts:
        return [
          for (final item in [
            ('HIGH', 'Sonar mất tín hiệu liên tục', danger, Color(0xFFFFE1E3)),
            ('MEDIUM', 'Xe mất line tạm thời', primary, paleBlue),
            ('INFO', 'Gateway kết nối trở lại', primary, paleBlue),
          ])
            DesignCard(
              children: [
                Wrap(
                  spacing: 12,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    DesignBadge(item.$1, color: item.$3, fill: item.$4),
                    const Text(
                      'Hôm nay 13:42',
                      style: TextStyle(color: muted, fontSize: 10),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Text(
                  item.$2,
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 10),
                InkWell(
                  onTap: _previewAction,
                  child: const Text(
                    'Xem chi tiết và xác nhận sự kiện',
                    style: TextStyle(color: muted, fontSize: 12),
                  ),
                ),
              ],
            ),
        ];
      case DemoScreen.settings:
        return [
          const DesignCard(
            children: [
              Metric('Base PWM', '80'),
              Metric('Max PWM', '255'),
              Metric('PID Kp', '35.0'),
              Metric('PID Kd', '18.0'),
            ],
          ),
          const DesignCard(
            children: [
              Metric('Ngưỡng vật cản', '10 cm'),
              Metric('Ngưỡng vật bên', '22 cm'),
              Metric('Heartbeat', 'Bật'),
              Metric('Cấu hình', 'v1.0'),
            ],
          ),
          DesignButton('GỬI YÊU CẦU CẬP NHẬT', onPressed: _previewAction),
          const SizedBox(height: 16),
        ];
      case DemoScreen.account:
        return [
          const DesignCard(
            children: [
              Text(
                'PBL6 Operator',
                style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700),
              ),
              SizedBox(height: 12),
              Text(
                'operator@pbl6.vn',
                style: TextStyle(color: muted, fontSize: 12),
              ),
              SizedBox(height: 10),
              DesignBadge('OPERATOR'),
            ],
          ),
          const DesignCard(
            children: [
              Metric('Quyền xem telemetry', 'Cho phép'),
              Metric('Quyền điều khiển', 'Cho phép'),
              Metric('VPS API', 'ONLINE'),
              Metric('MQTT', 'CONNECTED'),
            ],
          ),
          DesignButton(
            'ĐĂNG XUẤT',
            fill: const Color(0xFFFFE1E3),
            textColor: danger,
            onPressed: () => _open(DemoScreen.login),
          ),
          const SizedBox(height: 16),
        ];
    }
  }

  Widget _cameraButton(String label) => DesignButton(
    label,
    onPressed: _previewAction,
    fill: paleBlue,
    textColor: primary,
  );

  Widget _directionButton(String label) => Listener(
    onPointerDown: (_) => setState(() {
      _holding = true;
      _direction = label;
    }),
    onPointerUp: (_) => setState(() {
      _holding = false;
      _direction = '';
    }),
    onPointerCancel: (_) => setState(() {
      _holding = false;
      _direction = '';
    }),
    child: DesignButton(
      label,
      onPressed: _previewAction,
      fill: paleBlue,
      textColor: primary,
    ),
  );
}

class _ChartPlaceholder extends CustomPainter {
  const _ChartPlaceholder();

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()..strokeWidth = 2;
    for (var index = 0; index < 4; index++) {
      paint.color = index == 2 ? primary : const Color(0xFFD6E5FC);
      final y = index * size.height / 3;
      canvas.drawLine(
        Offset(0, y),
        Offset(size.width * (1 - index * .065), y),
        paint,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _ChartPlaceholder oldDelegate) => false;
}
