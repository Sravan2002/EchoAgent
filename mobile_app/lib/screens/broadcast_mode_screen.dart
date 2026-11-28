import 'package:flutter/material.dart';

import 'mode_screen.dart';

class BroadcastModeScreen extends StatelessWidget {
  const BroadcastModeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const ModeScreen(
      emoji: '📣',
      title: 'Broadcast',
      subtitle: 'Send one natural message to multiple people at once.',
      explanation:
          'Use Broadcast when the same information should reach several people. Select a group or choose your own recipients, then review the message before opening your SMS app.',
      example: "Tell everyone I'll be 30 minutes late.",
      color: Color(0xFFA855F7),
      mode: 'Broadcast',
      recipientTitle: 'Who should receive this?',
      recipientSubtitle: 'Choose a group or create your own recipient list.',
    );
  }
}
