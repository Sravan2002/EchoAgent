import 'package:flutter/material.dart';

import 'mode_screen.dart';

class HospitalModeScreen extends StatelessWidget {
  const HospitalModeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const ModeScreen(
      emoji: '🏥',
      title: 'Hospital Mode',
      subtitle: 'Keep the right people informed while you are at the hospital.',
      explanation:
          'Choose who should know. EchoAgent prepares an update using only the details you provide and available device context. Review and edit the message before opening your SMS app.',
      example:
          "I'm at the hospital and may be slow to reply. I'll update you when I can.",
      color: Color(0xFF38BDF8),
      mode: 'Hospital',
      recipientTitle: 'Who should know?',
      recipientSubtitle:
          'Choose family, friends, work contacts, or specific people.',
    );
  }
}
