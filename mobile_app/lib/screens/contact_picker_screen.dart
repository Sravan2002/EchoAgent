import 'package:flutter/material.dart';

import '../models/contact_model.dart';
import '../models/contact_memory.dart';
import '../services/api_service.dart';
import '../services/audience_service.dart';
import '../services/contact_service.dart';
import '../services/memory_service.dart';
import '../services/device_context_service.dart';
import '../services/offline_message_templates.dart';
import 'preview_screen.dart';

class ContactPickerScreen extends StatefulWidget {
  final String audience;
  final String mode;
  final ContactService? contactService;
  final ApiService? apiService;
  final DeviceContextService? deviceContextService;
  final AudienceService? audienceService;

  /// Longest wait for the AI before an offline template is offered in the
  /// urgent modes. Broadcast keeps the API's own timeout.
  final Duration aiTimeout;

  const ContactPickerScreen({
    super.key,
    required this.audience,
    required this.mode,
    this.contactService,
    this.apiService,
    this.deviceContextService,
    this.audienceService,
    this.aiTimeout = const Duration(seconds: 15),
  });

  @override
  State<ContactPickerScreen> createState() => _ContactPickerScreenState();
}

class _ContactPickerScreenState extends State<ContactPickerScreen> {
  // ==========================================================
  // Services
  // ==========================================================

  late final ContactService _contactService;
  late final ApiService _apiService;
  final MemoryService _memoryService = MemoryService();
  late final DeviceContextService _deviceContextService;
  late final AudienceService _audienceService;

  // ==========================================================
  // Controllers
  // ==========================================================

  final TextEditingController searchController = TextEditingController();

  // ==========================================================
  // Contact State
  // ==========================================================

  List<ContactModel> contacts = [];
  List<ContactModel> filteredContacts = [];
  List<ContactModel> selectedContacts = [];

  // ==========================================================
  // Audience State
  // ==========================================================

  Set<String> audienceMemberIds = {};
  bool showAllContacts = false;
  bool audienceDataUnreadable = false;

  String? get audienceGroup => AudienceService.groupFor(widget.audience);

  List<ContactModel> get assignedContacts => contacts
      .where((contact) => audienceMemberIds.contains(contact.id))
      .toList();

  bool get isAudienceFiltered =>
      audienceGroup != null && !showAllContacts && assignedContacts.isNotEmpty;

  // Contacts the audience applies to, before searching. Falls back to every
  // contact when none are assigned yet or the user chose to see all.
  List<ContactModel> get audienceContacts =>
      isAudienceFiltered ? assignedContacts : contacts;

  // ==========================================================
  // UI State
  // ==========================================================

  bool isLoading = true;
  bool isGenerating = false;
  Object? contactLoadError;

  // ==========================================================
  // Broadcast
  // ==========================================================

  bool get isBroadcast => widget.mode.toLowerCase() == "broadcast";

  // ==========================================================
  // Mode Configuration
  // ==========================================================

  String get modeTitle {
    switch (widget.mode.toLowerCase()) {
      case "busy":
        return "Who should know?";

      case "emergency":
        return "Who should respond?";

      case "travel":
        return "Who should know about your travel?";

      case "hospital":
        return "Who should know?";

      case "broadcast":
        return "Who should receive this?";

      default:
        return "Who should know?";
    }
  }

  String get modeSubtitle {
    switch (widget.mode.toLowerCase()) {
      case "busy":
        return "Select the people who should know "
            "you're currently unavailable.";

      case "emergency":
        return "Select the people you need to "
            "reach urgently.";

      case "travel":
        return "Select the people you'd like to "
            "keep updated while travelling.";

      case "hospital":
        return "Select the people who should "
            "receive your update.";

      case "broadcast":
        return "Select multiple contacts for "
            "this broadcast.";

      default:
        return "Select the people who should "
            "receive your message.";
    }
  }

  String get modeExample {
    switch (widget.mode.toLowerCase()) {
      case "busy":
        return "I'm in a meeting right now. "
            "I'll get back to you later.";

      case "emergency":
        return "I need you to call me "
            "as soon as possible.";

      case "travel":
        return "I'm travelling right now, "
            "so I may respond later.";

      case "hospital":
        return "I'm at the hospital right now. "
            "I'll update you when I can.";

      case "broadcast":
        return "Tell my friends I'll be "
            "30 minutes late.";

      default:
        return "Generate a natural message "
            "for your selected contacts.";
    }
  }

  Color get modeColor {
    switch (widget.mode.toLowerCase()) {
      case "busy":
        return const Color(0xFF22C55E);

      case "emergency":
        return const Color(0xFFEF4444);

      case "travel":
        return const Color(0xFFF59E0B);

      case "hospital":
        return const Color(0xFF3B82F6);

      case "broadcast":
        return const Color(0xFFA855F7);

      default:
        return const Color(0xFF6366F1);
    }
  }

  IconData get modeIcon {
    switch (widget.mode.toLowerCase()) {
      case "busy":
        return Icons.access_time_rounded;

      case "emergency":
        return Icons.priority_high_rounded;

      case "travel":
        return Icons.flight_takeoff_rounded;

      case "hospital":
        return Icons.local_hospital_rounded;

      case "broadcast":
        return Icons.campaign_rounded;

      default:
        return Icons.chat_rounded;
    }
  }

  // ==========================================================
  // Init
  // ==========================================================

  @override
  void initState() {
    super.initState();
    _contactService = widget.contactService ?? ContactService();
    _apiService = widget.apiService ?? ApiService();
    _deviceContextService =
        widget.deviceContextService ?? DeviceContextService();
    _audienceService = widget.audienceService ?? AudienceService();
    loadContacts();
  }

  // ==========================================================
  // Dispose
  // ==========================================================

  @override
  void dispose() {
    searchController.dispose();
    super.dispose();
  }

  // ==========================================================
  // Load Contacts
  // ==========================================================

  Future<void> loadContacts() async {
    try {
      final result = await _contactService.getContacts();
      final audience = await _loadAudienceMembers();

      if (!mounted) return;

      setState(() {
        contacts = result;
        audienceMemberIds = audience.$1;
        audienceDataUnreadable = audience.$2;
        isLoading = false;
        contactLoadError = null;
        _applyFilters();
      });
    } catch (e) {
      if (!mounted) return;

      setState(() {
        isLoading = false;
        contactLoadError = e;
      });

      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text("Unable to load contacts.\n$e")));
    }
  }

  // A broken audience store must never block the flow: fall back to all
  // contacts and tell the user.
  Future<(Set<String>, bool)> _loadAudienceMembers() async {
    if (audienceGroup == null) {
      return (<String>{}, false);
    }
    try {
      return (
        await _audienceService
            .getMemberIds(widget.audience)
            .timeout(const Duration(seconds: 3)),
        false,
      );
    } catch (_) {
      return (<String>{}, true);
    }
  }

  Future<void> retryContactLoad() async {
    setState(() {
      isLoading = true;
      contactLoadError = null;
    });
    await loadContacts();
  }

  // ==========================================================
  // Search
  // ==========================================================

  void search(String value) {
    setState(_applyFilters);
  }

  // Visible list = audience contacts narrowed by the search text.
  void _applyFilters() {
    final query = searchController.text.toLowerCase().trim();
    final base = audienceContacts;

    filteredContacts = query.isEmpty
        ? base
        : base
              .where((contact) => contact.name.toLowerCase().contains(query))
              .toList();
  }

  // ==========================================================
  // Select / Unselect
  // ==========================================================

  void toggleSelection(ContactModel contact) {
    setState(() {
      if (selectedContacts.contains(contact)) {
        selectedContacts.remove(contact);
      } else {
        selectedContacts.add(contact);
      }
    });
  }

  // ==========================================================
  // Select All
  // ==========================================================

  bool get allVisibleSelected =>
      filteredContacts.isNotEmpty &&
      filteredContacts.every(selectedContacts.contains);

  // Acts only on the contacts currently shown.
  void selectAll() {
    setState(() {
      if (allVisibleSelected) {
        selectedContacts.removeWhere(filteredContacts.contains);
      } else {
        for (final contact in filteredContacts) {
          if (!selectedContacts.contains(contact)) {
            selectedContacts.add(contact);
          }
        }
      }
    });
  }

  // ==========================================================
  // Audience Membership
  // ==========================================================

  void setShowAllContacts(bool value) {
    setState(() {
      showAllContacts = value;
      _applyFilters();
      // Never keep recipients that are no longer on screen.
      final visible = audienceContacts;
      selectedContacts.removeWhere((contact) => !visible.contains(contact));
    });
  }

  Future<void> manageAudience() async {
    final group = audienceGroup;
    if (group == null) return;

    final chosen = await showModalBottomSheet<Set<String>>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF111722),
      builder: (_) => _AudienceMembersSheet(
        title: "$group contacts",
        contacts: contacts,
        initialIds: audienceMemberIds,
        color: modeColor,
      ),
    );

    if (chosen == null || !mounted) return;

    try {
      await _audienceService.setMemberIds(widget.audience, chosen);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text("Unable to save this group.")),
      );
      return;
    }

    if (!mounted) return;
    setState(() {
      audienceMemberIds = chosen;
      audienceDataUnreadable = false;
      showAllContacts = false;
      _applyFilters();
      final visible = audienceContacts;
      selectedContacts.removeWhere((contact) => !visible.contains(contact));
    });
  }

  // ==========================================================
  // Memory
  // ==========================================================

  Future<List<ContactMemory>> getSelectedContactMemories() async {
    final List<ContactMemory> memories = [];

    for (final contact in selectedContacts) {
      try {
        final memory = await _memoryService
            .getMemoryForContact(contact.id)
            .timeout(const Duration(seconds: 5));

        if (memory != null) {
          memories.add(memory);
        }
      } on Exception {
        // Continue without saved memory when loading fails.
      }
    }

    return memories;
  }

  // ==========================================================
  // Generate Message
  // ==========================================================

  bool get _isUrgentMode => OfflineMessageTemplates.isSupported(widget.mode);

  bool get _usesLocation => const {
    "travel",
    "emergency",
    "hospital",
  }.contains(widget.mode.toLowerCase());

  // Never throws: missing device details only mean less context.
  Future<DeviceContext?> _loadDeviceContext() async {
    try {
      return await _deviceContextService.getDeviceContext();
    } catch (_) {
      return null;
    }
  }

  // Backend requires a broadcast audience for Broadcast mode; never empty.
  String? get _broadcastAudience {
    if (!isBroadcast) return null;
    final audience = widget.audience.trim();
    return audience.isEmpty ? "Custom" : audience;
  }

  Future<String> _requestAiMessage({
    required List<String> contactNames,
    required List<ContactMemory> memories,
    required DeviceContext? deviceContext,
  }) {
    final request = _apiService.generateMessage(
      mode: widget.mode,

      audience: isBroadcast ? "Custom" : widget.audience,

      language: "Tinglish",

      contacts: contactNames,

      memories: memories,

      broadcastAudience: _broadcastAudience,

      deviceContext: deviceContext,
    );

    return _isUrgentMode ? request.timeout(widget.aiTimeout) : request;
  }

  Future<void> continueWorkflow() async {
    if (selectedContacts.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text("Please select at least one contact.")),
      );

      return;
    }

    setState(() {
      isGenerating = true;
    });

    try {
      final contactNames = selectedContacts
          .map((contact) => contact.name)
          .toList();

      // ======================================================
      // STEP 1: Device context starts now so GPS runs while the
      // memories load (its own time limit applies).
      // ======================================================

      final deviceContextFuture = _usesLocation
          ? _loadDeviceContext()
          : Future<DeviceContext?>.value();

      // ======================================================
      // STEP 2: Memories
      // ======================================================

      final memories = await getSelectedContactMemories().timeout(
        const Duration(seconds: 15),
        onTimeout: () {
          return <ContactMemory>[];
        },
      );

      final deviceContext = await deviceContextFuture;

      // ======================================================
      // STEP 3: Backend, with an offline template when it fails
      // ======================================================

      String message;
      var isOfflineTemplate = false;

      try {
        message = await _requestAiMessage(
          contactNames: contactNames,
          memories: memories,
          deviceContext: deviceContext,
        );
      } catch (_) {
        final template = OfflineMessageTemplates.build(
          mode: widget.mode,
          contactNames: contactNames,
          deviceContext: deviceContext,
        );
        if (template == null) rethrow;
        message = template;
        isOfflineTemplate = true;
      }

      // ======================================================
      // STEP 4: Preview
      // ======================================================

      if (!mounted) return;

      final locationWarning =
          deviceContext?.locationWarning ??
          (_usesLocation && deviceContext == null
              ? "Location is unavailable."
              : null);

      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => PreviewScreen(
            message: message,
            contacts: selectedContacts,
            mode: widget.mode,
            audience: widget.audience,
            locationWarning: locationWarning,
            offlineNotice: isOfflineTemplate
                ? OfflineMessageTemplates.notice(widget.mode)
                : null,
            onRetryWithAi: isOfflineTemplate
                ? () => _requestAiMessage(
                    contactNames: contactNames,
                    memories: memories,
                    deviceContext: deviceContext,
                  )
                : null,
          ),
        ),
      );
    } catch (e) {
      if (!mounted) return;

      final errorMessage = e is ApiException
          ? e.message
          : "Something went wrong while generating the message. Please try again.";
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(errorMessage)));
    } finally {
      if (mounted) {
        setState(() {
          isGenerating = false;
        });
      }
    }
  }

  // ==========================================================
  // UI
  // ==========================================================

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF080B12),

      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        titleSpacing: 4,
        title: Row(
          children: [
            Container(
              width: 38,
              height: 38,
              decoration: BoxDecoration(
                color: modeColor.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(11),
              ),
              child: Icon(modeIcon, color: modeColor, size: 20),
            ),

            const SizedBox(width: 10),

            Text(
              isBroadcast ? "Broadcast" : widget.mode,
              style: const TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.w800,
              ),
            ),
          ],
        ),
      ),

      body: isLoading
          ? _buildLoading()
          : contactLoadError != null
          ? _buildContactLoadError()
          : Column(
              children: [
                Expanded(
                  child: SingleChildScrollView(
                    physics: const BouncingScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(20, 8, 20, 30),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _buildHeader(),

                        const SizedBox(height: 18),

                        _buildExample(),

                        const SizedBox(height: 22),

                        _buildSearch(),

                        const SizedBox(height: 18),

                        _buildContactHeader(),

                        const SizedBox(height: 10),

                        _buildContactList(),
                      ],
                    ),
                  ),
                ),

                _buildBottomAction(),
              ],
            ),
    );
  }

  // ==========================================================
  // Header
  // ==========================================================

  Widget _buildHeader() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Container(
              width: 52,
              height: 52,
              decoration: BoxDecoration(
                color: modeColor.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: modeColor.withValues(alpha: 0.18)),
              ),
              child: Icon(modeIcon, color: modeColor, size: 25),
            ),

            const SizedBox(width: 14),

            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    modeTitle,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 25,
                      fontWeight: FontWeight.w800,
                      height: 1.1,
                    ),
                  ),

                  const SizedBox(height: 6),

                  Text(
                    modeSubtitle,
                    style: const TextStyle(
                      color: Color(0xFF94A3B8),
                      fontSize: 12.5,
                      height: 1.4,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ],
    );
  }

  // ==========================================================
  // Example
  // ==========================================================

  Widget _buildExample() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: const Color(0xFF111722),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: Colors.white.withValues(alpha: 0.05)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 34,
            height: 34,
            decoration: BoxDecoration(
              color: modeColor.withValues(alpha: 0.10),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Icon(
              Icons.lightbulb_outline_rounded,
              color: modeColor,
              size: 18,
            ),
          ),

          const SizedBox(width: 11),

          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  "EXAMPLE",
                  style: TextStyle(
                    color: modeColor,
                    fontSize: 9,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 0.8,
                  ),
                ),

                const SizedBox(height: 5),

                Text(
                  modeExample,
                  style: const TextStyle(
                    color: Color(0xFFCBD5E1),
                    fontSize: 12.5,
                    height: 1.45,
                    fontStyle: FontStyle.italic,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // Search
  // ==========================================================

  Widget _buildSearch() {
    return Container(
      height: 54,
      decoration: BoxDecoration(
        color: const Color(0xFF111722),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white.withValues(alpha: 0.06)),
      ),
      child: TextField(
        controller: searchController,
        onChanged: search,
        style: const TextStyle(color: Colors.white, fontSize: 13),
        decoration: InputDecoration(
          hintText: "Search contacts...",
          hintStyle: const TextStyle(color: Color(0xFF64748B), fontSize: 13),
          prefixIcon: const Icon(
            Icons.search_rounded,
            color: Color(0xFF64748B),
            size: 21,
          ),
          suffixIcon: searchController.text.isNotEmpty
              ? IconButton(
                  onPressed: () {
                    searchController.clear();
                    search("");
                  },
                  icon: const Icon(
                    Icons.close_rounded,
                    color: Color(0xFF64748B),
                    size: 19,
                  ),
                )
              : null,
          border: InputBorder.none,
          contentPadding: const EdgeInsets.symmetric(vertical: 16),
        ),
      ),
    );
  }

  // ==========================================================
  // Contact Header
  // ==========================================================

  Widget _buildContactHeader() {
    final allSelected = allVisibleSelected;
    final group = audienceGroup;
    final total = contacts.length;
    final shown = audienceContacts.length;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    isAudienceFiltered ? "$group contacts" : "Your contacts",
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 17,
                      fontWeight: FontWeight.w800,
                    ),
                  ),

                  const SizedBox(height: 3),

                  Text(
                    isAudienceFiltered
                        ? "$shown of $total contacts"
                        : "$total contacts available",
                    style: const TextStyle(
                      color: Color(0xFF64748B),
                      fontSize: 11,
                    ),
                  ),
                ],
              ),
            ),

            if (filteredContacts.isNotEmpty)
              TextButton(
                onPressed: selectAll,
                style: TextButton.styleFrom(foregroundColor: modeColor),
                child: Text(
                  allSelected ? "Clear All" : "Select All",
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
          ],
        ),

        if (group != null && contacts.isNotEmpty) ...[
          const SizedBox(height: 10),
          _buildAudienceControls(group),
        ],
      ],
    );
  }

  // ==========================================================
  // Audience Controls
  // ==========================================================

  Widget _buildAudienceControls(String group) {
    final hasAssigned = assignedContacts.isNotEmpty;
    final String message;

    if (audienceDataUnreadable) {
      message =
          "Saved $group contacts could not be read, so all contacts are shown. "
          "Assigning contacts will reset them.";
    } else if (!hasAssigned) {
      message =
          "No contacts are assigned to $group yet, so all contacts are shown.";
    } else if (showAllContacts) {
      message = "Showing all contacts, not just $group.";
    } else {
      message = "Showing only contacts assigned to $group.";
    }

    return Container(
      key: const Key("audienceControls"),
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFF111722),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: modeColor.withValues(alpha: 0.18)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            message,
            style: const TextStyle(
              color: Color(0xFF94A3B8),
              fontSize: 11.5,
              height: 1.4,
            ),
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            children: [
              TextButton.icon(
                key: const Key("manageAudienceButton"),
                onPressed: manageAudience,
                icon: const Icon(Icons.group_add_rounded, size: 17),
                label: Text(hasAssigned ? "Edit $group" : "Assign $group"),
                style: TextButton.styleFrom(foregroundColor: modeColor),
              ),
              if (hasAssigned)
                TextButton.icon(
                  key: const Key("toggleShowAllButton"),
                  onPressed: () => setShowAllContacts(!showAllContacts),
                  icon: Icon(
                    showAllContacts
                        ? Icons.filter_alt_rounded
                        : Icons.people_outline_rounded,
                    size: 17,
                  ),
                  label: Text(
                    showAllContacts ? "Show $group only" : "Show all contacts",
                  ),
                  style: TextButton.styleFrom(
                    foregroundColor: const Color(0xFF94A3B8),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // Contact List
  // ==========================================================

  Widget _buildContactList() {
    if (filteredContacts.isEmpty) {
      return Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(vertical: 50),
        child: Column(
          children: [
            Icon(
              Icons.person_search_rounded,
              color: const Color(0xFF475569),
              size: 42,
            ),

            const SizedBox(height: 12),

            const Text(
              "No contacts found",
              style: TextStyle(
                color: Colors.white,
                fontSize: 15,
                fontWeight: FontWeight.w700,
              ),
            ),

            const SizedBox(height: 5),

            const Text(
              "Try searching with another name.",
              style: TextStyle(color: Color(0xFF64748B), fontSize: 12),
            ),
          ],
        ),
      );
    }

    return ListView.builder(
      itemCount: filteredContacts.length,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemBuilder: (context, index) {
        final contact = filteredContacts[index];

        final isSelected = selectedContacts.contains(contact);

        return _buildContactTile(contact, isSelected);
      },
    );
  }

  // ==========================================================
  // Contact Tile
  // ==========================================================

  Widget _buildContactTile(ContactModel contact, bool isSelected) {
    final String name = contact.name.trim().isEmpty
        ? "Unknown"
        : contact.name.trim();

    final String initial = name.substring(0, 1).toUpperCase();

    return GestureDetector(
      onTap: () {
        toggleSelection(contact);
      },
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 180),
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.all(13),
        decoration: BoxDecoration(
          color: isSelected
              ? modeColor.withValues(alpha: 0.09)
              : const Color(0xFF111722),
          borderRadius: BorderRadius.circular(18),
          border: Border.all(
            color: isSelected
                ? modeColor.withValues(alpha: 0.45)
                : Colors.white.withValues(alpha: 0.05),
            width: isSelected ? 1.2 : 1,
          ),
        ),
        child: Row(
          children: [
            // Avatar
            AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              width: 48,
              height: 48,
              decoration: BoxDecoration(
                color: isSelected
                    ? modeColor.withValues(alpha: 0.16)
                    : const Color(0xFF1E293B),
                shape: BoxShape.circle,
              ),
              child: Center(
                child: Text(
                  initial,
                  style: TextStyle(
                    color: isSelected ? modeColor : const Color(0xFFCBD5E1),
                    fontSize: 17,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ),

            const SizedBox(width: 13),

            // Contact info
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 14.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),

                  const SizedBox(height: 4),

                  Text(
                    contact.phone,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFF64748B),
                      fontSize: 11.5,
                    ),
                  ),
                ],
              ),
            ),

            const SizedBox(width: 10),

            // Selection indicator
            AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              width: 27,
              height: 27,
              decoration: BoxDecoration(
                color: isSelected ? modeColor : Colors.transparent,
                shape: BoxShape.circle,
                border: Border.all(
                  color: isSelected ? modeColor : const Color(0xFF475569),
                  width: 1.5,
                ),
              ),
              child: isSelected
                  ? const Icon(
                      Icons.check_rounded,
                      color: Colors.white,
                      size: 17,
                    )
                  : null,
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // Bottom Action
  // ==========================================================

  Widget _buildBottomAction() {
    final count = selectedContacts.length;

    return Container(
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 18),
      decoration: BoxDecoration(
        color: const Color(0xFF0B0F17),
        border: Border(
          top: BorderSide(color: Colors.white.withValues(alpha: 0.06)),
        ),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.25),
            blurRadius: 18,
            offset: const Offset(0, -5),
          ),
        ],
      ),
      child: SafeArea(
        top: false,
        child: Column(
          children: [
            if (count > 0)
              Padding(
                padding: const EdgeInsets.only(bottom: 9),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(
                      Icons.check_circle_rounded,
                      color: modeColor,
                      size: 16,
                    ),

                    const SizedBox(width: 6),

                    Text(
                      "$count contact"
                      "${count == 1 ? '' : 's'} selected",
                      style: TextStyle(
                        color: modeColor,
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
              ),

            SizedBox(
              width: double.infinity,
              height: 56,
              child: ElevatedButton(
                onPressed: isGenerating || count == 0 ? null : continueWorkflow,
                style: ElevatedButton.styleFrom(
                  backgroundColor: modeColor,
                  disabledBackgroundColor: const Color(0xFF1E293B),
                  foregroundColor: Colors.white,
                  elevation: 0,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(17),
                  ),
                ),
                child: isGenerating
                    ? const Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          SizedBox(
                            width: 20,
                            height: 20,
                            child: CircularProgressIndicator(
                              strokeWidth: 2.2,
                              color: Colors.white,
                            ),
                          ),
                          SizedBox(width: 11),
                          Text(
                            "Generating...",
                            style: TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      )
                    : Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Text(
                            isBroadcast
                                ? "Generate Broadcast"
                                : "Generate Message",
                            style: const TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w800,
                            ),
                          ),

                          const SizedBox(width: 8),

                          const Icon(Icons.arrow_forward_rounded, size: 19),
                        ],
                      ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // Loading
  // ==========================================================

  Widget _buildLoading() {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Container(
            width: 64,
            height: 64,
            decoration: BoxDecoration(
              color: modeColor.withValues(alpha: 0.10),
              shape: BoxShape.circle,
            ),
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: CircularProgressIndicator(
                strokeWidth: 2.5,
                color: modeColor,
              ),
            ),
          ),

          const SizedBox(height: 18),

          const Text(
            "Loading your contacts...",
            style: TextStyle(
              color: Colors.white,
              fontSize: 14,
              fontWeight: FontWeight.w700,
            ),
          ),

          const SizedBox(height: 6),

          const Text(
            "Just a moment",
            style: TextStyle(color: Color(0xFF64748B), fontSize: 12),
          ),
        ],
      ),
    );
  }

  Widget _buildContactLoadError() {
    final error = contactLoadError!;
    final permissionDenied = error is ContactsPermissionDeniedException;

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              permissionDenied
                  ? Icons.contacts_rounded
                  : Icons.cloud_off_rounded,
              color: modeColor,
              size: 44,
            ),
            const SizedBox(height: 16),
            Text(
              permissionDenied
                  ? "Contacts permission denied"
                  : "Unable to load contacts",
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 18,
                fontWeight: FontWeight.w800,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              permissionDenied
                  ? "Unable to load contacts.\n$error\nAllow contacts access and try again."
                  : "Unable to load contacts.\n$error",
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: Color(0xFF94A3B8),
                fontSize: 13,
                height: 1.5,
              ),
            ),
            const SizedBox(height: 20),
            ElevatedButton.icon(
              key: const Key("retryContactLoadButton"),
              onPressed: retryContactLoad,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text("Try again"),
              style: ElevatedButton.styleFrom(
                backgroundColor: modeColor,
                foregroundColor: Colors.white,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _AudienceMembersSheet extends StatefulWidget {
  const _AudienceMembersSheet({
    required this.title,
    required this.contacts,
    required this.initialIds,
    required this.color,
  });

  final String title;
  final List<ContactModel> contacts;
  final Set<String> initialIds;
  final Color color;

  @override
  State<_AudienceMembersSheet> createState() => _AudienceMembersSheetState();
}

class _AudienceMembersSheetState extends State<_AudienceMembersSheet> {
  late final Set<String> _ids = {...widget.initialIds};
  String _query = "";

  @override
  Widget build(BuildContext context) {
    final query = _query.toLowerCase().trim();
    final visible = query.isEmpty
        ? widget.contacts
        : widget.contacts
              .where((contact) => contact.name.toLowerCase().contains(query))
              .toList();

    return SafeArea(
      child: Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.of(context).viewInsets.bottom,
        ),
        child: SizedBox(
          height: MediaQuery.of(context).size.height * 0.75,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 18, 20, 4),
                child: Text(
                  widget.title,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 20),
                child: Text(
                  "Choose who belongs to this group.",
                  style: TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 6),
                child: TextField(
                  key: const Key("audienceSheetSearch"),
                  onChanged: (value) => setState(() => _query = value),
                  style: const TextStyle(color: Colors.white, fontSize: 13),
                  decoration: const InputDecoration(
                    hintText: "Search contacts...",
                    hintStyle: TextStyle(color: Color(0xFF64748B)),
                    prefixIcon: Icon(Icons.search_rounded),
                    isDense: true,
                  ),
                ),
              ),
              Expanded(
                child: ListView.builder(
                  itemCount: visible.length,
                  itemBuilder: (context, index) {
                    final contact = visible[index];
                    return CheckboxListTile(
                      key: Key("audienceMember_${contact.id}"),
                      value: _ids.contains(contact.id),
                      activeColor: widget.color,
                      title: Text(
                        contact.name.trim().isEmpty ? "Unknown" : contact.name,
                        style: const TextStyle(color: Colors.white),
                      ),
                      subtitle: Text(
                        contact.phone,
                        style: const TextStyle(color: Color(0xFF64748B)),
                      ),
                      onChanged: (checked) => setState(() {
                        if (checked == true) {
                          _ids.add(contact.id);
                        } else {
                          _ids.remove(contact.id);
                        }
                      }),
                    );
                  },
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
                child: Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: () => Navigator.pop(context),
                        child: const Text("Cancel"),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: ElevatedButton(
                        key: const Key("saveAudienceButton"),
                        onPressed: () => Navigator.pop(context, _ids),
                        style: ElevatedButton.styleFrom(
                          backgroundColor: widget.color,
                          foregroundColor: Colors.white,
                        ),
                        child: Text("Save (${_ids.length})"),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
