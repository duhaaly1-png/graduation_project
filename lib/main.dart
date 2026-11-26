// lib/main.dart
import 'package:flutter/material.dart';
import 'views/auth/login_view.dart'; // Import login view

void main() {
  runApp(const SmartEducationApp());
}

class SmartEducationApp extends StatelessWidget {
  const SmartEducationApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'UniMate Smart Education',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF1E6091)),
        useMaterial3: true,
      ),
      home: const LoginView(), // Set LoginView as the initial screen
    );
  }
}