import 'package:flutter/material.dart';

import 'mode_screen.dart';

class TravelModeScreen extends StatelessWidget {
  const TravelModeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const ModeScreen(
      emoji: '✈️',
      title: 'Travel',
      subtitle: "Keep the right people updated while you're travelling.",
      explanation:
          "Use this when you're travelling and may not be available to respond immediately. EchoAgent can include available device information such as your location, battery, and time.",
      example:
          "I'm travelling right now, so I may not be available. I'll get back to you later.",
      color: Color(0xFFF59E0B),
      mode: 'Travel',
      recipientTitle: 'Who should know?',
      recipientSubtitle: 'Choose who you want to keep updated.',
    );
  }
}
