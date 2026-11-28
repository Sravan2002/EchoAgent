import 'package:flutter/material.dart';

import '../models/contact_model.dart';
import '../models/contact_memory.dart';
import '../services/api_service.dart';
import '../services/contact_service.dart';
import '../services/memory_service.dart';
import '../services/device_context_service.dart';
import 'preview_screen.dart';

class ContactPickerScreen extends StatefulWidget {
  final String audience;
  final String mode;
  final ContactService? contactService;

  const ContactPickerScreen({
    super.key,
    required this.audience,
    required this.mode,
    this.contactService,
  });

  @override
  State<ContactPickerScreen> createState() => _ContactPickerScreenState();
}

class _ContactPickerScreenState extends State<ContactPickerScreen> {
  // ==========================================================
  // Services
  // ==========================================================

  late final ContactService _contactService;
  final ApiService _apiService = ApiService();
  final MemoryService _memoryService = MemoryService();
  final DeviceContextService _deviceContextService = DeviceContextService();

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

      if (!mounted) return;

      setState(() {
        contacts = result;
        filteredContacts = result;
        isLoading = false;
        contactLoadError = null;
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
    final query = value.toLowerCase().trim();

    setState(() {
      if (query.isEmpty) {
        filteredContacts = contacts;
      } else {
        filteredContacts = contacts.where((contact) {
          return contact.name.toLowerCase().contains(query);
        }).toList();
      }
    });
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

  void selectAll() {
    setState(() {
      if (selectedContacts.length == contacts.length) {
        selectedContacts.clear();
      } else {
        selectedContacts = List<ContactModel>.from(contacts);
      }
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
      // ======================================================
      // STEP 1: Memories
      // ======================================================

      final memories = await getSelectedContactMemories().timeout(
        const Duration(seconds: 15),
        onTimeout: () {
          return <ContactMemory>[];
        },
      );

      // ======================================================
      // STEP 2: Contact Names
      // ======================================================

      final contactNames = selectedContacts
          .map((contact) => contact.name)
          .toList();

      // ======================================================
      // STEP 3: Device Context
      // ======================================================

      DeviceContext? deviceContext;

      if (widget.mode == "Travel" ||
          widget.mode == "Emergency" ||
          widget.mode == "Hospital") {
        deviceContext = await _deviceContextService.getDeviceContext();
      }

      // ======================================================
      // STEP 4: Broadcast
      // ======================================================

      String? broadcastAudience;

      if (isBroadcast) {
        broadcastAudience = widget.audience;
      }

      // ======================================================
      // STEP 5: Backend
      // ======================================================

      final message = await _apiService.generateMessage(
        mode: widget.mode,

        audience: isBroadcast ? "Custom" : widget.audience,

        language: "Tinglish",

        contacts: contactNames,

        memories: memories,

        broadcastAudience: broadcastAudience,

        deviceContext: deviceContext,
      );

      // ======================================================
      // STEP 6: Response
      // ======================================================

      if (!mounted) return;

      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => PreviewScreen(
            message: message,
            contacts: selectedContacts,
            mode: widget.mode,
            audience: widget.audience,
            locationWarning: deviceContext?.locationWarning,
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
    final allSelected =
        contacts.isNotEmpty && selectedContacts.length == contacts.length;

    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                "Your contacts",
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 17,
                  fontWeight: FontWeight.w800,
                ),
              ),

              const SizedBox(height: 3),

              Text(
                "${contacts.length} contacts available",
                style: const TextStyle(color: Color(0xFF64748B), fontSize: 11),
              ),
            ],
          ),
        ),

        if (contacts.isNotEmpty)
          TextButton(
            onPressed: selectAll,
            style: TextButton.styleFrom(foregroundColor: modeColor),
            child: Text(
              allSelected ? "Clear All" : "Select All",
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
            ),
          ),
      ],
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
