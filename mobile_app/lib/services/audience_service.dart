import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

/// Locally stored map of audience name -> contact ids, so picking "Family"
/// can show only the contacts the user assigned to Family.
class AudienceService {
  static const String storageKey = 'echoagent_audience_members';

  /// Audiences users can assign contacts to. Broadcast labels share these
  /// groups (Personal = Family, Professional = Office).
  static const List<String> groups = ['Family', 'Friends', 'Office'];

  /// Returns the stored group for an audience label, or null when the
  /// audience (e.g. Custom) is not a group and should not filter contacts.
  static String? groupFor(String audience) {
    return switch (audience.trim().toLowerCase()) {
      'family' || 'personal' => 'Family',
      'friends' => 'Friends',
      'office' || 'professional' => 'Office',
      _ => null,
    };
  }

  /// Throws [FormatException] when stored data is corrupt.
  Future<Map<String, Set<String>>> getAll() async {
    final preferences = await SharedPreferences.getInstance();
    final saved = preferences.getString(storageKey);
    if (saved == null || saved.trim().isEmpty) {
      return <String, Set<String>>{};
    }

    final decoded = jsonDecode(saved);
    if (decoded is! Map) {
      throw const FormatException('Stored audiences are not a map.');
    }

    final result = <String, Set<String>>{};
    for (final entry in decoded.entries) {
      final key = entry.key;
      final value = entry.value;
      if (key is! String ||
          value is! List ||
          value.any((id) => id is! String)) {
        throw const FormatException('Stored audience is invalid.');
      }
      result[key] = value.cast<String>().toSet();
    }
    return result;
  }

  Future<Set<String>> getMemberIds(String audience) async {
    final group = groupFor(audience);
    if (group == null) {
      return <String>{};
    }
    return (await getAll())[group] ?? <String>{};
  }

  /// Corrupt stored data is replaced rather than blocking the user.
  Future<void> setMemberIds(String audience, Set<String> contactIds) async {
    final group = groupFor(audience);
    if (group == null) {
      throw ArgumentError.value(audience, 'audience', 'Not an audience group.');
    }

    Map<String, Set<String>> all;
    try {
      all = await getAll();
    } on FormatException {
      all = <String, Set<String>>{};
    }
    all[group] = contactIds;

    final preferences = await SharedPreferences.getInstance();
    final saved = await preferences.setString(
      storageKey,
      jsonEncode({
        for (final entry in all.entries)
          entry.key: entry.value.toList()..sort(),
      }),
    );
    if (!saved) {
      throw StateError('Unable to save audience contacts.');
    }
  }
}
