import 'dart:async';

import 'package:flutter/material.dart';

import '../services/speech_service.dart';

/// A self-contained dictation button for the message preview screen.
///
/// Tap to start dictating; recognized words replace the message text so the
/// user can review and edit before sending. Tap again to stop. The button
/// handles microphone unavailability, auto-stop by the speech engine, and
/// cleanup on dispose. It reuses the existing [SpeechService] and does not
/// depend on any provider or network service.
///
/// Usage in PreviewScreen:
///   MessageDictationButton(messageController: messageController)
class MessageDictationButton extends StatefulWidget {
  const MessageDictationButton({
    super.key,
    required this.messageController,
    this.speechService,
    this.color = const Color(0xFF818CF8),
  });

  /// The message editor whose text dictation replaces.
  final TextEditingController messageController;

  /// Overrides the speech service (used by tests).
  final SpeechService? speechService;

  /// Accent color for the idle state; matches the mode color of the screen.
  final Color color;

  @override
  State<MessageDictationButton> createState() => _MessageDictationButtonState();
}

class _MessageDictationButtonState extends State<MessageDictationButton> {
  static const Duration _pollInterval = Duration(milliseconds: 250);

  late final SpeechService _speechService;
  bool _isDictating = false;
  bool _isToggling = false;
  Timer? _pollTimer;

  @override
  void initState() {
    super.initState();
    _speechService = widget.speechService ?? SpeechService();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _speechService.cancelListening();
    super.dispose();
  }

  Future<void> _toggleDictation() async {
    if (_isToggling) return;
    _isToggling = true;
    try {
      if (_isDictating) {
        await _speechService.stopListening();
        if (mounted) setState(() => _isDictating = false);
        return;
      }

      final available = await _speechService.initialize();
      if (!mounted) return;
      if (!available) {
        _showSnack(
          'Dictation is not available on this device. Allow the Microphone '
          'permission for EchoAgent in system settings and try again.',
        );
        return;
      }

      final started = await _speechService.startListening(
        onResult: _onResult,
      );
      if (!mounted) return;
      if (!started) {
        _showSnack('Could not start dictation. Please try again.');
        return;
      }
      setState(() => _isDictating = true);
      _pollTimer?.cancel();
      _pollTimer = Timer.periodic(_pollInterval, (_) {
        // speech_to_text can stop on its own (e.g. after a pause); poll for
        // that so the button state stays truthful.
        if (!_speechService.isListening) {
          _pollTimer?.cancel();
          if (mounted) setState(() => _isDictating = false);
        }
      });
    } finally {
      _isToggling = false;
    }
  }

  void _onResult(String text) {
    if (!mounted) return;
    widget.messageController.text = text;
    // Keep the caret at the end as the text grows.
    widget.messageController.selection = TextSelection.fromPosition(
      TextPosition(offset: widget.messageController.text.length),
    );
  }

  void _showSnack(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message)),
    );
  }

  @override
  Widget build(BuildContext context) {
    return IconButton(
      key: const Key('messageDictationButton'),
      tooltip: _isDictating ? 'Stop dictation' : 'Dictate message',
      onPressed: _toggleDictation,
      constraints: const BoxConstraints.tightFor(
        width: 42,
        height: 42,
      ),
      padding: EdgeInsets.zero,
      visualDensity: VisualDensity.compact,
      icon: Icon(
        _isDictating ? Icons.stop_rounded : Icons.mic_rounded,
        color: _isDictating ? const Color(0xFFEF4444) : widget.color,
      ),
    );
  }
}
