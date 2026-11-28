import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/screens/voice_command_screen.dart';
import 'package:mobile_app/services/speech_service.dart';

/// Fake that never touches the real speech_to_text plugin, so tests run
/// without a device microphone.
class _FakeSpeechService extends SpeechService {
  bool availableValue = true;
  bool initializeResult = true;
  bool listening = false;
  Function(String text)? _onResult;

  @override
  bool get isAvailable => availableValue;

  @override
  bool get isListening => listening;

  @override
  Future<bool> initialize() async => initializeResult;

  @override
  Future<bool> startListening({
    required Function(String text) onResult,
    String? localeId,
  }) async {
    if (!initializeResult) return false;
    _onResult = onResult;
    listening = true;
    return true;
  }

  @override
  Future<void> stopListening() async {
    listening = false;
  }

  @override
  Future<void> cancelListening() async {
    listening = false;
  }

  /// Delivers a partial or final recognition result to the screen.
  void emit(String text) => _onResult?.call(text);
}

void main() {
  Widget wrap(Widget child) => MaterialApp(home: child);

  testWidgets('mic button toggles listening UI state', (tester) async {
    final fake = _FakeSpeechService();
    await tester.pumpWidget(wrap(VoiceCommandScreen(speechService: fake)));
    await tester.pumpAndSettle();

    expect(find.text('Tap the mic to start'), findsOneWidget);
    expect(find.byIcon(Icons.mic_rounded), findsOneWidget);

    await tester.tap(find.byKey(const Key('voiceMicButton')));
    await tester.pump();

    expect(find.text('Listening\u2026'), findsOneWidget);
    expect(find.byIcon(Icons.stop_rounded), findsOneWidget);
    expect(fake.listening, isTrue);

    await tester.tap(find.byKey(const Key('voiceMicButton')));
    await tester.pump();
    await tester.pump();

    expect(find.text('Tap the mic to start'), findsOneWidget);
    expect(fake.listening, isFalse);
  });

  testWidgets('shows partial transcript live, keeps final transcript on stop', (
    tester,
  ) async {
    final fake = _FakeSpeechService();
    await tester.pumpWidget(wrap(VoiceCommandScreen(speechService: fake)));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('voiceMicButton')));
    await tester.pump();

    fake.emit('op');
    await tester.pump();
    expect(find.text('op'), findsOneWidget);

    fake.emit('what is the weather like today');
    await tester.pump();
    expect(find.text('what is the weather like today'), findsOneWidget);
    expect(find.text('op'), findsNothing);

    // Manually stop; the last transcript should be used as the final result.
    await tester.tap(find.byKey(const Key('voiceMicButton')));
    await tester.pump();
    await tester.pumpAndSettle();

    // Still on this screen (no command matched), transcript is preserved.
    expect(find.text('Voice Commands'), findsOneWidget);
    expect(find.text('what is the weather like today'), findsOneWidget);
    expect(
      find.text("Didn't understand that, try again."),
      findsOneWidget,
    );
  });

  testWidgets('a recognized command navigates to the matching screen', (
    tester,
  ) async {
    final fake = _FakeSpeechService();
    await tester.pumpWidget(wrap(VoiceCommandScreen(speechService: fake)));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('voiceMicButton')));
    await tester.pump();

    fake.emit('please open travel mode');
    await tester.pump();

    // Simulate the speech engine ending the session on its own.
    fake.listening = false;
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();

    expect(find.text('Travel'), findsWidgets);
  });

  testWidgets('an unrecognized command shows the fallback message', (
    tester,
  ) async {
    final fake = _FakeSpeechService();
    await tester.pumpWidget(wrap(VoiceCommandScreen(speechService: fake)));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('voiceMicButton')));
    await tester.pump();

    fake.emit('tell me a joke');
    await tester.pump();

    fake.listening = false;
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();

    expect(
      find.text("Didn't understand that, try again."),
      findsOneWidget,
    );
    expect(find.text('Voice Commands'), findsOneWidget);
  });

  testWidgets('shows the unavailable state when speech recognition fails to '
      'initialize', (tester) async {
    final fake = _FakeSpeechService()..initializeResult = false;
    await tester.pumpWidget(wrap(VoiceCommandScreen(speechService: fake)));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('voiceUnavailableMessage')), findsOneWidget);
    expect(find.byKey(const Key('voiceMicButton')), findsNothing);
    expect(
      find.textContaining('microphone permission is denied'),
      findsOneWidget,
    );
  });

  testWidgets('retrying after permission is granted shows the listening UI', (
    tester,
  ) async {
    final fake = _FakeSpeechService()..initializeResult = false;
    await tester.pumpWidget(wrap(VoiceCommandScreen(speechService: fake)));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('voiceUnavailableMessage')), findsOneWidget);

    fake.initializeResult = true;
    await tester.tap(find.byKey(const Key('voiceRetryButton')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('voiceMicButton')), findsOneWidget);
    expect(find.byKey(const Key('voiceUnavailableMessage')), findsNothing);
  });
}
