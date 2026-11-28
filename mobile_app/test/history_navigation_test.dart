import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:mobile_app/models/call_transcript.dart';
import 'package:mobile_app/screens/main_shell.dart';
import 'package:mobile_app/services/call_history_service.dart';

void main() {
  testWidgets('switches between Home and History and preserves Home', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(home: MainShell(historyService: _FakeCallHistoryService())),
    );
    await tester.pumpAndSettle();

    expect(find.text('Communication Modes'), findsOneWidget);
    expect(find.byType(BottomNavigationBar), findsOneWidget);
    expect(
      tester
          .widget<BottomNavigationBar>(find.byType(BottomNavigationBar))
          .currentIndex,
      0,
    );

    await tester.tap(find.text('History'));
    await tester.pumpAndSettle();

    expect(find.text('Call history'), findsOneWidget);
    expect(
      tester
          .widget<BottomNavigationBar>(find.byType(BottomNavigationBar))
          .currentIndex,
      1,
    );

    await tester.tap(find.text('Home'));
    await tester.pumpAndSettle();

    expect(
      tester
          .widget<BottomNavigationBar>(find.byType(BottomNavigationBar))
          .currentIndex,
      0,
    );
    expect(find.text('Communication Modes'), findsOneWidget);
    expect(find.text('Personalization'), findsOneWidget);
    expect(find.text('Call history'), findsNothing);
    expect(tester.takeException(), isNull);
  });
}

class _FakeCallHistoryService extends CallHistoryService {
  @override
  Future<List<CallTranscript>> loadTranscripts() async => [];
}
