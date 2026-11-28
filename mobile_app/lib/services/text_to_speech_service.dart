import 'package:flutter/material.dart';
import 'package:flutter_tts/flutter_tts.dart';

abstract interface class SpeechOutput {
  Future<void> speak(String text);

  Future<void> stop();
}

class DeviceSpeechOutput implements SpeechOutput {
  final FlutterTts _flutterTts = FlutterTts();

  /// Best-effort language for the spoken text, inferred from Unicode script.
  ///
  /// Telugu and Hindi messages must not be read with the device's default
  /// (usually English) voice, which skips or garbles non-Latin characters.
  /// Returns null when the text uses the Latin alphabet, keeping the device
  /// default voice for English and Tinglish messages.
  String? _languageFor(String text) {
    for (final character in text.runes) {
      if (character >= 0x0C00 && character <= 0x0C7F) {
        return 'te-IN'; // Telugu script.
      }
      if (character >= 0x0900 && character <= 0x097F) {
        return 'hi-IN'; // Devanagari script (Hindi).
      }
    }
    return null;
  }

  Future<void> _applyLanguage(String? language) async {
    // A missing voice or a platform error here must not block playback:
    // the fallback is the device default voice, exactly as before.
    if (language == null) return;
    try {
      await _flutterTts.setLanguage(language);
    } catch (_) {
      // Ignore: unsupported locales fall back to the default voice.
    }
  }

  @override
  Future<void> speak(String text) async {
    final trimmedText = text.trim();
    if (trimmedText.isEmpty) {
      throw ArgumentError.value(text, 'text', 'Message cannot be empty.');
    }

    await _applyLanguage(_languageFor(trimmedText));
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
