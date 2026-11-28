import 'package:flutter/material.dart';

import 'mode_screen.dart';

class EmergencyModeScreen extends StatelessWidget {
  const EmergencyModeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const ModeScreen(
      emoji: '🚨',
      title: 'Emergency',
      subtitle: 'Reach the people who need to respond quickly.',
      explanation:
          'Use this when you need to contact someone urgently and want them to call or respond as soon as possible.',
      example: 'I need you to call me as soon as possible.',
      color: Color(0xFFEF4444),
      mode: 'Emergency',
      recipientTitle: 'Who should know?',
      recipientSubtitle: 'Choose who you need to reach.',
    );
  }
}
