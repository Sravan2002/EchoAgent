import 'package:flutter/material.dart';

import '../models/contact_memory.dart';
import '../models/contact_model.dart';
import '../services/contact_service.dart';
import '../services/memory_service.dart';

class MemoryScreen extends StatefulWidget {
  final ContactService? contactService;
  final MemoryService? memoryService;

  const MemoryScreen({super.key, this.contactService, this.memoryService});

  @override
  State<MemoryScreen> createState() => _MemoryScreenState();
}

class _MemoryScreenState extends State<MemoryScreen> {
  static const Color _background = Color(0xFF080B12);
  static const Color _surface = Color(0xFF111722);
  static const Color _surfaceLight = Color(0xFF171E2B);
  static const Color _teal = Color(0xFF14B8A6);
  static const Color _secondaryText = Color(0xFF94A3B8);

  late final MemoryService _memoryService;
  late final ContactService _contactService;

  List<ContactMemory> memories = [];
  bool isLoading = true;
  bool hasLoadError = false;

  @override
  void initState() {
    super.initState();
    _memoryService = widget.memoryService ?? MemoryService();
    _contactService = widget.contactService ?? ContactService();
    loadMemories();
  }

  Future<void> loadMemories({bool showLoading = false}) async {
    if (showLoading && mounted) {
      setState(() {
        isLoading = true;
        hasLoadError = false;
      });
    }

    try {
      final result = await _memoryService.getMemories();

      if (!mounted) return;

      setState(() {
        memories = result;
        isLoading = false;
        hasLoadError = false;
      });
    } catch (_) {
      if (!mounted) return;

      setState(() {
        isLoading = false;
        hasLoadError = true;
      });
    }
  }

  Future<void> addMemory() async {
    await showDialog<void>(
      context: context,
      builder: (_) => _MemoryDialog(
        contactService: _contactService,
        memoryService: _memoryService,
        onSaved: loadMemories,
      ),
    );
  }

  Future<void> deleteMemory(ContactMemory memory) async {
    final shouldDelete = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        backgroundColor: _surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(22),
          side: BorderSide(color: Colors.white.withValues(alpha: 0.08)),
        ),
        title: const Text(
          "Delete this memory?",
          style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800),
        ),
        content: Text(
          "EchoAgent will no longer use saved preferences for ${memory.contactName}.",
          style: const TextStyle(color: _secondaryText, height: 1.4),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            style: TextButton.styleFrom(foregroundColor: _secondaryText),
            child: const Text("Cancel"),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            style: FilledButton.styleFrom(
              backgroundColor: const Color(0xFFEF4444),
              foregroundColor: Colors.white,
            ),
            child: const Text("Delete"),
          ),
        ],
      ),
    );

    if (shouldDelete != true) return;

    await _memoryService.deleteMemory(memory.contactId);
    await loadMemories();

    if (!mounted) return;

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text("${memory.contactName} memory deleted.")),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _background,
      appBar: AppBar(
        backgroundColor: _background,
        foregroundColor: Colors.white,
        elevation: 0,
        titleSpacing: 20,
        title: const Row(
          children: [
            Icon(Icons.psychology_alt_rounded, color: _teal, size: 23),
            SizedBox(width: 10),
            Text(
              "Contact Memory",
              style: TextStyle(fontSize: 19, fontWeight: FontWeight.w800),
            ),
          ],
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: addMemory,
        backgroundColor: _teal,
        foregroundColor: const Color(0xFF06201E),
        elevation: 5,
        icon: const Icon(Icons.add_rounded),
        label: Text(
          "Add Memory",
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
      ),
      body: SafeArea(
        child: isLoading
            ? const Center(child: CircularProgressIndicator(color: _teal))
            : hasLoadError
            ? _buildLoadError()
            : memories.isEmpty
            ? _buildEmptyState()
            : ListView(
                padding: const EdgeInsets.fromLTRB(18, 8, 18, 96),
                children: [
                  _buildIntroCard(),
                  const SizedBox(height: 20),
                  Row(
                    children: [
                      const Expanded(
                        child: Text(
                          "SAVED CONTACTS",
                          style: TextStyle(
                            color: _secondaryText,
                            fontSize: 11,
                            fontWeight: FontWeight.w800,
                            letterSpacing: 1.1,
                          ),
                        ),
                      ),
                      Text(
                        "${memories.length} ${memories.length == 1 ? "memory" : "memories"}",
                        style: const TextStyle(
                          color: _teal,
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  for (final memory in memories) _buildMemoryCard(memory),
                ],
              ),
      ),
    );
  }

  Widget _buildLoadError() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.cloud_off_rounded, color: _teal, size: 42),
            const SizedBox(height: 16),
            const Text(
              "Couldn't load your memories",
              textAlign: TextAlign.center,
              style: TextStyle(
                color: Colors.white,
                fontSize: 18,
                fontWeight: FontWeight.w800,
              ),
            ),
            const SizedBox(height: 8),
            const Text(
              "Your saved data hasn't been changed. Please try again.",
              textAlign: TextAlign.center,
              style: TextStyle(color: _secondaryText, height: 1.45),
            ),
            const SizedBox(height: 20),
            FilledButton.icon(
              onPressed: () => loadMemories(showLoading: true),
              style: FilledButton.styleFrom(
                backgroundColor: _teal,
                foregroundColor: const Color(0xFF06201E),
              ),
              icon: const Icon(Icons.refresh_rounded),
              label: const Text("Retry"),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildIntroCard() {
    return Container(
      padding: const EdgeInsets.all(17),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xFF12302F), _surface],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(21),
        border: Border.all(color: _teal.withValues(alpha: 0.2)),
      ),
      child: const Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.auto_awesome_rounded, color: _teal, size: 20),
          SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  "Make messages feel personal",
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 15,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                SizedBox(height: 5),
                Text(
                  "Save a preferred name, language, tone, or instruction. EchoAgent uses these details when preparing messages for that contact.",
                  style: TextStyle(
                    color: _secondaryText,
                    fontSize: 12,
                    height: 1.45,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildEmptyState() {
    return ListView(
      padding: const EdgeInsets.fromLTRB(24, 20, 24, 110),
      children: [
        _buildIntroCard(),
        const SizedBox(height: 42),
        Container(
          padding: const EdgeInsets.fromLTRB(24, 30, 24, 28),
          decoration: BoxDecoration(
            color: _surface,
            borderRadius: BorderRadius.circular(24),
            border: Border.all(color: Colors.white.withValues(alpha: 0.06)),
          ),
          child: Column(
            children: [
              Container(
                width: 76,
                height: 76,
                decoration: BoxDecoration(
                  color: _teal.withValues(alpha: 0.12),
                  shape: BoxShape.circle,
                  border: Border.all(color: _teal.withValues(alpha: 0.2)),
                ),
                child: const Icon(
                  Icons.psychology_alt_rounded,
                  color: _teal,
                  size: 36,
                ),
              ),
              const SizedBox(height: 18),
              const Text(
                "No memories yet",
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 19,
                  fontWeight: FontWeight.w800,
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                "Add a contact preference to help EchoAgent write messages that sound more like you.",
                textAlign: TextAlign.center,
                style: TextStyle(
                  color: _secondaryText,
                  fontSize: 13,
                  height: 1.45,
                ),
              ),
              const SizedBox(height: 20),
              FilledButton.icon(
                onPressed: addMemory,
                style: FilledButton.styleFrom(
                  backgroundColor: _teal,
                  foregroundColor: const Color(0xFF06201E),
                  minimumSize: const Size(0, 48),
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(15),
                  ),
                ),
                icon: const Icon(Icons.add_rounded),
                label: const Text(
                  "Add your first memory",
                  style: TextStyle(fontWeight: FontWeight.w800),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildMemoryCard(ContactMemory memory) {
    final initials = memory.contactName.trim().isEmpty
        ? "?"
        : memory.contactName.trim().characters.first.toUpperCase();

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: _surface,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: Colors.white.withValues(alpha: 0.065)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 46,
                height: 46,
                decoration: BoxDecoration(
                  color: _teal.withValues(alpha: 0.13),
                  shape: BoxShape.circle,
                ),
                child: Center(
                  child: Text(
                    initials,
                    style: const TextStyle(
                      color: _teal,
                      fontSize: 17,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      memory.contactName.isEmpty
                          ? "Unknown contact"
                          : memory.contactName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    if (memory.relationship.isNotEmpty) ...[
                      const SizedBox(height: 3),
                      Text(
                        memory.relationship,
                        style: const TextStyle(
                          color: _secondaryText,
                          fontSize: 12,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              IconButton(
                tooltip: "Edit memory",
                onPressed: () => editMemory(memory),
                style: IconButton.styleFrom(
                  foregroundColor: _teal,
                  backgroundColor: _teal.withValues(alpha: 0.1),
                  minimumSize: const Size(40, 40),
                ),
                icon: const Icon(Icons.edit_rounded, size: 19),
              ),
              const SizedBox(width: 6),
              IconButton(
                tooltip: "Delete memory",
                onPressed: () => deleteMemory(memory),
                style: IconButton.styleFrom(
                  foregroundColor: const Color(0xFFF87171),
                  backgroundColor: const Color(
                    0xFFEF4444,
                  ).withValues(alpha: 0.1),
                  minimumSize: const Size(40, 40),
                ),
                icon: const Icon(Icons.delete_outline_rounded, size: 20),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Divider(height: 1, color: Colors.white.withValues(alpha: 0.07)),
          const SizedBox(height: 13),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (memory.preferredName.isNotEmpty)
                _MemoryChip(
                  icon: Icons.badge_outlined,
                  label: "Call them ${memory.preferredName}",
                ),
              _MemoryChip(
                icon: Icons.translate_rounded,
                label: memory.language,
              ),
              _MemoryChip(icon: Icons.mood_rounded, label: memory.tone),
              _MemoryChip(
                icon: Icons.flag_outlined,
                label: "${memory.priority} priority",
              ),
            ],
          ),
          if (memory.instructions.isNotEmpty) ...[
            const SizedBox(height: 14),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: _surfaceLight,
                borderRadius: BorderRadius.circular(13),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.notes_rounded, color: _teal, size: 17),
                  const SizedBox(width: 9),
                  Expanded(
                    child: Text(
                      memory.instructions,
                      style: const TextStyle(
                        color: Color(0xFFCBD5E1),
                        fontSize: 12,
                        height: 1.4,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Future<void> editMemory(ContactMemory memory) async {
    final contact = ContactModel(
      id: memory.contactId,
      name: memory.contactName,
      phone: "",
    );

    await showDialog<void>(
      context: context,
      builder: (_) => _MemoryDialog(
        contacts: [contact],
        memoryService: _memoryService,
        onSaved: loadMemories,
        existingMemory: memory,
      ),
    );
  }
}

class _MemoryChip extends StatelessWidget {
  final IconData icon;
  final String label;

  const _MemoryChip({required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
      decoration: BoxDecoration(
        color: const Color(0xFF171E2B),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: Colors.white.withValues(alpha: 0.065)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: const Color(0xFF14B8A6)),
          const SizedBox(width: 6),
          Text(
            label,
            style: const TextStyle(
              color: Color(0xFFCBD5E1),
              fontSize: 11,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
      ),
    );
  }
}

class _MemoryDialog extends StatefulWidget {
  final List<ContactModel>? contacts;
  final ContactService? contactService;
  final MemoryService memoryService;
  final VoidCallback onSaved;
  final ContactMemory? existingMemory;

  const _MemoryDialog({
    this.contacts,
    this.contactService,
    required this.memoryService,
    required this.onSaved,
    this.existingMemory,
  });

  @override
  State<_MemoryDialog> createState() => _MemoryDialogState();
}

class _MemoryDialogState extends State<_MemoryDialog> {
  static const Color _surface = Color(0xFF111722);
  static const Color _teal = Color(0xFF14B8A6);

  List<ContactModel> contacts = [];
  ContactModel? selectedContact;
  bool isLoadingContacts = false;
  bool contactsPermissionDenied = false;
  String? contactLoadError;

  final relationshipController = TextEditingController();
  final preferredNameController = TextEditingController();
  final instructionsController = TextEditingController();

  String language = "Tinglish";
  String tone = "Warm";
  String priority = "Normal";

  bool isSaving = false;

  bool get isEditing => widget.existingMemory != null;

  @override
  void initState() {
    super.initState();
    final existingMemory = widget.existingMemory;
    if (existingMemory != null) {
      contacts = widget.contacts ?? [];
      selectedContact = contacts.first;
      relationshipController.text = existingMemory.relationship;
      preferredNameController.text = existingMemory.preferredName;
      instructionsController.text = existingMemory.instructions;
      language = existingMemory.language;
      tone = existingMemory.tone;
      priority = existingMemory.priority;
    } else if (widget.contacts != null) {
      contacts = widget.contacts!;
    } else {
      loadContacts();
    }
  }

  Future<void> loadContacts() async {
    final service = widget.contactService;
    if (service == null) {
      setState(() {
        contactLoadError = "Contact access is unavailable.";
      });
      return;
    }

    setState(() {
      isLoadingContacts = true;
      contactsPermissionDenied = false;
      contactLoadError = null;
    });

    try {
      final result = await service.getContacts(requirePhoneNumber: false);
      if (!mounted) return;
      setState(() {
        contacts = result;
        isLoadingContacts = false;
      });
    } on ContactsPermissionDeniedException {
      if (!mounted) return;
      setState(() {
        isLoadingContacts = false;
        contactsPermissionDenied = true;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        isLoadingContacts = false;
        contactLoadError = "Couldn't load your contacts. Please try again.";
      });
    }
  }

  @override
  void dispose() {
    relationshipController.dispose();
    preferredNameController.dispose();
    instructionsController.dispose();
    super.dispose();
  }

  Future<void> save() async {
    if (selectedContact == null) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text("Please select a contact.")));
      return;
    }

    setState(() => isSaving = true);

    final contact = selectedContact!;
    final memory = ContactMemory(
      contactId: contact.id,
      contactName: contact.name,
      relationship: relationshipController.text.trim(),
      preferredName: preferredNameController.text.trim(),
      language: language,
      tone: tone,
      priority: priority,
      instructions: instructionsController.text.trim(),
    );

    try {
      await widget.memoryService.saveMemory(memory);
      widget.onSaved();

      if (!mounted) return;

      Navigator.pop(context);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            "${memory.contactName} memory ${isEditing ? "updated" : "saved"}.",
          ),
        ),
      );
    } catch (_) {
      if (!mounted) return;
      setState(() => isSaving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text("Couldn't save this memory. Please try again."),
        ),
      );
    }
  }

  InputDecoration _inputDecoration({
    required String label,
    String? hint,
    Widget? prefixIcon,
  }) {
    return InputDecoration(
      labelText: label,
      hintText: hint,
      prefixIcon: prefixIcon,
      labelStyle: const TextStyle(color: Color(0xFF94A3B8)),
      hintStyle: TextStyle(color: Colors.white.withValues(alpha: 0.35)),
      filled: true,
      fillColor: const Color(0xFF0B0F14),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.1)),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.1)),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: _teal, width: 1.4),
      ),
    );
  }

  DropdownButtonFormField<T> _dropdown<T>({
    required String label,
    required T value,
    required List<T> values,
    required ValueChanged<T?> onChanged,
  }) {
    return DropdownButtonFormField<T>(
      initialValue: value,
      dropdownColor: _surface,
      style: const TextStyle(color: Colors.white, fontSize: 14),
      decoration: _inputDecoration(label: label),
      items: values
          .map(
            (item) =>
                DropdownMenuItem<T>(value: item, child: Text(item.toString())),
          )
          .toList(),
      onChanged: isSaving ? null : onChanged,
    );
  }

  Widget _contactLoadMessage(String message, {required bool showRetry}) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xFF171E2B),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
      ),
      child: Column(
        children: [
          Text(
            message,
            textAlign: TextAlign.center,
            style: const TextStyle(
              color: Color(0xFFCBD5E1),
              fontSize: 13,
              height: 1.45,
            ),
          ),
          if (showRetry) ...[
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: isLoadingContacts ? null : loadContacts,
              style: OutlinedButton.styleFrom(
                foregroundColor: _teal,
                side: BorderSide(color: _teal.withValues(alpha: 0.35)),
              ),
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text("Try Again"),
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final title = isEditing ? "Edit Contact Memory" : "Add Contact Memory";
    final canSave =
        !isSaving &&
        !isLoadingContacts &&
        !contactsPermissionDenied &&
        contactLoadError == null &&
        contacts.isNotEmpty;

    return Dialog.fullscreen(
      backgroundColor: _surface,
      child: Scaffold(
        backgroundColor: _surface,
        appBar: AppBar(
          backgroundColor: _surface,
          foregroundColor: Colors.white,
          elevation: 0,
          leading: IconButton(
            tooltip: "Cancel",
            onPressed: isSaving ? null : () => Navigator.pop(context),
            icon: const Icon(Icons.close_rounded),
          ),
          titleSpacing: 4,
          title: Row(
            children: [
              const Icon(Icons.psychology_alt_rounded, color: _teal, size: 22),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  title,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
        ),
        body: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: _teal.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: _teal.withValues(alpha: 0.16)),
                  ),
                  child: const Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.auto_awesome_rounded, color: _teal, size: 19),
                      SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          "These preferences help EchoAgent personalize messages for this contact. Your selected message language still takes priority.",
                          style: TextStyle(
                            color: Color(0xFFCBD5E1),
                            fontSize: 12,
                            height: 1.45,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 20),
                if (!isEditing && isLoadingContacts)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 30),
                    child: Column(
                      children: [
                        CircularProgressIndicator(color: _teal),
                        SizedBox(height: 12),
                        Text(
                          "Loading your contacts...",
                          style: TextStyle(color: Color(0xFF94A3B8)),
                        ),
                      ],
                    ),
                  )
                else if (!isEditing && contactsPermissionDenied)
                  _contactLoadMessage(
                    "Contacts permission is off. Allow Contacts access for EchoAgent in your phone settings, then tap Try Again.",
                    showRetry: true,
                  )
                else if (!isEditing && contactLoadError != null)
                  _contactLoadMessage(contactLoadError!, showRetry: true)
                else if (!isEditing && contacts.isEmpty)
                  _contactLoadMessage(
                    "No phone contacts were found. Add a contact to your phone, then try again.",
                    showRetry: true,
                  )
                else ...[
                  if (isEditing)
                    InputDecorator(
                      decoration: _inputDecoration(
                        label: "Contact",
                        prefixIcon: const Icon(Icons.person_outline_rounded),
                      ),
                      child: Text(
                        widget.existingMemory!.contactName,
                        style: const TextStyle(color: Colors.white70),
                      ),
                    )
                  else
                    DropdownButtonFormField<ContactModel>(
                      initialValue: selectedContact,
                      dropdownColor: _surface,
                      style: const TextStyle(color: Colors.white, fontSize: 14),
                      decoration: _inputDecoration(
                        label: "Contact",
                        prefixIcon: const Icon(Icons.person_outline_rounded),
                      ),
                      items: contacts
                          .map(
                            (contact) => DropdownMenuItem(
                              value: contact,
                              child: Text(
                                contact.name,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                          )
                          .toList(),
                      onChanged: isSaving
                          ? null
                          : (value) => setState(() => selectedContact = value),
                    ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: relationshipController,
                    enabled: !isSaving,
                    textCapitalization: TextCapitalization.sentences,
                    style: const TextStyle(color: Colors.white),
                    decoration: _inputDecoration(
                      label: "Relationship",
                      hint: "For example, Mother",
                      prefixIcon: const Icon(Icons.favorite_border_rounded),
                    ),
                  ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: preferredNameController,
                    enabled: !isSaving,
                    textCapitalization: TextCapitalization.words,
                    style: const TextStyle(color: Colors.white),
                    decoration: _inputDecoration(
                      label: "Preferred name",
                      hint: "For example, Amma",
                      prefixIcon: const Icon(Icons.badge_outlined),
                    ),
                  ),
                  const SizedBox(height: 14),
                  _dropdown<String>(
                    label: "Preferred language",
                    value: language,
                    values: const ["English", "Telugu", "Tinglish", "Hindi"],
                    onChanged: (value) {
                      if (value != null) setState(() => language = value);
                    },
                  ),
                  const SizedBox(height: 14),
                  _dropdown<String>(
                    label: "Tone",
                    value: tone,
                    values: const ["Warm", "Casual", "Professional", "Neutral"],
                    onChanged: (value) {
                      if (value != null) setState(() => tone = value);
                    },
                  ),
                  const SizedBox(height: 14),
                  _dropdown<String>(
                    label: "Priority",
                    value: priority,
                    values: const ["Normal", "High", "Emergency"],
                    onChanged: (value) {
                      if (value != null) setState(() => priority = value);
                    },
                  ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: instructionsController,
                    enabled: !isSaving,
                    textCapitalization: TextCapitalization.sentences,
                    style: const TextStyle(color: Colors.white),
                    minLines: 3,
                    maxLines: 5,
                    decoration: _inputDecoration(
                      label: "Custom instructions",
                      hint: "For example, keep messages short and warm.",
                      prefixIcon: const Icon(Icons.notes_rounded),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
        bottomNavigationBar: SafeArea(
          top: false,
          child: Container(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 16),
            decoration: BoxDecoration(
              color: _surface,
              border: Border(
                top: BorderSide(color: Colors.white.withValues(alpha: 0.08)),
              ),
            ),
            child: Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: isSaving ? null : () => Navigator.pop(context),
                    style: OutlinedButton.styleFrom(
                      foregroundColor: const Color(0xFFCBD5E1),
                      minimumSize: const Size(0, 50),
                      side: BorderSide(
                        color: Colors.white.withValues(alpha: 0.13),
                      ),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(15),
                      ),
                    ),
                    child: const Text("Cancel"),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  flex: 2,
                  child: FilledButton.icon(
                    onPressed: canSave ? save : null,
                    style: FilledButton.styleFrom(
                      backgroundColor: _teal,
                      disabledBackgroundColor: _teal.withValues(alpha: 0.25),
                      foregroundColor: const Color(0xFF06201E),
                      minimumSize: const Size(0, 50),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(15),
                      ),
                    ),
                    icon: isSaving
                        ? const SizedBox(
                            width: 17,
                            height: 17,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Color(0xFF06201E),
                            ),
                          )
                        : const Icon(Icons.check_rounded),
                    label: Text(
                      isSaving
                          ? (isEditing ? "Updating..." : "Saving...")
                          : (isEditing ? "Save Changes" : "Save Memory"),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
