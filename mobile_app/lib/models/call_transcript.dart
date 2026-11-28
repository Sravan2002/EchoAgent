class CallTranscript {
  const CallTranscript({
    required this.id,
    required this.createdAt,
    required this.transcript,
    this.contactName,
    this.phoneNumber,
    this.segments = const [],
    this.startedAt,
    this.endedAt,
    this.status = 'manual_entry',
    this.source = manualSource,
    this.summary,
    this.intent,
    this.urgency,
    this.extractedDetails,
    this.modeClassification,
    this.direction,
    this.durationSeconds,
    this.disconnectCause,
  });

  static const String manualSource = 'manual';
  static const String callLogSource = 'call_log';
  static const Set<String> supportedBackendSources = {
    'recorded_audio',
    'in_app_microphone',
    'bluetooth_hfp',
  };

  final String id;
  final DateTime createdAt;
  final String? contactName;
  final String? phoneNumber;
  final String transcript;
  final List<TranscriptSegment> segments;
  final DateTime? startedAt;
  final DateTime? endedAt;
  final String? status;
  final String? source;
  final String? summary;
  final String? intent;
  final String? urgency;
  final Map<String, dynamic>? extractedDetails;
  final String? modeClassification;

  /// 'incoming' or 'outgoing'; only set for [callLogSource] records.
  final String? direction;
  final int? durationSeconds;

  /// Raw native disconnect cause (e.g. 'missed', 'rejected', 'local').
  final String? disconnectCause;

  /// Metadata-only record of a phone call made or received through the
  /// native dialer. It never holds call audio or transcript text.
  bool get isCallLog => source == callLogSource;

  /// Records that are only ever kept on this device.
  bool get isLocalOnly => isManualEntry || isCallLog;

  bool get isManualEntry =>
      source == null || source == manualSource || status == 'manual_entry';

  bool get isSupportedBackendSource => supportedBackendSources.contains(source);

  factory CallTranscript.fromJson(
    Map<String, dynamic> json, {
    String defaultSource = manualSource,
  }) {
    final id = _firstValue(json, const ['id', 'session_id', 'sessionId']);
    final createdAt = _firstValue(json, const [
      'createdAt',
      'created_at',
      'startedAt',
      'started_at',
      'timestamp',
    ]);
    final rawSegments = _firstValue(json, const [
      'segments',
      'transcript_segments',
      'transcriptSegments',
    ]);
    final segments = rawSegments is List
        ? rawSegments
              .whereType<Map>()
              .map(
                (segment) => TranscriptSegment.fromJson(
                  Map<String, dynamic>.from(segment),
                ),
              )
              .toList()
        : <TranscriptSegment>[];
    final rawTranscript = _firstValue(json, const [
      'transcript',
      'full_transcript',
      'fullTranscript',
      'text',
    ]);
    final transcript = rawTranscript is String
        ? rawTranscript
        : segments.map((segment) => segment.text).join('\n');

    if ((id is! String && id is! num) || id == null || '$id'.isEmpty) {
      throw const FormatException('Transcript id must be a non-empty string.');
    }
    if (createdAt is! String) {
      throw const FormatException('Transcript createdAt must be a string.');
    }
    if (rawTranscript != null && rawTranscript is! String) {
      throw const FormatException('Transcript text must be a string.');
    }
    if (rawTranscript == null && segments.isEmpty) {
      throw const FormatException('Transcript text or segments are required.');
    }

    final parsedDate = DateTime.tryParse(createdAt);
    if (parsedDate == null) {
      throw const FormatException('Transcript createdAt is not a valid date.');
    }

    final contactName = _firstValue(json, const [
      'contactName',
      'contact_name',
      'caller_name',
      'callerName',
    ]);
    final phoneNumber = _firstValue(json, const [
      'phoneNumber',
      'phone_number',
    ]);
    final startedAt = _optionalDate(
      _firstValue(json, const ['startedAt', 'started_at']),
      'startedAt',
    );
    final endedAt = _optionalDate(
      _firstValue(json, const ['endedAt', 'ended_at']),
      'endedAt',
    );
    final status = _firstValue(json, const ['status', 'state']);
    final source = _firstValue(json, const ['source', 'origin']);
    final summary = _firstValue(json, const ['summary']);
    final intent = _firstValue(json, const ['intent']);
    final urgency = _firstValue(json, const ['urgency']);
    final extractedDetails = _firstValue(json, const [
      'extractedDetails',
      'extracted_details',
    ]);
    final modeClassification = _firstValue(json, const [
      'modeClassification',
      'mode_classification',
    ]);
    final direction = _firstValue(json, const ['direction']);
    final durationSeconds = _firstValue(json, const ['durationSeconds']);
    final disconnectCause = _firstValue(json, const ['disconnectCause']);

    _validateOptionalString(direction, 'direction');
    _validateOptionalString(disconnectCause, 'disconnect cause');
    final parsedDuration = _optionalInteger(durationSeconds, 'duration');
    _validateOptionalString(contactName, 'caller name');
    _validateOptionalString(phoneNumber, 'phone number');
    _validateOptionalString(status, 'status');
    _validateOptionalString(source, 'source');
    _validateOptionalString(summary, 'summary');
    _validateOptionalString(intent, 'intent');
    _validateOptionalString(urgency, 'urgency');
    _validateOptionalString(modeClassification, 'mode classification');
    if (extractedDetails != null && extractedDetails is! Map) {
      throw const FormatException(
        'Transcript extracted details must be an object.',
      );
    }

    final resolvedSource = source as String? ?? defaultSource;
    return CallTranscript(
      id: '$id',
      createdAt: parsedDate,
      contactName: contactName as String?,
      phoneNumber: phoneNumber as String?,
      transcript: transcript,
      segments: segments,
      startedAt: startedAt,
      endedAt: endedAt,
      status:
          status as String? ??
          (resolvedSource == manualSource ? 'manual_entry' : null),
      source: resolvedSource,
      summary: summary as String?,
      intent: intent as String?,
      urgency: urgency as String?,
      extractedDetails: extractedDetails == null
          ? null
          : Map<String, dynamic>.from(extractedDetails as Map),
      modeClassification: modeClassification as String?,
      direction: direction as String?,
      durationSeconds: parsedDuration,
      disconnectCause: disconnectCause as String?,
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'createdAt': createdAt.toIso8601String(),
    'contactName': contactName,
    'phoneNumber': phoneNumber,
    'transcript': transcript,
    'segments': segments.map((segment) => segment.toJson()).toList(),
    'startedAt': startedAt?.toIso8601String(),
    'endedAt': endedAt?.toIso8601String(),
    'status': status,
    'source': source,
    'summary': summary,
    'intent': intent,
    'urgency': urgency,
    'extractedDetails': extractedDetails,
    'modeClassification': modeClassification,
    'direction': direction,
    'durationSeconds': durationSeconds,
    'disconnectCause': disconnectCause,
  };

  Map<String, dynamic> toApiJson() {
    if (isManualEntry) {
      throw StateError('Manual entries cannot be sent to call history API.');
    }
    if (isCallLog) {
      throw StateError('Call-log records stay on this device.');
    }
    return {
      'source': source,
      'status': status,
      'caller_name': contactName,
      'phone_number': phoneNumber,
      'created_at': createdAt.toIso8601String(),
      'transcript_segments': segments
          .map((segment) => segment.toApiJson())
          .toList(),
      'summary': summary,
      'intent': intent,
      'urgency': urgency,
      'extracted_details': extractedDetails,
      'mode_classification': modeClassification,
    };
  }
}

class TranscriptSegment {
  TranscriptSegment({
    required this.text,
    this.id,
    this.speaker,
    int? startMs,
    int? endMs,
    double? startSeconds,
    double? endSeconds,
    this.confidence,
  }) : startMs =
           startMs ??
           (startSeconds == null ? null : (startSeconds * 1000).round()),
       endMs =
           endMs ?? (endSeconds == null ? null : (endSeconds * 1000).round());

  final String? id;
  final String text;
  final String? speaker;
  final int? startMs;
  final int? endMs;
  final double? confidence;

  double? get startSeconds => startMs == null ? null : startMs! / 1000;
  double? get endSeconds => endMs == null ? null : endMs! / 1000;

  factory TranscriptSegment.fromJson(Map<String, dynamic> json) {
    final id = _firstValue(json, const ['id']);
    final text = _firstValue(json, const ['text', 'transcript']);
    final speaker = _firstValue(json, const ['speaker', 'speaker_name']);
    final start = _firstValue(json, const [
      'start_ms',
      'startMs',
      'startMilliseconds',
    ]);
    final end = _firstValue(json, const ['end_ms', 'endMs', 'endMilliseconds']);
    final legacyStart = _firstValue(json, const [
      'startSeconds',
      'start_seconds',
      'start',
      'start_time',
    ]);
    final legacyEnd = _firstValue(json, const [
      'endSeconds',
      'end_seconds',
      'end',
      'end_time',
    ]);
    final confidence = _firstValue(json, const ['confidence']);

    if (id != null && id is! String && id is! num) {
      throw const FormatException(
        'Transcript segment id must be a string or number.',
      );
    }
    if (text is! String) {
      throw const FormatException('Transcript segment text must be a string.');
    }
    if (speaker != null && speaker is! String) {
      throw const FormatException(
        'Transcript segment speaker must be a string.',
      );
    }
    if (confidence != null && confidence is! num) {
      throw const FormatException(
        'Transcript segment confidence must be a number.',
      );
    }
    return TranscriptSegment(
      id: id?.toString(),
      text: text,
      speaker: speaker as String?,
      startMs: start == null
          ? _legacyMilliseconds(legacyStart, 'segment start')
          : _optionalInteger(start, 'segment start'),
      endMs: end == null
          ? _legacyMilliseconds(legacyEnd, 'segment end')
          : _optionalInteger(end, 'segment end'),
      confidence: (confidence as num?)?.toDouble(),
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'text': text,
    'speaker': speaker,
    'startMs': startMs,
    'endMs': endMs,
    'confidence': confidence,
  };

  Map<String, dynamic> toApiJson() => {
    'id': id,
    'start_ms': startMs,
    'end_ms': endMs,
    'text': text,
    'speaker': speaker,
    'confidence': confidence,
  };
}

/// Shortens a phone number for list display, keeping only the last 4 digits.
String maskPhoneNumber(String number) {
  final trimmed = number.trim();
  if (trimmed.length <= 4) return trimmed;
  final prefix = trimmed.startsWith('+') ? '+' : '';
  return '$prefix•••• ${trimmed.substring(trimmed.length - 4)}';
}

Object? _firstValue(Map<String, dynamic> json, List<String> keys) {
  for (final key in keys) {
    if (json.containsKey(key) && json[key] != null) return json[key];
  }
  return null;
}

void _validateOptionalString(Object? value, String name) {
  if (value != null && value is! String) {
    throw FormatException('Transcript $name must be a string.');
  }
}

DateTime? _optionalDate(Object? value, String name) {
  if (value == null) return null;
  if (value is! String) {
    throw FormatException('Transcript $name must be a string.');
  }
  final date = DateTime.tryParse(value);
  if (date == null) {
    throw FormatException('Transcript $name is not a valid date.');
  }
  return date;
}

int? _optionalInteger(Object? value, String name) {
  if (value == null) return null;
  if (value is! num || value % 1 != 0) {
    throw FormatException('Transcript $name must be an integer.');
  }
  return value.toInt();
}

int? _legacyMilliseconds(Object? value, String name) {
  final seconds = _optionalNumber(value, name);
  return seconds == null ? null : (seconds * 1000).round();
}

double? _optionalNumber(Object? value, String name) {
  if (value == null) return null;
  if (value is! num) {
    throw FormatException('Transcript $name must be a number.');
  }
  return value.toDouble();
}
