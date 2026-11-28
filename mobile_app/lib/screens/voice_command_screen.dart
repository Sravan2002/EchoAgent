import 'dart:async';

import 'package:flutter/material.dart';

import '../services/speech_service.dart';
import 'broadcast_mode_screen.dart';
import 'busy_mode_screen.dart';
import 'dialer_screen.dart';
import 'emergency_mode_screen.dart';
import 'history_screen.dart';
import 'hospital_mode_screen.dart';
import 'travel_mode_screen.dart';

/// One voice command this screen understands.
///
/// Matching is plain case-insensitive keyword containment against the
/// recognized phrase, not natural-language understanding.
class _VoiceCommand {
  const _VoiceCommand(this.label, this.keywords, this.builder);

  final String label;
  final List<String> keywords;
  final WidgetBuilder builder;
}

/// Lets the user speak a short command to jump to an already-implemented
/// screen (a communication mode, the dialer, or call history).
///
/// This is simple keyword-based command matching against a small fixed
/// phrase list, not an AI assistant and not natural-language understanding.
class VoiceCommandScreen extends StatefulWidget {
  const VoiceCommandScreen({super.key, this.speechService});

  /// Overrides the speech recognition service (used by tests).
  final SpeechService? speechService;

  @override
  State<VoiceCommandScreen> createState() => _VoiceCommandScreenState();
}

class _VoiceCommandScreenState extends State<VoiceCommandScreen> {
  static const Color _background = Color(0xFF080B12);
  static const Color _surface = Color(0xFF111722);
  static const Color _textPrimary = Color(0xFFF8FAFC);
  static const Color _textSecondary = Color(0xFF94A3B8);
  static const Duration _pollInterval = Duration(milliseconds: 250);

  static const _didNotUnderstand = "Didn't understand that, try again.";

  late final SpeechService _speechService;
  late final List<_VoiceCommand> _commands;

  bool _initializing = true;
  bool _available = false;
  bool _isListening = false;
  bool _isToggling = false;
  String _partialText = '';
  String? _feedback;
  Timer? _pollTimer;

  @override
  void initState() {
    super.initState();
    _speechService = widget.speechService ?? SpeechService();
    _commands = _buildCommands();
    _initialize();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _speechService.cancelListening();
    super.dispose();
  }

  List<_VoiceCommand> _buildCommands() {
    return [
      _VoiceCommand('Busy mode', const [
        'busy',
      ], (_) => const BusyModeScreen()),
      _VoiceCommand(
        'Emergency mode',
        const ['emergency', 'sos'],
        (_) => const EmergencyModeScreen(),
      ),
      _VoiceCommand(
        'Travel mode',
        const ['travel'],
        (_) => const TravelModeScreen(),
      ),
      _VoiceCommand(
        'Hospital mode',
        const ['hospital'],
        (_) => const HospitalModeScreen(),
      ),
      _VoiceCommand(
        'Broadcast mode',
        const ['broadcast'],
        (_) => const BroadcastModeScreen(),
      ),
      _VoiceCommand('the dialer', const ['dial'], (_) => const DialerScreen()),
      _VoiceCommand(
        'call history',
        const ['history'],
        (_) => const HistoryScreen(),
      ),
    ];
  }

  Future<void> _initialize() async {
    final ok = await _speechService.initialize();
    if (!mounted) return;
    setState(() {
      _available = ok;
      _initializing = false;
    });
  }

  /// Guards against a second tap on the mic while a previous toggle is still
  /// being processed, which could double-start listening or leave the
  /// listening state inconsistent.
  Future<void> _toggleListening() async {
    if (_isToggling) return;
    _isToggling = true;
    try {
      if (_isListening) {
        await _speechService.stopListening();
        await _finalize();
        return;
      }
      setState(() {
        _partialText = '';
        _feedback = null;
      });
      final started = await _speechService.startListening(onResult: _onResult);
      if (!mounted) return;
      if (!started) {
        setState(() {
          _available = false;
          _isListening = false;
        });
        return;
      }
      setState(() => _isListening = true);
      _pollTimer?.cancel();
      _pollTimer = Timer.periodic(_pollInterval, (_) {
        // speech_to_text can stop listening on its own (e.g. after a pause)
        // without notifying this screen directly, so poll for that.
        if (!_speechService.isListening) _finalize();
      });
    } finally {
      _isToggling = false;
    }
  }

  void _onResult(String text) {
    if (!mounted) return;
    setState(() => _partialText = text);
  }

  Future<void> _finalize() async {
    _pollTimer?.cancel();
    _pollTimer = null;
    if (!mounted) return;
    final recognized = _partialText.trim();
    setState(() => _isListening = false);
    if (recognized.isEmpty) return;

    final command = _match(recognized);
    if (command == null) {
      if (!mounted) return;
      setState(() => _feedback = _didNotUnderstand);
      return;
    }
    if (!mounted) return;
    setState(() => _feedback = 'Opening ${command.label}\u2026');
    await Navigator.of(
      context,
    ).push(MaterialPageRoute(builder: command.builder));
  }

  bool _isWordCharacter(String character) {
    return RegExp(r'[a-z0-9]').hasMatch(character);
  }

  /// Whole-word keyword matching so short keywords such as 'dial' do not
  /// match inside unrelated words (for example 'dialed'). The first
  /// matching command in the command list wins, as before.
  _VoiceCommand? _match(String text) {
    final normalized = text.toLowerCase().trim();
    for (final command in _commands) {
      for (final keyword in command.keywords) {
        final index = normalized.indexOf(keyword);
        if (index < 0) continue;
        final beforeBoundary =
            index == 0 || !_isWordCharacter(normalized[index - 1]);
        final afterIndex = index + keyword.length;
        final afterBoundary =
            afterIndex == normalized.length ||
            !_isWordCharacter(normalized[afterIndex]);
        if (beforeBoundary && afterBoundary) return command;
      }
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _background,
      appBar: AppBar(
        backgroundColor: _background,
        foregroundColor: _textPrimary,
        title: const Text('Voice Commands'),
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 16, 24, 24),
          child: _initializing
              ? const Center(
                  key: Key('voiceInitializingIndicator'),
                  child: CircularProgressIndicator(),
                )
              : _available
              ? _buildListeningUi()
              : _buildUnavailableUi(),
        ),
      ),
    );
  }

  Widget _buildUnavailableUi() {
    return Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        const Icon(Icons.mic_off_rounded, size: 64, color: _textSecondary),
        const SizedBox(height: 20),
        const Text(
          'Voice commands are not available',
          key: Key('voiceUnavailableMessage'),
          textAlign: TextAlign.center,
          style: TextStyle(
            color: _textPrimary,
            fontSize: 18,
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 12),
        const Text(
          'This can happen when speech recognition is not supported on this '
          'device or emulator, or when microphone permission is denied. '
          'Allow the Microphone permission for EchoAgent in system settings '
          'and try again.',
          textAlign: TextAlign.center,
          style: TextStyle(color: _textSecondary, fontSize: 13.5),
        ),
        const SizedBox(height: 20),
        OutlinedButton(
          key: const Key('voiceRetryButton'),
          onPressed: () {
            setState(() => _initializing = true);
            _initialize();
          },
          child: const Text('Try again'),
        ),
      ],
    );
  }

  Widget _buildListeningUi() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text(
          'Voice commands use simple keyword matching, not an AI assistant. '
          'Say a short phrase like "open dialer" or "emergency mode".',
          key: Key('voiceDisclaimerText'),
          style: TextStyle(color: _textSecondary, fontSize: 13),
        ),
        const SizedBox(height: 24),
        Container(
          constraints: const BoxConstraints(minHeight: 120),
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: _surface,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Text(
            _partialText.isEmpty ? 'Say a command\u2026' : _partialText,
            key: const Key('voiceTranscriptText'),
            style: TextStyle(
              color: _partialText.isEmpty ? _textSecondary : _textPrimary,
              fontSize: 16,
            ),
          ),
        ),
        const SizedBox(height: 12),
        Text(
          _isListening ? 'Listening\u2026' : 'Tap the mic to start',
          key: const Key('voiceStatusText'),
          textAlign: TextAlign.center,
          style: const TextStyle(color: _textSecondary, fontSize: 13),
        ),
        if (_feedback != null) ...[
          const SizedBox(height: 8),
          Text(
            _feedback!,
            key: const Key('voiceCommandFeedback'),
            textAlign: TextAlign.center,
            style: const TextStyle(
              color: Color(0xFF67E8F9),
              fontSize: 14,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
        const SizedBox(height: 28),
        Center(
          child: SizedBox(
            width: 84,
            height: 84,
            child: FloatingActionButton(
              key: const Key('voiceMicButton'),
              heroTag: 'voiceMic',
              backgroundColor: _isListening
                  ? const Color(0xFFEF4444)
                  : const Color(0xFF6366F1),
              foregroundColor: Colors.white,
              tooltip: _isListening ? 'Stop listening' : 'Start listening',
              onPressed: _toggleListening,
              child: Icon(
                _isListening ? Icons.stop_rounded : Icons.mic_rounded,
                size: 32,
              ),
            ),
          ),
        ),
      ],
    );
  }
}
