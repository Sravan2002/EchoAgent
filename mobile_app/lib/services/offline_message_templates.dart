import 'device_context_service.dart';

/// Short, honest messages built on the phone when the AI service is
/// unavailable.
///
/// English only: the app has no language setting (AI requests always use
/// "Tinglish"), and there is no safe way to translate offline.
class OfflineMessageTemplates {
  const OfflineMessageTemplates._();

  static const Set<String> _supportedModes = {
    'busy',
    'emergency',
    'travel',
    'hospital',
  };

  static bool isSupported(String mode) =>
      _supportedModes.contains(mode.trim().toLowerCase());

  /// Returns null for modes without an offline template (e.g. Broadcast).
  /// A location is mentioned only when [deviceContext] really has one.
  static String? build({
    required String mode,
    required List<String> contactNames,
    DeviceContext? deviceContext,
  }) {
    final key = mode.trim().toLowerCase();
    if (!_supportedModes.contains(key)) {
      return null;
    }

    final body = switch (key) {
      'busy' =>
        "I'm busy right now and can't talk. I'll get back to you as soon as I can.",
      'emergency' =>
        'I need help urgently. Please call me back as soon as you see this.',
      'travel' =>
        "I'm travelling right now, so I may be slow to reply. I'll get back to you when I can.",
      _ =>
        "I'm at the hospital right now and may be slow to reply. I'll update you when I can.",
    };

    final includeLocation = key != 'busy' && deviceContext?.hasLocation == true;
    final location = includeLocation
        ? '\nMy location: ${deviceContext!.mapsLink}'
        : '';

    return '${_greeting(contactNames)} $body$location';
  }

  static String notice(String mode) {
    const base =
        'Offline template, not AI-generated. EchoAgent could not reach the '
        'AI service, so this short message was built on your phone. '
        'Edit it freely or retry with AI.';
    if (mode.trim().toLowerCase() == 'emergency') {
      return '$base If this is a life-threatening emergency, call your local '
          'emergency number instead of relying on this message.';
    }
    return base;
  }

  static String _greeting(List<String> contactNames) {
    final names = <String>[];
    for (final name in contactNames) {
      final trimmed = name.trim();
      if (trimmed.isNotEmpty && !names.contains(trimmed)) {
        names.add(trimmed);
      }
    }

    return switch (names.length) {
      0 => 'Hi,',
      1 => 'Hi ${names.first},',
      2 || 3 =>
        'Hi ${names.sublist(0, names.length - 1).join(', ')} '
            'and ${names.last},',
      _ => 'Hi all,',
    };
  }
}
