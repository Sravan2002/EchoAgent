import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:mobile_app/main.dart';
import 'package:mobile_app/models/contact_model.dart';
import 'package:mobile_app/screens/broadcast_mode_screen.dart';
import 'package:mobile_app/screens/busy_mode_screen.dart';
import 'package:mobile_app/screens/emergency_mode_screen.dart';
import 'package:mobile_app/screens/hospital_mode_screen.dart';
import 'package:mobile_app/screens/travel_mode_screen.dart';
import 'package:mobile_app/screens/preview_screen.dart';
import 'package:mobile_app/screens/memory_screen.dart';
import 'package:mobile_app/services/contact_service.dart';
import 'package:mobile_app/services/text_to_speech_service.dart';

void main() {
  testWidgets('EchoAgent app loads', (WidgetTester tester) async {
    await tester.pumpWidget(const EchoAgentApp());

    await tester.pump(const Duration(seconds: 4));
    await tester.pumpAndSettle();

    expect(find.text('EchoAgent'), findsOneWidget);
  });

  testWidgets('reminder dialog fits when the keyboard is open', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(400, 800);
    tester.view.devicePixelRatio = 1;

    await tester.pumpWidget(
      MaterialApp(
        home: PreviewScreen(
          message: 'Test reminder',
          contacts: [
            ContactModel(
              id: 'contact-1',
              name: 'Test contact',
              phone: '1234567890',
            ),
          ],
          locationWarning: 'Location is unavailable.',
        ),
      ),
    );

    await tester.tap(find.text('Remind Me'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(TextField));
    tester.view.viewInsets = const FakeViewPadding(bottom: 300);
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('Set custom reminder'), findsOneWidget);
    expect(find.text('5 min'), findsOneWidget);
    expect(find.text('15 min'), findsOneWidget);
    expect(find.text('Minutes from now'), findsOneWidget);

    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
    tester.view.resetViewInsets();
  });

  testWidgets('reminder time picker has styled choices and cancel action', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: PreviewScreen(
          message: 'Test reminder',
          mode: 'Emergency',
          contacts: [
            ContactModel(
              id: 'contact-1',
              name: 'Test contact',
              phone: '1234567890',
            ),
          ],
        ),
      ),
    );

    await tester.tap(find.text('Remind Me'));
    await tester.pumpAndSettle();

    expect(find.text('Set a reminder'), findsOneWidget);
    expect(find.text('QUICK REMINDERS'), findsOneWidget);
    expect(find.text('5 min'), findsOneWidget);
    expect(find.text('1 hour'), findsOneWidget);
    expect(find.text('CUSTOM TIME'), findsOneWidget);
    expect(find.text('Set custom reminder'), findsOneWidget);
    expect(tester.takeException(), isNull);

    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(find.text('Set a reminder'), findsNothing);
  });

  testWidgets('preview card shows mode and audience styling', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: PreviewScreen(
          message: 'Nenu ippudu travel lo unnanu.',
          mode: 'Travel',
          audience: 'Family',
          contacts: [
            ContactModel(
              id: 'contact-1',
              name: 'Test contact',
              phone: '1234567890',
            ),
          ],
        ),
      ),
    );

    expect(find.text('READY TO REVIEW'), findsOneWidget);
    expect(find.text('Travel'), findsOneWidget);
    expect(find.text('Family'), findsOneWidget);
    expect(find.text('Nenu ippudu travel lo unnanu.'), findsOneWidget);
    expect(
      find.text('You can edit it before opening your SMS app.'),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'message preview reads the edited message and can stop playback',
    (WidgetTester tester) async {
      final speechOutput = _FakeSpeechOutput();

      await tester.pumpWidget(
        MaterialApp(
          home: PreviewScreen(
            message: 'Original message',
            contacts: const [],
            speechOutput: speechOutput,
          ),
        ),
      );

      await tester.tap(find.text('Edit'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'Edited message');
      await tester.tap(find.text('Save Changes'));
      await tester.pumpAndSettle();

      await tester.tap(find.byTooltip('Listen to message'));
      await tester.pump();

      expect(speechOutput.spokenTexts, ['Edited message']);
      expect(find.byTooltip('Stop speaking'), findsOneWidget);

      await tester.tap(find.byTooltip('Stop speaking'));
      await tester.pumpAndSettle();

      expect(speechOutput.stopCount, greaterThan(0));
      expect(find.byTooltip('Listen to message'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('preview actions are clear and available in every mode', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(400, 850);
    tester.view.devicePixelRatio = 1;

    final modes = ['Busy', 'Emergency', 'Travel', 'Hospital', 'Broadcast'];
    for (final mode in modes) {
      await tester.pumpWidget(
        MaterialApp(
          home: PreviewScreen(
            message: 'Test message',
            mode: mode,
            audience: 'Family',
            contacts: [
              ContactModel(
                id: 'contact-1',
                name: 'Test contact',
                phone: '1234567890',
              ),
            ],
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Send Message'), findsOneWidget);
      expect(find.text('Remind Me'), findsOneWidget);
      expect(find.text('Set a follow-up'), findsOneWidget);
      expect(find.text('Edit'), findsOneWidget);
      expect(find.text('Make changes'), findsOneWidget);
      expect(find.text('Go Back'), findsOneWidget);
      expect(tester.takeException(), isNull);
    }

    await tester.tap(find.widgetWithText(OutlinedButton, 'Edit'));
    await tester.pumpAndSettle();
    expect(find.text('Save Changes'), findsOneWidget);
    expect(find.text('Cancel Edit'), findsOneWidget);

    await tester.tap(find.text('Cancel Edit'));
    await tester.pumpAndSettle();
    expect(find.text('Send Message'), findsOneWidget);

    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
  });

  testWidgets('all mode screens use the shared landing page layout', (
    WidgetTester tester,
  ) async {
    final modes = [
      (const BusyModeScreen(), 'Family'),
      (const EmergencyModeScreen(), 'Family'),
      (const TravelModeScreen(), 'Family'),
      (const HospitalModeScreen(), 'Family'),
      (const BroadcastModeScreen(), 'Personal'),
    ];

    for (final (screen, firstAudience) in modes) {
      await tester.pumpWidget(MaterialApp(home: screen));
      await tester.pumpAndSettle();

      expect(find.text('WHEN TO USE IT'), findsOneWidget);
      expect(find.text('EXAMPLE'), findsOneWidget);
      expect(find.text(firstAudience), findsOneWidget);
      expect(tester.takeException(), isNull);
    }
  });

  testWidgets('contact memory cards use EchoAgent dark styling', (
    WidgetTester tester,
  ) async {
    SharedPreferences.setMockInitialValues({
      'echoagent_contact_memories': jsonEncode([
        {
          'contactId': 'contact-1',
          'contactName': 'Keerthi',
          'relationship': 'Friend',
          'preferredName': 'Keerthi',
          'language': 'Tinglish',
          'tone': 'Warm',
          'priority': 'Normal',
          'instructions': 'Keep messages short and warm.',
        },
      ]),
    });

    await tester.pumpWidget(const MaterialApp(home: MemoryScreen()));
    await tester.pumpAndSettle();

    expect(find.text('Contact Memory'), findsOneWidget);
    expect(find.text('SAVED CONTACTS'), findsOneWidget);
    expect(find.text('Keerthi'), findsWidgets);
    expect(find.text('Tinglish'), findsWidgets);
    expect(find.text('Warm'), findsOneWidget);
    expect(find.text('Normal priority'), findsOneWidget);
    expect(find.text('Keep messages short and warm.'), findsOneWidget);
    expect(find.byTooltip('Delete memory'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('Add Memory opens, saves, and adds a selected contact', (
    WidgetTester tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final contactCompleter = Completer<List<ContactModel>>();
    final contactService = _FakeContactService([
      ContactModel(id: 'contact-2', name: 'Keerthi', phone: ''),
    ], completer: contactCompleter);

    await tester.pumpWidget(
      MaterialApp(home: MemoryScreen(contactService: contactService)),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Add Memory'));
    await tester.pump();
    expect(find.text('Add Contact Memory'), findsOneWidget);
    expect(find.text('Loading your contacts...'), findsOneWidget);

    contactCompleter.complete([
      ContactModel(id: 'contact-2', name: 'Keerthi', phone: ''),
    ]);
    await tester.pumpAndSettle();

    await tester.tap(find.byType(DropdownButtonFormField<ContactModel>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Keerthi').last);
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).at(1), 'Ammu');
    await tester.tap(find.text('Save Memory'));
    await tester.pumpAndSettle();

    expect(find.text('Keerthi memory saved.'), findsOneWidget);
    expect(find.text('SAVED CONTACTS'), findsOneWidget);
    expect(find.text('Keerthi'), findsOneWidget);
    expect(tester.takeException(), isNull);

    final prefs = await SharedPreferences.getInstance();
    final savedMemories =
        jsonDecode(prefs.getString('echoagent_contact_memories')!)
            as List<dynamic>;
    expect(savedMemories, hasLength(1));
    expect(savedMemories.single['contactId'], 'contact-2');
    expect(savedMemories.single['preferredName'], 'Ammu');
  });

  testWidgets(
    'Add Memory form remains usable with keyboard on a small screen',
    (WidgetTester tester) async {
      tester.view.physicalSize = const Size(360, 640);
      tester.view.devicePixelRatio = 1;
      SharedPreferences.setMockInitialValues({});
      final contactCompleter = Completer<List<ContactModel>>();

      await tester.pumpWidget(
        MaterialApp(
          home: MemoryScreen(
            contactService: _FakeContactService(
              const [],
              completer: contactCompleter,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Add Memory'));
      await tester.pump();

      contactCompleter.complete([
        ContactModel(id: 'contact-small', name: 'Keerthi', phone: ''),
      ]);
      await tester.pumpAndSettle();

      expect(find.byType(Dialog), findsOneWidget);
      expect(find.text('Add Contact Memory'), findsOneWidget);
      await tester.ensureVisible(
        find.byType(DropdownButtonFormField<ContactModel>),
      );
      await tester.tap(find.byType(DropdownButtonFormField<ContactModel>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Keerthi').last);
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byType(TextField).first);
      await tester.tap(find.byType(TextField).first);
      await tester.enterText(find.byType(TextField).first, 'Sister');
      tester.view.viewInsets = const FakeViewPadding(bottom: 280);
      await tester.pumpAndSettle();

      expect(find.text('Save Memory'), findsOneWidget);
      expect(tester.takeException(), isNull);

      tester.view.resetPhysicalSize();
      tester.view.resetDevicePixelRatio();
      tester.view.resetViewInsets();
    },
  );

  testWidgets('editing a memory preloads fields and persists changes', (
    WidgetTester tester,
  ) async {
    SharedPreferences.setMockInitialValues({
      'echoagent_contact_memories': jsonEncode([
        {
          'contactId': 'contact-1',
          'contactName': 'Keerthi',
          'relationship': 'Friend',
          'preferredName': 'Keerthi',
          'language': 'Tinglish',
          'tone': 'Warm',
          'priority': 'Normal',
          'instructions': 'Keep messages short.',
        },
      ]),
    });

    await tester.pumpWidget(const MaterialApp(home: MemoryScreen()));
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Edit memory'));
    await tester.pumpAndSettle();

    expect(find.text('Edit Contact Memory'), findsOneWidget);
    expect(find.text('Save Changes'), findsOneWidget);
    expect(find.text('Friend'), findsWidgets);
    expect(find.text('Tinglish'), findsWidgets);

    await tester.enterText(find.byType(TextField).first, 'Cousin');
    await tester.tap(find.text('Save Changes'));
    await tester.pumpAndSettle();

    expect(find.text('Keerthi memory updated.'), findsOneWidget);
    expect(find.text('Cousin'), findsOneWidget);

    final prefs = await SharedPreferences.getInstance();
    final saved =
        jsonDecode(prefs.getString('echoagent_contact_memories')!)
            as List<dynamic>;
    expect(saved.single['relationship'], 'Cousin');
    expect(saved.single['preferredName'], 'Keerthi');
    expect(tester.takeException(), isNull);
  });

  testWidgets('Add Memory explains contact permission failures', (
    WidgetTester tester,
  ) async {
    SharedPreferences.setMockInitialValues({});

    await tester.pumpWidget(
      MaterialApp(
        home: MemoryScreen(
          contactService: _FakeContactService(
            const [],
            error: const ContactsPermissionDeniedException(),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Add Memory'));
    await tester.pumpAndSettle();

    expect(
      find.text(
        "Contacts permission is off. Allow Contacts access for EchoAgent in your phone settings, then tap Try Again.",
      ),
      findsOneWidget,
    );
    expect(find.text('Add Contact Memory'), findsOneWidget);
    expect(find.text('Try Again'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}

class _FakeContactService extends ContactService {
  final List<ContactModel> contacts;
  final Object? error;
  final Completer<List<ContactModel>>? completer;

  _FakeContactService(this.contacts, {this.error, this.completer});

  @override
  Future<List<ContactModel>> getContacts({
    bool requirePhoneNumber = true,
  }) async {
    if (error != null) throw error!;
    if (completer != null) return completer!.future;
    return contacts;
  }
}

class _FakeSpeechOutput implements SpeechOutput {
  final List<String> spokenTexts = [];
  int stopCount = 0;
  Completer<void>? _playback;

  @override
  Future<void> speak(String text) {
    spokenTexts.add(text);
    _playback = Completer<void>();
    return _playback!.future;
  }

  @override
  Future<void> stop() async {
    stopCount++;
    final playback = _playback;
    if (playback != null && !playback.isCompleted) {
      playback.complete();
    }
  }
}
