import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/screens/dashboard_screen.dart';

void main() {
  testWidgets('shows the five implemented communication modes', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const MaterialApp(home: DashboardScreen()));

    expect(find.text('5 modes'), findsOneWidget);
    expect(find.text('6 modes'), findsNothing);
    for (final mode in [
      'Busy',
      'Emergency',
      'Travel',
      'Hospital',
      'Broadcast',
    ]) {
      expect(find.text(mode), findsOneWidget);
    }
  });

  testWidgets('marks settings unavailable and non-interactive', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const MaterialApp(home: DashboardScreen()));

    final settingsButton = tester.widget<IconButton>(
      find.byKey(const Key('settingsUnavailableButton')),
    );

    expect(settingsButton.onPressed, isNull);
    expect(settingsButton.tooltip, 'Settings unavailable');
  });

  testWidgets('the AI hero card opens the voice command screen', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const MaterialApp(home: DashboardScreen()));

    await tester.tap(find.text('Communicate smarter.'));
    // Avoid pumpAndSettle: the real SpeechService's initializing spinner is
    // an indeterminate animation that never "settles" on its own.
    await tester.pump();
    await tester.pump();

    expect(find.text('Voice Commands'), findsOneWidget);
  });
}
