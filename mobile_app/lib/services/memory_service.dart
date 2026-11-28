import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../models/contact_memory.dart';

class MemoryService {
  static const String storageKey = 'echoagent_contact_memories';

  Future<List<ContactMemory>> getMemories() async {
    final preferences = await SharedPreferences.getInstance();
    final saved = preferences.getString(storageKey);
    if (saved == null || saved.trim().isEmpty) {
      return <ContactMemory>[];
    }

    final decoded = jsonDecode(saved);
    if (decoded is! List) {
      throw const FormatException('Stored memories are not a list.');
    }

    return decoded.map<ContactMemory>((item) {
      if (item is! Map) {
        throw const FormatException('Stored memory is invalid.');
      }
      return ContactMemory.fromJson(Map<String, dynamic>.from(item));
    }).toList();
  }

  Future<ContactMemory?> getMemoryForContact(String contactId) async {
    final memories = await getMemories();
    for (final memory in memories) {
      if (memory.contactId == contactId) {
        return memory;
      }
    }
    return null;
  }

  Future<void> saveMemory(ContactMemory memory) async {
    final memories = await getMemories();
    final index = memories.indexWhere(
      (saved) => saved.contactId == memory.contactId,
    );
    if (index >= 0) {
      memories[index] = memory;
    } else {
      memories.add(memory);
    }
    await _saveAll(memories);
  }

  Future<void> deleteMemory(String contactId) async {
    final memories = await getMemories();
    memories.removeWhere((memory) => memory.contactId == contactId);
    await _saveAll(memories);
  }

  Future<void> _saveAll(List<ContactMemory> memories) async {
    final preferences = await SharedPreferences.getInstance();
    final saved = await preferences.setString(
      storageKey,
      jsonEncode(memories.map((memory) => memory.toJson()).toList()),
    );
    if (!saved) {
      throw StateError('Unable to save contact memories.');
    }
  }
}
