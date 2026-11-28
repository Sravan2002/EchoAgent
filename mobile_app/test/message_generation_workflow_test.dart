import 'dart:async';
import 'dart:convert';

import 'package:battery_plus/battery_plus.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile_app/models/contact_model.dart';
import 'package:mobile_app/screens/contact_picker_screen.dart';
import 'package:mobile_app/screens/preview_screen.dart';
import 'package:mobile_app/services/api_service.dart';
import 'package:mobile_app/services/audience_service.dart';
import 'package:mobile_app/services/contact_service.dart';
import 'package:mobile_app/services/device_context_service.dart';
import 'package:mobile_app/services/notification_service.dart';
import 'package:mobile_app/services/offline_message_templates.dart';
import 'package:shared_preferences/shared_preferences.dart';

final _contacts = [
  const ContactModel(id: '1', name: 'Asha', phone: '555-0101'),
  const ContactModel(id: '2', name: 'Bala', phone: '555-0102'),
  const ContactModel(id: '3', name: 'Chitra', phone: '555-0103'),
  const ContactModel(id: '4', name: 'Dev', phone: '555-0104'),
];

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  group('offline fallback', () {
    testWidgets(
      'missing API configuration shows an editable offline template',
      (tester) async {
        await _openPicker(
          tester,
          mode: 'Busy',
          audience: 'Friends',
          api: ApiService(baseUrl: ''),
          contacts: [_contacts.first],
        );
        await _selectAndGenerate(tester, ['Asha']);

        expect(find.byKey(const Key('offlineTemplateNotice')), findsOneWidget);
        expect(find.textContaining('not AI-generated'), findsWidgets);
        expect(find.byKey(const Key('retryWithAiButton')), findsOneWidget);
        expect(find.textContaining('Hi Asha,'), findsOneWidget);
        expect(find.textContaining("I'm busy right now"), findsOneWidget);
        expect(find.text('Edit'), findsOneWidget);
      },
    );

    testWidgets('server error falls back to the template', (tester) async {
      final api = ApiService(
        baseUrl: 'https://api.example.com',
        client: MockClient((_) async => http.Response('nope', 500)),
      );
      await _openPicker(tester, mode: 'Travel', api: api);
      await _selectAndGenerate(tester, ['Asha']);

      expect(find.byKey(const Key('offlineTemplateNotice')), findsOneWidget);
      expect(find.textContaining("I'm travelling right now"), findsOneWidget);
    });

    testWidgets('slow AI request times out into the template', (tester) async {
      final api = _FakeApi((_) => Completer<String>().future);
      await _openPicker(
        tester,
        mode: 'Hospital',
        api: api,
        aiTimeout: const Duration(milliseconds: 200),
      );
      await tester.tap(find.text('Asha'));
      await tester.pump();
      await tester.tap(find.text('Generate Message'));
      await _waitForGeneration(tester);

      expect(find.byKey(const Key('offlineTemplateNotice')), findsOneWidget);
      expect(find.textContaining('at the hospital'), findsOneWidget);
    });

    testWidgets('successful AI result is not labelled as a template', (
      tester,
    ) async {
      final api = _FakeApi((_) async => 'AI says hello');
      await _openPicker(tester, mode: 'Busy', api: api);
      await _selectAndGenerate(tester, ['Asha']);

      expect(find.text('AI says hello'), findsOneWidget);
      expect(find.byKey(const Key('offlineTemplateNotice')), findsNothing);
    });

    testWidgets('emergency template never claims an unavailable location', (
      tester,
    ) async {
      await _openPicker(
        tester,
        mode: 'Emergency',
        api: ApiService(baseUrl: ''),
        deviceContext: _FakeDeviceContextService(
          DeviceContext(
            batteryStatus: 'Unknown',
            currentTime: DateTime(2026),
            locationWarning: 'Location services are disabled.',
          ),
        ),
      );
      await _selectAndGenerate(tester, ['Asha']);

      expect(find.textContaining('I need help urgently'), findsOneWidget);
      expect(find.textContaining('My location'), findsNothing);
      expect(find.textContaining('maps'), findsNothing);
      expect(
        find.textContaining('Location services are disabled.'),
        findsOneWidget,
      );
      expect(find.textContaining('local emergency number'), findsOneWidget);
    });

    testWidgets('template includes the location only when it was obtained', (
      tester,
    ) async {
      await _openPicker(
        tester,
        mode: 'Emergency',
        api: ApiService(baseUrl: ''),
        deviceContext: _FakeDeviceContextService(
          DeviceContext(
            batteryStatus: 'Unknown',
            currentTime: DateTime(2026),
            latitude: 12.5,
            longitude: 77.25,
          ),
        ),
      );
      await _selectAndGenerate(tester, ['Asha']);

      expect(
        find.textContaining('https://www.google.com/maps?q=12.5,77.25'),
        findsOneWidget,
      );
    });

    testWidgets('a hung GPS does not hold up the flow beyond its bound', (
      tester,
    ) async {
      final device = DeviceContextService(
        batteryLevelReader: () async => 80,
        batteryStateReader: () async => BatteryState.discharging,
        locationSource: _HangingLocationSource(),
        locationTimeout: const Duration(milliseconds: 300),
      );
      await _openPicker(
        tester,
        mode: 'Travel',
        api: ApiService(baseUrl: ''),
        deviceContext: device,
      );
      await tester.tap(find.text('Asha'));
      await tester.pump();
      await tester.tap(find.text('Generate Message'));
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.byType(PreviewScreen), findsNothing);
      await _waitForGeneration(tester);

      expect(find.byKey(const Key('offlineTemplateNotice')), findsOneWidget);
      expect(find.textContaining('My location'), findsNothing);
      expect(
        find.textContaining('Location could not be determined in time.'),
        findsOneWidget,
      );
    });

    testWidgets('retry with AI replaces the template and clears the notice', (
      tester,
    ) async {
      var calls = 0;
      final api = _FakeApi((_) async {
        calls++;
        if (calls == 1) throw const ApiException(0, 'offline');
        return 'Fresh AI message';
      });
      await _openPicker(tester, mode: 'Busy', api: api);
      await _selectAndGenerate(tester, ['Asha']);
      expect(find.byKey(const Key('offlineTemplateNotice')), findsOneWidget);

      await tester.tap(find.byKey(const Key('retryWithAiButton')));
      await tester.pumpAndSettle();

      expect(calls, 2);
      expect(find.text('Fresh AI message'), findsOneWidget);
      expect(find.byKey(const Key('offlineTemplateNotice')), findsNothing);
    });

    testWidgets('failed retry keeps the template', (tester) async {
      final api = _FakeApi((_) async => throw const ApiException(0, 'offline'));
      await _openPicker(tester, mode: 'Busy', api: api);
      await _selectAndGenerate(tester, ['Asha']);

      await tester.tap(find.byKey(const Key('retryWithAiButton')));
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('offlineTemplateNotice')), findsOneWidget);
      expect(find.textContaining('Hi Asha,'), findsOneWidget);
    });

    testWidgets('Broadcast keeps its error and always sends an audience', (
      tester,
    ) async {
      final requests = <Map<String, Object?>>[];
      final api = _FakeApi((request) async {
        requests.add(request);
        throw const ApiException(0, 'Unable to connect to the server.');
      });
      await _openPicker(
        tester,
        mode: 'Broadcast',
        audience: 'Personal',
        api: api,
      );
      await _selectAndGenerate(tester, ['Asha']);

      expect(find.byKey(const Key('offlineTemplateNotice')), findsNothing);
      expect(find.text('Unable to connect to the server.'), findsOneWidget);
      expect(requests.single['broadcastAudience'], 'Personal');
    });

    test('templates are short, English and cover the urgent modes', () {
      for (final mode in ['Busy', 'Emergency', 'Travel', 'Hospital']) {
        final text = OfflineMessageTemplates.build(
          mode: mode,
          contactNames: ['A', 'B', 'C', 'D'],
        )!;
        expect(text, startsWith('Hi all,'));
        expect(text.length, lessThan(200));
        expect(text.toLowerCase(), isNot(contains('ambulance')));
        expect(text.toLowerCase(), isNot(contains('police')));
      }
      expect(
        OfflineMessageTemplates.build(mode: 'Broadcast', contactNames: ['A']),
        isNull,
      );
      expect(
        OfflineMessageTemplates.build(mode: 'busy', contactNames: ['A', 'B']),
        startsWith('Hi A and B,'),
      );
    });
  });

  group('DeviceContextService', () {
    test('GPS wait is bounded and the context still returns', () async {
      final service = DeviceContextService(
        batteryLevelReader: () async => 55,
        batteryStateReader: () async => BatteryState.charging,
        locationSource: _HangingLocationSource(),
        locationTimeout: const Duration(milliseconds: 100),
      );

      final stopwatch = Stopwatch()..start();
      final context = await service.getDeviceContext();
      stopwatch.stop();

      expect(stopwatch.elapsed, lessThan(const Duration(seconds: 2)));
      expect(context.hasLocation, isFalse);
      expect(context.locationWarning, contains('in time'));
      expect(context.batteryPercentage, 55);
      expect(context.batteryStatus, 'Charging');
    });

    test('default bound is short', () {
      expect(
        DeviceContextService.defaultLocationTimeout,
        lessThanOrEqualTo(const Duration(seconds: 8)),
      );
    });

    test('returns the location when it is available', () async {
      final service = DeviceContextService(
        batteryLevelReader: () async => 10,
        batteryStateReader: () async => BatteryState.unknown,
        locationSource: _FixedLocationSource(),
      );

      final context = await service.getDeviceContext();

      expect(context.hasLocation, isTrue);
      expect(context.latitude, 1.5);
      expect(context.locationWarning, isNull);
    });

    test('battery failure does not lose the location or throw', () async {
      final service = DeviceContextService(
        batteryLevelReader: () async => throw StateError('no battery'),
        batteryStateReader: () async => BatteryState.unknown,
        locationSource: _FixedLocationSource(),
      );

      final context = await service.getDeviceContext();

      expect(context.batteryPercentage, isNull);
      expect(context.hasLocation, isTrue);
    });

    test('permission denial is reported, not thrown', () async {
      final service = DeviceContextService(
        batteryLevelReader: () async => 10,
        batteryStateReader: () async => BatteryState.unknown,
        locationSource: _FixedLocationSource(
          permission: LocationPermission.deniedForever,
        ),
      );

      final context = await service.getDeviceContext();

      expect(context.hasLocation, isFalse);
      expect(context.locationWarning, contains('disabled for EchoAgent'));
    });
  });

  group('audience filtering', () {
    testWidgets('Family shows only assigned contacts; Select All is scoped', (
      tester,
    ) async {
      SharedPreferences.setMockInitialValues({
        AudienceService.storageKey: jsonEncode({
          'Family': ['1', '3'],
        }),
      });
      await _openPicker(tester, mode: 'Busy', audience: 'Family');

      expect(find.text('Asha'), findsOneWidget);
      expect(find.text('Chitra'), findsOneWidget);
      expect(find.text('Bala'), findsNothing);
      expect(find.text('Dev'), findsNothing);
      expect(find.text('2 of 4 contacts'), findsOneWidget);

      await tester.tap(find.text('Select All'));
      await tester.pump();
      expect(find.text('2 contacts selected'), findsOneWidget);
      expect(find.text('Clear All'), findsOneWidget);

      await tester.tap(find.byKey(const Key('toggleShowAllButton')));
      await tester.pump();
      expect(find.text('Dev'), findsOneWidget);
      expect(find.text('4 contacts available'), findsOneWidget);
      expect(find.text('Select All'), findsOneWidget);
    });

    testWidgets('Select All selects every contact when showing all', (
      tester,
    ) async {
      await _openPicker(tester, mode: 'Busy', audience: 'Office');

      expect(
        find.textContaining('No contacts are assigned to Office yet'),
        findsOneWidget,
      );
      await tester.tap(find.text('Select All'));
      await tester.pump();
      expect(find.text('4 contacts selected'), findsOneWidget);
    });

    testWidgets('Select All only affects search results', (tester) async {
      await _openPicker(tester, mode: 'Busy', audience: 'Custom');

      await tester.enterText(find.byType(TextField), 'a');
      await tester.pump();
      // Asha, Bala, Chitra contain an "a"; Dev does not.
      await tester.tap(find.text('Select All'));
      await tester.pump();
      expect(find.text('3 contacts selected'), findsOneWidget);
      expect(find.byKey(const Key('audienceControls')), findsNothing);
    });

    testWidgets('contacts can be assigned to a group and are persisted', (
      tester,
    ) async {
      await _openPicker(tester, mode: 'Busy', audience: 'Friends');

      await tester.tap(find.byKey(const Key('manageAudienceButton')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('audienceMember_2')));
      await tester.pump();
      await tester.tap(find.byKey(const Key('audienceMember_4')));
      await tester.pump();
      await tester.tap(find.byKey(const Key('saveAudienceButton')));
      await tester.pumpAndSettle();

      expect(find.text('Bala'), findsOneWidget);
      expect(find.text('Dev'), findsOneWidget);
      expect(find.text('Asha'), findsNothing);
      expect(await AudienceService().getMemberIds('Friends'), {'2', '4'});
    });

    testWidgets('unreadable saved audiences fall back to all contacts', (
      tester,
    ) async {
      SharedPreferences.setMockInitialValues({
        AudienceService.storageKey: '{not json',
      });
      await _openPicker(tester, mode: 'Busy', audience: 'Family');

      expect(find.text('Asha'), findsOneWidget);
      expect(find.text('Dev'), findsOneWidget);
      expect(find.textContaining('could not be read'), findsOneWidget);

      await tester.tap(find.byKey(const Key('manageAudienceButton')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('audienceMember_3')));
      await tester.pump();
      await tester.tap(find.byKey(const Key('saveAudienceButton')));
      await tester.pumpAndSettle();

      expect(find.text('Chitra'), findsOneWidget);
      expect(find.text('Asha'), findsNothing);
      expect(await AudienceService().getMemberIds('Family'), {'3'});
    });

    testWidgets('hiding contacts drops their selection', (tester) async {
      SharedPreferences.setMockInitialValues({
        AudienceService.storageKey: jsonEncode({
          'Family': ['1'],
        }),
      });
      await _openPicker(tester, mode: 'Busy', audience: 'Family');

      await tester.tap(find.byKey(const Key('toggleShowAllButton')));
      await tester.pump();
      await tester.tap(find.text('Dev'));
      await tester.pump();
      expect(find.text('1 contact selected'), findsOneWidget);

      await tester.tap(find.byKey(const Key('toggleShowAllButton')));
      await tester.pump();
      expect(find.text('Dev'), findsNothing);
      expect(find.textContaining('contact selected'), findsNothing);
    });

    test('service maps labels and validates stored data', () async {
      expect(AudienceService.groupFor('Personal'), 'Family');
      expect(AudienceService.groupFor('Professional'), 'Office');
      expect(AudienceService.groupFor('Friends'), 'Friends');
      expect(AudienceService.groupFor('Custom'), isNull);

      final service = AudienceService();
      for (final bad in ['[]', '{"Family": "1"}', '{"Family": [1]}', 'x']) {
        SharedPreferences.setMockInitialValues({
          AudienceService.storageKey: bad,
        });
        await expectLater(service.getAll(), throwsFormatException);
      }

      SharedPreferences.setMockInitialValues({});
      expect(await service.getMemberIds('Custom'), isEmpty);
      await service.setMemberIds('Personal', {'9'});
      expect(await service.getMemberIds('Family'), {'9'});
    });
  });

  group('reminder permission', () {
    testWidgets('denied notification permission shows a clear message', (
      tester,
    ) async {
      await tester.pumpWidget(
        MaterialApp(
          home: PreviewScreen(
            message: 'Hello',
            contacts: [_contacts.first],
            reminderScheduler: _DenyingScheduler(),
          ),
        ),
      );

      await tester.tap(find.text('Remind Me'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('5 min'));
      await tester.pumpAndSettle();

      expect(
        find.textContaining('Notifications are turned off'),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    });
  });
}

Future<void> _openPicker(
  WidgetTester tester, {
  required String mode,
  String audience = 'Friends',
  ApiService? api,
  DeviceContextService? deviceContext,
  List<ContactModel>? contacts,
  Duration aiTimeout = const Duration(seconds: 15),
}) async {
  tester.view.physicalSize = const Size(800, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);

  await tester.pumpWidget(
    MaterialApp(
      home: ContactPickerScreen(
        audience: audience,
        mode: mode,
        contactService: _FakeContactService(contacts ?? _contacts),
        apiService: api,
        deviceContextService: deviceContext,
        aiTimeout: aiTimeout,
      ),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> _selectAndGenerate(WidgetTester tester, List<String> names) async {
  for (final name in names) {
    await tester.tap(find.text(name));
    await tester.pump();
  }
  await tester.tap(find.textContaining(RegExp('Generate (Message|Broadcast)')));
  await _waitForGeneration(tester);
}

// Generation mixes real async work (preferences, HTTP mock) with fake timers,
// so advance both until the preview or an error snackbar appears.
Future<void> _waitForGeneration(WidgetTester tester) async {
  for (var i = 0; i < 300; i++) {
    await tester.pump(const Duration(milliseconds: 100));
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 5)),
    );
    if (find.byType(PreviewScreen).evaluate().isNotEmpty ||
        find.byType(SnackBar).evaluate().isNotEmpty) {
      break;
    }
  }
  await tester.pumpAndSettle();
}

class _FakeContactService extends ContactService {
  _FakeContactService(this._contacts);

  final List<ContactModel> _contacts;

  @override
  Future<List<ContactModel>> getContacts({
    bool requirePhoneNumber = true,
  }) async => _contacts;
}

class _FakeApi extends ApiService {
  _FakeApi(this._handler) : super(baseUrl: 'https://api.example.com');

  final Future<String> Function(Map<String, Object?> request) _handler;

  @override
  Future<String> generateMessage({
    required String mode,
    required String audience,
    required String language,
    required List contacts,
    required List memories,
    String? broadcastAudience,
    DeviceContext? deviceContext,
  }) {
    return _handler({
      'mode': mode,
      'audience': audience,
      'broadcastAudience': broadcastAudience,
      'contacts': contacts,
    });
  }
}

class _FakeDeviceContextService extends DeviceContextService {
  _FakeDeviceContextService(this._context);

  final DeviceContext _context;

  @override
  Future<DeviceContext> getDeviceContext() async => _context;
}

class _HangingLocationSource implements LocationSource {
  @override
  Future<bool> isServiceEnabled() async => true;

  @override
  Future<LocationPermission> checkPermission() async =>
      LocationPermission.whileInUse;

  @override
  Future<LocationPermission> requestPermission() async =>
      LocationPermission.whileInUse;

  @override
  Future<LocationFix> getCurrentLocation(Duration timeLimit) =>
      Completer<LocationFix>().future;
}

class _FixedLocationSource implements LocationSource {
  _FixedLocationSource({this.permission = LocationPermission.whileInUse});

  final LocationPermission permission;

  @override
  Future<bool> isServiceEnabled() async => true;

  @override
  Future<LocationPermission> checkPermission() async => permission;

  @override
  Future<LocationPermission> requestPermission() async => permission;

  @override
  Future<LocationFix> getCurrentLocation(Duration timeLimit) async =>
      const LocationFix(latitude: 1.5, longitude: 2.5, accuracyInMeters: 4);
}

class _DenyingScheduler implements ReminderScheduler {
  @override
  Future<void> scheduleReminder({
    required int id,
    required String title,
    required String body,
    required Duration delay,
  }) async {
    throw const NotificationPermissionDeniedException();
  }
}
