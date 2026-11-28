import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/main.dart';
import 'package:mobile_app/screens/splash_screen.dart';

void main() {
  testWidgets('app starts even when notification init throws', (tester) async {
    final logs = <String>[];
    final originalDebugPrint = debugPrint;
    debugPrint = (String? message, {int? wrapWidth}) => logs.add(message ?? '');

    var calls = 0;
    startEchoAgent(
      initializeNotifications: () async {
        calls++;
        throw StateError('plugin exploded for jordan@example.com');
      },
    );
    await tester.pump();

    expect(find.byType(EchoAgentApp), findsOneWidget);
    expect(find.byType(SplashScreen), findsOneWidget);
    expect(calls, 1);
    expect(tester.takeException(), isNull);
    expect(logs.join(), contains('StateError'));
    expect(logs.join(), isNot(contains('jordan@example.com')));
    debugPrint = originalDebugPrint;

    await _letSplashFinish(tester);
  });

  testWidgets('app starts without waiting for a hanging notification init', (
    tester,
  ) async {
    final never = Completer<void>();

    await tester.pumpWidget(const SizedBox.shrink());
    startEchoAgent(initializeNotifications: () => never.future);
    await tester.pump();

    expect(find.byType(SplashScreen), findsOneWidget);
    expect(tester.takeException(), isNull);

    await _letSplashFinish(tester);
  });

  testWidgets('app starts when notification init throws synchronously', (
    tester,
  ) async {
    await tester.pumpWidget(const SizedBox.shrink());
    startEchoAgent(initializeNotifications: () => throw StateError('boom'));
    await tester.pump();

    expect(find.byType(SplashScreen), findsOneWidget);
    await _letSplashFinish(tester);
  });
}

// The splash screen navigates away on a timer; let it finish so no timers
// are left pending.
Future<void> _letSplashFinish(WidgetTester tester) async {
  await tester.pump(const Duration(seconds: 4));
  await tester.pumpAndSettle();
}
