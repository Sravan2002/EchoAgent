import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/screens/dashboard_screen.dart';
import 'package:mobile_app/screens/dialer_screen.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const channel = MethodChannel('echoagent/call');
  late List<MethodCall> calls;
  Object? Function(MethodCall call) handler = (_) => true;

  setUp(() {
    calls = [];
    handler = (_) => true;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          calls.add(call);
          return handler(call);
        });
  });

  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null);
  });

  Future<void> pumpDialer(WidgetTester tester, {String? initial}) async {
    await tester.pumpWidget(
      MaterialApp(
        home: DialerScreen(initialNumber: initial, channel: channel),
      ),
    );
  }

  Future<void> tapKeys(WidgetTester tester, String keys) async {
    for (final key in keys.split('')) {
      await tester.tap(find.byKey(Key('dialKey-$key')));
    }
    await tester.pump();
  }

  String display(WidgetTester tester) =>
      tester.widget<Text>(find.byKey(const Key('dialerNumberDisplay'))).data!;

  testWidgets('keypad enters digits and backspace removes them', (
    tester,
  ) async {
    await pumpDialer(tester);
    expect(display(tester), 'Enter a number');
    expect(
      tester
          .widget<FloatingActionButton>(
            find.byKey(const Key('dialerCallButton')),
          )
          .onPressed,
      isNull,
    );

    await tapKeys(tester, '*123#0');
    expect(display(tester), '*123#0');

    await tester.tap(find.byKey(const Key('dialerBackspace')));
    await tester.pump();
    expect(display(tester), '*123#');
  });

  testWidgets('prefills initial number without placing a call', (tester) async {
    await pumpDialer(tester, initial: ' +1 (555) 010-9999 ');
    expect(display(tester), '+15550109999');
    expect(calls, isEmpty);
  });

  testWidgets('call button invokes placeCall with the number', (tester) async {
    await pumpDialer(tester);
    await tapKeys(tester, '5550100');

    await tester.tap(find.byKey(const Key('dialerCallButton')));
    await tester.pumpAndSettle();

    expect(calls.single.method, 'placeCall');
    expect(calls.single.arguments, {'number': '5550100'});
    expect(find.byKey(const Key('dialerError')), findsNothing);
  });

  group('placeCall error mapping', () {
    for (final entry in {
      'invalid_number': 'not valid',
      'permission_denied': 'Phone permission',
      'not_default_dialer': 'default phone app',
      'place_call_failed': 'could not be placed',
      'something_else': 'Something went wrong',
    }.entries) {
      testWidgets('${entry.key} shows a clear message', (tester) async {
        handler = (_) => throw PlatformException(code: entry.key);
        await pumpDialer(tester, initial: '5550100');

        await tester.tap(find.byKey(const Key('dialerCallButton')));
        await tester.pumpAndSettle();

        final text = tester
            .widget<Text>(find.byKey(const Key('dialerError')))
            .data!;
        expect(text, contains(entry.value));
        expect(
          find.byKey(const Key('dialerSetupButton')),
          entry.key == 'not_default_dialer' ? findsOneWidget : findsNothing,
        );
      });
    }
  });

  testWidgets('dashboard has an entry point to the dialer', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: DashboardScreen()));
    await tester.ensureVisible(find.byKey(const Key('openDialerButton')));
    await tester.tap(find.byKey(const Key('openDialerButton')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('dialKey-5')), findsOneWidget);
  });

  testWidgets('not_default_dialer offers the default dialer setup flow', (
    tester,
  ) async {
    handler = (call) {
      if (call.method == 'placeCall') {
        throw PlatformException(code: 'not_default_dialer');
      }
      return false;
    };
    await pumpDialer(tester, initial: '5550100');
    await tester.tap(find.byKey(const Key('dialerCallButton')));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('dialerSetupButton')));
    await tester.pumpAndSettle();

    expect(find.text('EchoAgent Call Setup'), findsOneWidget);
    expect(calls.map((c) => c.method), contains('isDefaultDialer'));
  });
}
