import 'package:flutter_tts/flutter_tts.dart';

abstract interface class SpeechOutput {
  Future<void> speak(String text);

  Future<void> stop();
}

class DeviceSpeechOutput implements SpeechOutput {
  final FlutterTts _flutterTts = FlutterTts();

  @override
  Future<void> speak(String text) async {
    final trimmedText = text.trim();
    if (trimmedText.isEmpty) {
      throw ArgumentError.value(text, 'text', 'Message cannot be empty.');
    }

    await _flutterTts.awaitSpeakCompletion(true);
    final result = await _flutterTts.speak(trimmedText, focus: true);
    if (result != 1) {
      throw StateError('The phone could not start speech playback.');
    }
  }

  @override
  Future<void> stop() async {
    await _flutterTts.stop();
  }
}
