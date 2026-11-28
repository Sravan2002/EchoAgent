import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../models/call_transcript.dart';
import 'call_history_service.dart';

/// Default platform channel shared by the dialer, call setup and call events.
const MethodChannel defaultCallChannel = MethodChannel('echoagent/call');

/// Latest known state of one native call, merged from any number of events.
class NativeCallState {
  NativeCallState({
    required this.id,
    required this.direction,
    required this.state,
    required this.startedAt,
    this.number,
    this.answeredAt,
    this.endedAt,
    this.disconnectCause,
  });

  final String id;
  String direction;
  String state;
  String? number;
  DateTime startedAt;
  DateTime? answeredAt;
  DateTime? endedAt;
  String? disconnectCause;

  bool get isEnded => state == 'ended';

  /// Parses a native event map; returns null when it is unusable.
  static NativeCallState? fromEvent(Object? raw) {
    if (raw is! Map) return null;
    final id = raw['id'];
    if (id is! String || id.isEmpty) return null;
    final state = raw['state'];
    if (state is! String) return null;
    final direction = raw['direction'] == 'incoming' ? 'incoming' : 'outgoing';
    final startedAt = _millis(raw['startedAtMillis']);
    return NativeCallState(
      id: id,
      direction: direction,
      state: state,
      number: sanitizePhoneNumber(raw['number']),
      startedAt: startedAt ?? DateTime.now(),
      answeredAt: _millis(raw['answeredAtMillis']),
      endedAt: _millis(raw['endedAtMillis']),
      disconnectCause: raw['disconnectCause'] is String
          ? raw['disconnectCause'] as String
          : null,
    );
  }

  /// Merges a newer event for the same call into this record.
  void merge(NativeCallState update) {
    if (!isEnded) state = update.state;
    number ??= update.number;
    answeredAt ??= update.answeredAt;
    endedAt ??= update.endedAt;
    disconnectCause ??= update.disconnectCause;
    if (update.startedAt.isBefore(startedAt)) startedAt = update.startedAt;
  }

  static DateTime? _millis(Object? value) {
    if (value is! num || value <= 0) return null;
    return DateTime.fromMillisecondsSinceEpoch(value.toInt());
  }

  /// Outcome label stored as the record status.
  String get outcome {
    if (answeredAt != null) return 'completed';
    switch (disconnectCause) {
      case 'rejected':
        return 'rejected';
      case 'busy':
        return 'busy';
      case 'error':
        return 'failed';
    }
    if (direction == 'incoming') {
      return disconnectCause == 'local' ? 'rejected' : 'missed';
    }
    return disconnectCause == 'local' ? 'cancelled' : 'no_answer';
  }

  int? get durationSeconds {
    final answered = answeredAt;
    final ended = endedAt;
    if (answered == null || ended == null) return null;
    final seconds = ended.difference(answered).inSeconds;
    return seconds < 0 ? 0 : seconds;
  }

  CallTranscript toTranscript() {
    return CallTranscript(
      id: 'call-$id',
      createdAt: startedAt,
      phoneNumber: number,
      transcript: '',
      startedAt: startedAt,
      endedAt: endedAt,
      status: outcome,
      source: CallTranscript.callLogSource,
      direction: direction,
      durationSeconds: durationSeconds,
      disconnectCause: disconnectCause,
    );
  }
}

/// Keeps only characters valid in a dialable number and caps its length.
String? sanitizePhoneNumber(Object? value) {
  if (value is! String) return null;
  final cleaned = value.replaceAll(RegExp(r'[^0-9+*#]'), '');
  if (cleaned.isEmpty) return null;
  return cleaned.length > 32 ? cleaned.substring(0, 32) : cleaned;
}

/// Turns native call events into local call-log history records.
///
/// Only call metadata (number, direction, times, outcome) is stored, and only
/// on this device. Call audio is never captured or transcribed here.
class CallEventService {
  CallEventService({required this.historyService, MethodChannel? channel})
    : channel = channel ?? defaultCallChannel;

  final CallHistoryService historyService;
  final MethodChannel channel;

  /// Incremented whenever a call record was written to history.
  final ValueNotifier<int> historyRevision = ValueNotifier<int>(0);

  final Map<String, NativeCallState> _active = {};
  final Set<String> _finalized = {};
  Future<void> _queue = Future<void>.value();
  bool _started = false;
  bool _disposed = false;

  /// Attaches the live-event handler and drains events queued natively.
  Future<void> start() async {
    if (_started) return;
    _started = true;
    channel.setMethodCallHandler(_handleMethodCall);
    await drain();
  }

  Future<dynamic> _handleMethodCall(MethodCall call) async {
    if (call.method == 'onCallEvent') {
      await handleEvent(call.arguments);
    }
    return null;
  }

  /// Fetches events recorded natively while Flutter was not listening.
  Future<void> drain() async {
    try {
      final events = await channel.invokeMethod<List<dynamic>>(
        'drainCallEvents',
      );
      for (final event in events ?? const <dynamic>[]) {
        await handleEvent(event);
      }
    } on MissingPluginException {
      // Not running on a platform with the native call bridge.
    } on PlatformException catch (error) {
      debugPrint('drainCallEvents failed: ${error.code}');
    }
  }

  /// Returns a number handed over by an ACTION_DIAL / tel: intent, if any.
  Future<String?> consumePendingDialNumber() async {
    try {
      final number = await channel.invokeMethod<String?>(
        'consumePendingDialNumber',
      );
      return sanitizePhoneNumber(number);
    } on MissingPluginException {
      return null;
    } on PlatformException {
      return null;
    }
  }

  /// Merges one event; an `ended` event persists the call-log record.
  Future<void> handleEvent(Object? raw) {
    final update = NativeCallState.fromEvent(raw);
    if (update == null) return Future<void>.value();
    final done = _queue.then((_) => _apply(update));
    _queue = done.catchError((Object _) {});
    return done;
  }

  Future<void> _apply(NativeCallState update) async {
    if (_finalized.contains(update.id)) return;
    final current = _active[update.id];
    if (current == null) {
      _active[update.id] = update;
    } else {
      current.merge(update);
    }
    final merged = _active[update.id]!;
    if (!merged.isEnded) return;

    try {
      await historyService.saveTranscript(merged.toTranscript());
    } catch (error) {
      debugPrint('Could not save call log: $error');
      return;
    }
    _finalized.add(merged.id);
    _active.remove(merged.id);
    if (!_disposed) historyRevision.value++;
  }

  void dispose() {
    _disposed = true;
    if (_started) channel.setMethodCallHandler(null);
    historyRevision.dispose();
  }
}
