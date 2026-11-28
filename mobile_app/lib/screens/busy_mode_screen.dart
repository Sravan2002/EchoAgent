import 'package:flutter/material.dart';

import 'mode_screen.dart';

class BusyModeScreen extends StatelessWidget {
  const BusyModeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const ModeScreen(
      emoji: '🟢',
      title: 'Busy',
      subtitle: "Let people know you can't reply right now.",
      explanation:
          "Use this when you're in a meeting, working, driving, or simply unavailable for a while.",
      example: "I'm in a meeting right now. I'll get back to you later.",
      color: Color(0xFF22C55E),
      mode: 'Busy',
      recipientTitle: 'Who should know?',
      recipientSubtitle: 'Choose who you want to keep informed.',
    );
  }
}
