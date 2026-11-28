import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/call_transcript.dart';
import 'package:mobile_app/services/call_event_service.dart';
import 'package:mobile_app/services/call_history_service.dart';
import 'package:shared_preferences/shared_preferences.dart';

Map<String, Object?> event(
  String id,
  String state, {
  String direction = 'incoming',
  String? number = '+15550100',
  int started = 1000000,
  int? answered,
  int? ended,
  String? cause,
}) => {
  'id': id,
  'number': number,
  'direction': direction,
  'state': state,
  'startedAtMillis': started,
  'answeredAtMillis': answered,
  'endedAtMillis': ended,
  'disconnectCause': cause,
};

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const channel = MethodChannel('echoagent/call');
  late CallHistoryService history;
  late CallEventService service;
  late List<Object?> drainResult;
  String? pendingNumber;
  late int drainCalls;

  setUp(() {
    SharedPreferences.setMockInitialValues({});
    history = CallHistoryService();
    drainResult = [];
    pendingNumber = null;
    drainCalls = 0;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          switch (call.method) {
            case 'drainCallEvents':
              drainCalls++;
              return drainResult;
            case 'consumePendingDialNumber':
              final number = pendingNumber;
              pendingNumber = null;
              return number;
          }
          return null;
        });
    service = CallEventService(historyService: history, channel: channel);
  });

  tearDown(() {
    service.dispose();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null);
  });

  test('merges state updates into one record written on ended', () async {
    await service.handleEvent(event('a', 'ringing'));
    await service.handleEvent(event('a', 'active', answered: 1005000));
    expect(await history.loadTranscripts(), isEmpty);

    await service.handleEvent(
      event('a', 'ended', answered: 1005000, ended: 1065000, cause: 'remote'),
    );

    final records = await history.loadTranscripts();
    expect(records, hasLength(1));
    final record = records.single;
    expect(record.id, 'call-a');
    expect(record.isCallLog, isTrue);
    expect(record.isManualEntry, isFalse);
    expect(record.direction, 'incoming');
    expect(record.phoneNumber, '+15550100');
    expect(record.status, 'completed');
    expect(record.durationSeconds, 60);
    expect(record.transcript, isEmpty);
    expect(record.segments, isEmpty);
  });

  test('de-duplicates repeated ended events and drain replays', () async {
    final ended = event('b', 'ended', ended: 1002000, cause: 'missed');
    await service.handleEvent(ended);
    await service.handleEvent(ended);
    drainResult = [event('b', 'ringing'), ended];
    await service.drain();

    final records = await history.loadTranscripts();
    expect(records, hasLength(1));
    expect(records.single.status, 'missed');
    expect(records.single.durationSeconds, isNull);
    expect(service.historyRevision.value, 1);
  });

  test('ended is terminal even when older events arrive afterwards', () async {
    await service.handleEvent(
      event(
        'c',
        'ended',
        direction: 'outgoing',
        ended: 1004000,
        cause: 'local',
      ),
    );
    await service.handleEvent(event('c', 'active', direction: 'outgoing'));

    final record = (await history.loadTranscripts()).single;
    expect(record.direction, 'outgoing');
    expect(record.status, 'cancelled');
    expect(record.disconnectCause, 'local');
  });

  test('maps disconnect causes to outcomes', () {
    String outcome(String direction, String? cause, {int? answered}) =>
        NativeCallState.fromEvent(
          event(
            'x',
            'ended',
            direction: direction,
            cause: cause,
            answered: answered,
            ended: 2000000,
          ),
        )!.outcome;

    expect(outcome('incoming', 'missed'), 'missed');
    expect(outcome('incoming', 'rejected'), 'rejected');
    expect(outcome('incoming', 'local'), 'rejected');
    expect(outcome('outgoing', 'remote'), 'no_answer');
    expect(outcome('outgoing', 'busy'), 'busy');
    expect(outcome('outgoing', 'error'), 'failed');
    expect(outcome('outgoing', 'remote', answered: 1500000), 'completed');
  });

  test('start drains queued events and handles live onCallEvent', () async {
    drainResult = [event('d', 'ended', ended: 1003000, cause: 'missed')];
    await service.start();
    expect(drainCalls, 1);
    expect(await history.loadTranscripts(), hasLength(1));

    await TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .handlePlatformMessage(
          channel.name,
          channel.codec.encodeMethodCall(
            MethodCall(
              'onCallEvent',
              event('e', 'ended', direction: 'outgoing', ended: 1009000),
            ),
          ),
          (_) {},
        );

    final ids = (await history.loadTranscripts()).map((r) => r.id).toSet();
    expect(ids, {'call-d', 'call-e'});
  });

  test('ignores malformed events and sanitizes numbers', () async {
    await service.handleEvent('nope');
    await service.handleEvent({'state': 'ended'});
    await service.handleEvent(
      event('f', 'ended', number: 'tel:+1 (555) 010-0<script>', ended: 1001000),
    );
    final record = (await history.loadTranscripts()).single;
    expect(record.phoneNumber, '+15550100');

    await service.handleEvent(event('g', 'ended', number: '', ended: 1001000));
    final unknown = (await history.loadTranscripts()).firstWhere(
      (r) => r.id == 'call-g',
    );
    expect(unknown.phoneNumber, isNull);
  });

  test('consumePendingDialNumber returns and clears the number', () async {
    pendingNumber = '5550100';
    expect(await service.consumePendingDialNumber(), '5550100');
    expect(await service.consumePendingDialNumber(), isNull);
  });

  test('call-log records round-trip JSON and never go to the API', () {
    final record = NativeCallState.fromEvent(
      event('h', 'ended', ended: 1001000, cause: 'missed'),
    )!.toTranscript();
    final restored = CallTranscript.fromJson(record.toJson());
    expect(restored.isCallLog, isTrue);
    expect(restored.direction, 'incoming');
    expect(restored.disconnectCause, 'missed');
    expect(() => restored.toApiJson(), throwsStateError);
    expect(maskPhoneNumber('+15550100'), '+•••• 0100');
  });
}
