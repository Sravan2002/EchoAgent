class ContactMemory {
  const ContactMemory({
    required this.contactId,
    required this.contactName,
    required this.relationship,
    required this.preferredName,
    required this.language,
    required this.tone,
    required this.priority,
    required this.instructions,
  });

  final String contactId;
  final String contactName;
  final String relationship;
  final String preferredName;
  final String language;
  final String tone;
  final String priority;
  final String instructions;

  factory ContactMemory.fromJson(Map<String, dynamic> json) {
    String requiredString(String key) {
      final value = json[key];
      if (value is! String) {
        throw const FormatException('Invalid contact memory data.');
      }
      return value;
    }

    return ContactMemory(
      contactId: requiredString('contactId'),
      contactName: requiredString('contactName'),
      relationship: requiredString('relationship'),
      preferredName: requiredString('preferredName'),
      language: requiredString('language'),
      tone: requiredString('tone'),
      priority: requiredString('priority'),
      instructions: requiredString('instructions'),
    );
  }

  Map<String, dynamic> toJson() => {
    'contactId': contactId,
    'contactName': contactName,
    'relationship': relationship,
    'preferredName': preferredName,
    'language': language,
    'tone': tone,
    'priority': priority,
    'instructions': instructions,
  };
}
