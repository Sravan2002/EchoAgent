import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/call_transcript.dart';
import 'package:mobile_app/screens/history_screen.dart';
import 'package:mobile_app/services/call_history_service.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('CallHistoryService', () {
    late CallHistoryService service;

    setUp(() {
      SharedPreferences.setMockInitialValues({});
      service = CallHistoryService();
    });

    test('saves, edits by upserting the id, and loads newest first', () async {
      final older = CallTranscript(
        id: 'older',
        createdAt: DateTime(2025, 1, 1),
        contactName: 'Alex',
        transcript: 'Older transcript',
      );
      final newer = CallTranscript(
        id: 'newer',
        createdAt: DateTime(2025, 2, 1),
        phoneNumber: '555-0100',
        transcript: 'Newer transcript',
      );

      await service.saveTranscript(older);
      await service.saveTranscript(newer);
      await service.saveTranscript(
        CallTranscript(
          id: 'older',
          createdAt: older.createdAt,
          contactName: 'Alex edited',
          transcript: 'Updated transcript',
        ),
      );

      final loaded = await service.loadTranscripts();
      expect(loaded.map((item) => item.id), ['newer', 'older']);
      expect(loaded.last.contactName, 'Alex edited');
      expect(loaded.last.transcript, 'Updated transcript');
    });

    test('deletes a transcript without removing other entries', () async {
      await service.saveTranscript(
        CallTranscript(
          id: 'keep',
          createdAt: DateTime(2025),
          transcript: 'Keep',
        ),
      );
      await service.saveTranscript(
        CallTranscript(
          id: 'delete',
          createdAt: DateTime(2025, 2),
          transcript: 'Delete',
        ),
      );

      await service.deleteTranscript('delete');

      expect((await service.loadTranscripts()).map((item) => item.id), [
        'keep',
      ]);
    });

    test('clears all saved transcripts', () async {
      await service.saveTranscript(
        CallTranscript(id: 'one', createdAt: DateTime(2025), transcript: 'One'),
      );
      await service.saveTranscript(
        CallTranscript(
          id: 'two',
          createdAt: DateTime(2025, 2),
          transcript: 'Two',
        ),
      );

      await service.clearHistory();

      expect(await service.loadTranscripts(), isEmpty);
    });

    test('reports malformed stored data without overwriting it', () async {
      const corruptData = '{"not":"a list"}';
      SharedPreferences.setMockInitialValues({
        CallHistoryService.storageKey: corruptData,
      });

      await expectLater(
        service.loadTranscripts(),
        throwsA(isA<CallHistoryFormatException>()),
      );
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getString(CallHistoryService.storageKey), corruptData);
    });
  });

  group('HistoryScreen', () {
    setUp(() {
      SharedPreferences.setMockInitialValues({});
    });

    testWidgets('empty state explains manual transcripts and local privacy', (
      tester,
    ) async {
      await tester.pumpWidget(const MaterialApp(home: HistoryScreen()));
      await tester.pumpAndSettle();

      expect(find.text('No transcripts yet'), findsOneWidget);
      expect(
        find.textContaining('Call transcription is not connected yet'),
        findsOneWidget,
      );
      expect(find.text('Add transcript manually'), findsOneWidget);
      expect(find.textContaining('not sent over the network'), findsOneWidget);
    });

    testWidgets('manually adds, opens, and confirms deletion of a transcript', (
      tester,
    ) async {
      await tester.pumpWidget(const MaterialApp(home: HistoryScreen()));
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('emptyAddTranscriptButton')));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byKey(const Key('contactNameField')),
        'Morgan',
      );
      await tester.enterText(
        find.byKey(const Key('transcriptField')),
        'A manually pasted call transcript.',
      );
      await tester.tap(find.byKey(const Key('saveTranscriptButton')));
      await tester.pumpAndSettle();

      expect(find.text('Morgan'), findsOneWidget);
      await tester.tap(find.byType(ListTile).first);
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('transcriptDetailsText')), findsOneWidget);
      await tester.tap(find.byTooltip('Delete transcript'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('confirmDeleteTranscriptButton')));
      await tester.pumpAndSettle();

      expect(find.text('No transcripts yet'), findsOneWidget);
      final prefs = await SharedPreferences.getInstance();
      expect(
        jsonDecode(prefs.getString(CallHistoryService.storageKey)!),
        isEmpty,
      );
    });
  });
}
