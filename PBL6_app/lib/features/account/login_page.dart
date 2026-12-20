import 'package:flutter/material.dart';

import '../vehicles/vehicle_pages.dart';

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  bool _obscurePassword = true;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            const SizedBox(height: 12),
            const Text(
              'PBL6   ROBOT CONTROL',
              style: TextStyle(
                color: Color(0xFF2563EB),
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 24),
            Text(
              'Đăng nhập',
              style: Theme.of(context).textTheme.headlineMedium,
            ),
            const SizedBox(height: 12),
            const Text('Raspberry Pi 4 + ESP32'),
            const SizedBox(height: 12),
            const Card(
              color: Color(0xFFE7EFFF),
              child: Padding(
                padding: EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Quản lý xe tự hành',
                      style: TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    SizedBox(height: 8),
                    Text('Theo dõi hành trình và kết quả nhận diện lá cây'),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            const TextField(
              keyboardType: TextInputType.emailAddress,
              autofillHints: [AutofillHints.username],
              decoration: InputDecoration(labelText: 'Email'),
            ),
            const SizedBox(height: 12),
            TextField(
              obscureText: _obscurePassword,
              autofillHints: const [AutofillHints.password],
              decoration: InputDecoration(
                labelText: 'Mật khẩu',
                suffixIcon: IconButton(
                  tooltip: _obscurePassword ? 'Hiện mật khẩu' : 'Ẩn mật khẩu',
                  onPressed: () =>
                      setState(() => _obscurePassword = !_obscurePassword),
                  icon: Icon(
                    _obscurePassword
                        ? Icons.visibility_outlined
                        : Icons.visibility_off_outlined,
                  ),
                ),
              ),
            ),
            const SizedBox(height: 16),
            FilledButton(onPressed: null, child: const Text('ĐĂNG NHẬP')),
            const SizedBox(height: 12),
            const Text('Đăng nhập sẽ khả dụng khi kết nối backend.'),
            TextButton(
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => const VehicleListPage(),
                ),
              ),
              child: const Text('Xem trước giao diện'),
            ),
          ],
        ),
      ),
    );
  }
}
