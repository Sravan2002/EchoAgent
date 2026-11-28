import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:mobile_app/models/contact_memory.dart';
import 'package:mobile_app/screens/memory_screen.dart';
import 'package:mobile_app/services/memory_service.dart';

void main() {
  testWidgets('loads and displays valid persisted memories', (tester) async {
    SharedPreferences.setMockInitialValues({
      'echoagent_contact_memories': jsonEncode([
        {
          'contactId': 'contact-1',
          'contactName': 'Asha',
          'relationship': 'Friend',
          'preferredName': 'Ash',
          'language': 'English',
          'tone': 'Warm',
          'priority': 'High',
          'instructions': 'Keep it brief',
        },
      ]),
    });

    await tester.pumpWidget(const MaterialApp(home: MemoryScreen()));
    await tester.pumpAndSettle();

    expect(find.text('Asha'), findsOneWidget);
    expect(find.text('Friend'), findsOneWidget);
    expect(find.text('Call them Ash'), findsOneWidget);
    expect(find.text('Keep it brief'), findsOneWidget);
    expect(find.text("Couldn't load your memories"), findsNothing);
  });

  testWidgets('shows a recoverable error for malformed persisted data', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({
      'echoagent_contact_memories': '{malformed',
    });

    await tester.pumpWidget(const MaterialApp(home: MemoryScreen()));
    await tester.pumpAndSettle();

    expect(find.text("Couldn't load your memories"), findsOneWidget);
    expect(
      find.text("Your saved data hasn't been changed. Please try again."),
      findsOneWidget,
    );
    expect(find.text('Retry'), findsOneWidget);
    expect(find.text('No memories yet'), findsNothing);
    expect(find.byType(CircularProgressIndicator), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets('retry recovers after a storage read error', (tester) async {
    final service = _FlakyMemoryService();

    await tester.pumpWidget(
      MaterialApp(home: MemoryScreen(memoryService: service)),
    );
    await tester.pumpAndSettle();

    expect(find.text("Couldn't load your memories"), findsOneWidget);
    expect(service.readCount, 1);

    service.shouldFail = false;
    await tester.tap(find.text('Retry'));
    await tester.pumpAndSettle();

    expect(service.readCount, 2);
    expect(find.text('Asha'), findsOneWidget);
    expect(find.text("Couldn't load your memories"), findsNothing);
    expect(tester.takeException(), isNull);
  });
}

class _FlakyMemoryService extends MemoryService {
  bool shouldFail = true;
  int readCount = 0;

  @override
  Future<List<ContactMemory>> getMemories() async {
    readCount++;
    if (shouldFail) {
      throw StateError('Storage read failed');
    }

    return [
      ContactMemory(
        contactId: 'contact-1',
        contactName: 'Asha',
        relationship: 'Friend',
        preferredName: '',
        language: 'Tinglish',
        tone: 'Warm',
        priority: 'Normal',
        instructions: '',
      ),
    ];
  }
}
