import 'package:flutter/material.dart';

import '../data/backend_client.dart';
import 'connected_app.dart';

class MissionHistory extends StatefulWidget {
  const MissionHistory({super.key, required this.api, required this.vehicle});
  final BackendClient api;
  final String vehicle;
  @override
  State<MissionHistory> createState() => _MissionHistoryState();
}

class _MissionHistoryState extends State<MissionHistory> {
  late Future<List<Map<String, dynamic>>> _items = widget.api.missions(
    widget.vehicle,
  );
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Lịch sử chuyến')),
    body: FutureBuilder<List<Map<String, dynamic>>>(
      future: _items,
      builder: (context, snapshot) {
        if (snapshot.hasError) {
          return Center(
            child: TextButton(
              onPressed: () =>
                  setState(() => _items = widget.api.missions(widget.vehicle)),
              child: const Text('Không tải được chuyến · Thử lại'),
            ),
          );
        }
        if (!snapshot.hasData) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.data!.isEmpty) {
          return const Center(child: Text('Chưa có chuyến.'));
        }
        return ListView(
          children: [
            for (final m in snapshot.data!)
              ListTile(
                title: Text('${m['status']} · ${m['id']}'),
                subtitle: Text(
                  'Trạm: ${(m['stations'] as List).join(' → ')}\nBắt đầu: ${m['start_time'] ?? 'Chưa xác nhận'}\nKết thúc: ${m['end_time'] ?? 'Chưa kết thúc'}',
                ),
                onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute<void>(
                    builder: (_) => _MissionImages(
                      api: widget.api,
                      vehicle: widget.vehicle,
                      mission: m['id'] as String,
                    ),
                  ),
                ),
              ),
          ],
        );
      },
    ),
  );
}

class _MissionImages extends StatefulWidget {
  const _MissionImages({
    required this.api,
    required this.vehicle,
    required this.mission,
  });
  final BackendClient api;
  final String vehicle, mission;
  @override
  State<_MissionImages> createState() => _MissionImagesState();
}

class _MissionImagesState extends State<_MissionImages> {
  final _items = <Map<String, dynamic>>[];
  String? _cursor;
  bool _busy = true;
  String? _error;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final page = await widget.api.history(
        widget.vehicle,
        mission: widget.mission,
        cursor: _cursor,
      );
      if (mounted) {
        setState(() {
          _items.addAll(List<Map<String, dynamic>>.from(page['items'] as List));
          _cursor = page['next_cursor'] as String?;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Ảnh theo trạm')),
    body: ListView(
      children: [
        for (final station
            in _items
                .map(
                  (item) => item['station_code']?.toString() ?? 'Chưa rõ trạm',
                )
                .toSet()) ...[
          Padding(
            padding: const EdgeInsets.all(16),
            child: Text(
              station,
              style: const TextStyle(fontWeight: FontWeight.bold),
            ),
          ),
          for (final item in _items.where(
            (item) =>
                (item['station_code']?.toString() ?? 'Chưa rõ trạm') == station,
          ))
            ListTile(
              title: Text(
                '${item['station_code'] ?? 'Chưa rõ trạm'} · ${item['side'] ?? 'Chưa rõ bên'}',
              ),
              subtitle: Text(
                '${item['disease_name']} · ${confidenceText(item['confidence'])}',
              ),
              onTap: () => Navigator.push(
                context,
                MaterialPageRoute<void>(
                  builder: (_) => DetectionDetail(
                    api: widget.api,
                    vehicle: widget.vehicle,
                    id: item['id'] as String,
                  ),
                ),
              ),
            ),
        ],
        if (_busy) const Center(child: CircularProgressIndicator()),
        if (!_busy && _items.isEmpty && _error == null)
          const ListTile(title: Text('Chưa có ảnh cho chuyến này.')),
        if (_error != null)
          ListTile(
            title: Text(_error!),
            trailing: TextButton(
              onPressed: _load,
              child: const Text('Thử lại'),
            ),
          ),
        if (!_busy && _cursor != null)
          TextButton(onPressed: _load, child: const Text('Tải thêm')),
      ],
    ),
  );
}
