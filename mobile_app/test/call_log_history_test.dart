import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/call_transcript.dart';
import 'package:mobile_app/screens/history_screen.dart';
import 'package:mobile_app/screens/main_shell.dart';
import 'package:mobile_app/services/call_history_service.dart';
import 'package:shared_preferences/shared_preferences.dart';

CallTranscript missedCall() => CallTranscript(
  id: 'call-1',
  createdAt: DateTime(2026, 5, 1, 9, 30),
  phoneNumber: '+15550100',
  transcript: '',
  status: 'missed',
  source: CallTranscript.callLogSource,
  direction: 'incoming',
  disconnectCause: 'missed',
);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('history shows a missed call-log entry distinctly', (
    tester,
  ) async {
    final service = CallHistoryService();
    await service.saveTranscript(missedCall());
    await service.saveTranscript(
      CallTranscript(
        id: 'manual-1',
        createdAt: DateTime(2026, 4, 30),
        contactName: 'Morgan',
        transcript: 'Typed notes',
      ),
    );

    await tester.pumpWidget(
      MaterialApp(home: HistoryScreen(historyService: service)),
    );
    await tester.pumpAndSettle();

    expect(find.text('+•••• 0100'), findsOneWidget);
    expect(find.text('+15550100'), findsNothing);
    expect(find.text('Missed call'), findsOneWidget);
    expect(find.byIcon(Icons.call_missed), findsOneWidget);
    expect(find.text('Call log only · audio not transcribed'), findsOneWidget);
    expect(find.text('Typed notes'), findsOneWidget);

    await tester.tap(find.byKey(const Key('transcriptTile-call-1')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('callLogNoTranscriptNote')), findsOneWidget);
    expect(find.textContaining('not recorded or transcribed'), findsWidgets);
    expect(find.byKey(const Key('transcriptDetailsText')), findsNothing);
    expect(find.byKey(const Key('editTranscript-call-1')), findsNothing);
    expect(find.textContaining('Number: +15550100'), findsOneWidget);
    expect(find.textContaining('Not connected'), findsOneWidget);
  });

  testWidgets('shows duration for a completed outgoing call', (tester) async {
    final service = CallHistoryService();
    await service.saveTranscript(
      CallTranscript(
        id: 'call-2',
        createdAt: DateTime(2026, 5, 2),
        phoneNumber: '5550111',
        transcript: '',
        status: 'completed',
        source: CallTranscript.callLogSource,
        direction: 'outgoing',
        durationSeconds: 125,
      ),
    );
    await tester.pumpWidget(
      MaterialApp(home: HistoryScreen(historyService: service)),
    );
    await tester.pumpAndSettle();

    expect(find.text('Outgoing call · 2m 05s'), findsOneWidget);
    expect(find.byIcon(Icons.call_made), findsOneWidget);
  });

  testWidgets('MainShell opens a prefilled dialer for a pending dial number', (
    tester,
  ) async {
    const channel = MethodChannel('echoagent/call');
    final calls = <String>[];
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          calls.add(call.method);
          if (call.method == 'consumePendingDialNumber') return '5550123';
          if (call.method == 'drainCallEvents') return [];
          return null;
        });
    addTearDown(() {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, null);
    });

    await tester.pumpWidget(
      MaterialApp(
        home: MainShell(
          historyService: CallHistoryService(),
          callChannel: channel,
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Dialer'), findsOneWidget);
    expect(find.text('5550123'), findsOneWidget);
    expect(calls, isNot(contains('placeCall')));
  });

  testWidgets('MainShell drains events again on app resume', (tester) async {
    const channel = MethodChannel('echoagent/call');
    var drains = 0;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          if (call.method == 'drainCallEvents') {
            drains++;
            return [];
          }
          return null;
        });
    addTearDown(() {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, null);
    });

    await tester.pumpWidget(
      MaterialApp(
        home: MainShell(
          historyService: CallHistoryService(),
          callChannel: channel,
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(drains, 1);

    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(drains, 2);
  });
}
