import 'package:speech_to_text/speech_to_text.dart';

class SpeechService {
  final SpeechToText _speechToText = SpeechToText();

  bool _isInitialized = false;

  bool get isListening => _speechToText.isListening;

  bool get isAvailable => _speechToText.isAvailable;

  Future<bool> initialize() async {
    if (_isInitialized) {
      return _speechToText.isAvailable;
    }

    try {
      _isInitialized = await _speechToText.initialize();

      return _isInitialized;
    } catch (_) {
      return false;
    }
  }

  Future<bool> startListening({
    required Function(String text) onResult,
    String? localeId,
  }) async {
    final available = await initialize();

    if (!available) {
      return false;
    }

    await _speechToText.listen(
      onResult: (result) {
        onResult(result.recognizedWords);
      },
      listenOptions: SpeechListenOptions(
        localeId: localeId,
        listenMode: ListenMode.confirmation,
        partialResults: true,
        cancelOnError: true,
      ),
    );

    return true;
  }

  Future<void> stopListening() async {
    if (_speechToText.isListening) {
      await _speechToText.stop();
    }
  }

  Future<void> cancelListening() async {
    if (_speechToText.isListening) {
      await _speechToText.cancel();
    }
  }
}
