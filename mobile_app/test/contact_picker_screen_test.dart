import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/contact_model.dart';
import 'package:mobile_app/screens/contact_picker_screen.dart';
import 'package:mobile_app/services/contact_service.dart';

void main() {
  testWidgets('contact load failure offers an in-screen retry and recovers', (
    tester,
  ) async {
    final service = _FakeContactService([
      () async => throw StateError('contact provider unavailable'),
      () async => [ContactModel(id: '1', name: 'Jordan', phone: '555-0100')],
    ]);

    await tester.pumpWidget(
      MaterialApp(
        home: ContactPickerScreen(
          audience: 'Friends',
          mode: 'busy',
          contactService: service,
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Unable to load contacts'), findsOneWidget);
    expect(find.byKey(const Key('retryContactLoadButton')), findsOneWidget);
    expect(find.text('No contacts found'), findsNothing);
    expect(find.textContaining('contact provider unavailable'), findsWidgets);

    await tester.tap(find.byKey(const Key('retryContactLoadButton')));
    await tester.pumpAndSettle();

    expect(service.callCount, 2);
    expect(find.text('Jordan'), findsOneWidget);
    expect(find.byKey(const Key('retryContactLoadButton')), findsNothing);
  });

  testWidgets(
    'permission failure remains recoverable and empty stays distinct',
    (tester) async {
      final service = _FakeContactService([
        () async => throw const ContactsPermissionDeniedException(),
        () async => [],
      ]);

      await tester.pumpWidget(
        MaterialApp(
          home: ContactPickerScreen(
            audience: 'Friends',
            mode: 'busy',
            contactService: service,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Contacts permission denied'), findsOneWidget);
      expect(
        find.textContaining('Contacts permission was denied.'),
        findsWidgets,
      );
      expect(find.byKey(const Key('retryContactLoadButton')), findsOneWidget);
      expect(find.text('No contacts found'), findsNothing);

      await tester.tap(find.byKey(const Key('retryContactLoadButton')));
      await tester.pumpAndSettle();

      expect(service.callCount, 2);
      expect(find.text('No contacts found'), findsOneWidget);
      expect(find.text('Try searching with another name.'), findsOneWidget);
      expect(find.byKey(const Key('retryContactLoadButton')), findsNothing);
      final generateButton = tester.widget<ElevatedButton>(
        find.widgetWithText(ElevatedButton, 'Generate Message'),
      );
      expect(generateButton.onPressed, isNull);
    },
  );
}

class _FakeContactService extends ContactService {
  _FakeContactService(this._responses);

  final List<Future<List<ContactModel>> Function()> _responses;
  int callCount = 0;

  @override
  Future<List<ContactModel>> getContacts({
    bool requirePhoneNumber = true,
  }) async {
    callCount++;
    return _responses.removeAt(0)();
  }
}
