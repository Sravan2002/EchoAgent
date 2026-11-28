import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/contact_model.dart';
import '../services/api_service.dart';
import '../services/notification_service.dart';
import '../services/text_to_speech_service.dart';
import '../widgets/message_dictation_button.dart';

class PreviewScreen extends StatefulWidget {
  final String message;
  final List<ContactModel> contacts;
  final String mode;
  final String audience;
  final String? locationWarning;
  final SpeechOutput? speechOutput;
  final ReminderScheduler? reminderScheduler;

  /// Set when the message is a locally built template rather than AI output.
  final String? offlineNotice;

  /// Asks the AI for a replacement for an offline template.
  final Future<String> Function()? onRetryWithAi;

  const PreviewScreen({
    super.key,
    required this.message,
    required this.contacts,
    this.mode = "Message",
    this.audience = "",
    this.locationWarning,
    this.speechOutput,
    this.reminderScheduler,
    this.offlineNotice,
    this.onRetryWithAi,
  });

  @override
  State<PreviewScreen> createState() => _PreviewScreenState();
}

class _PreviewScreenState extends State<PreviewScreen> {
  late TextEditingController messageController;
  late TextEditingController customMinutesController;

  bool isEditing = false;
  bool isScheduling = false;
  bool isSpeaking = false;
  bool isRetryingWithAi = false;
  late bool isOfflineTemplate = widget.offlineNotice != null;
  late final SpeechOutput _speechOutput;

  Color get modeColor => switch (widget.mode.toLowerCase()) {
    "busy" => const Color(0xFF22C55E),
    "emergency" => const Color(0xFFEF4444),
    "travel" => const Color(0xFFF59E0B),
    "hospital" => const Color(0xFF38BDF8),
    "broadcast" => const Color(0xFFA855F7),
    _ => const Color(0xFF818CF8),
  };

  IconData get modeIcon => switch (widget.mode.toLowerCase()) {
    "busy" => Icons.hourglass_bottom_rounded,
    "emergency" => Icons.emergency_rounded,
    "travel" => Icons.flight_takeoff_rounded,
    "hospital" => Icons.local_hospital_rounded,
    "broadcast" => Icons.campaign_rounded,
    _ => Icons.auto_awesome_rounded,
  };

  @override
  void initState() {
    super.initState();

    messageController = TextEditingController(text: widget.message);

    customMinutesController = TextEditingController();
    _speechOutput = widget.speechOutput ?? DeviceSpeechOutput();
  }

  @override
  void dispose() {
    _speechOutput.stop().catchError((Object _) {});
    messageController.dispose();
    customMinutesController.dispose();
    super.dispose();
  }

  // ==========================================================
  // CURRENT MESSAGE
  // ==========================================================

  String get currentMessage {
    return messageController.text.trim();
  }

  Future<void> toggleSpeechPlayback() async {
    if (isSpeaking) {
      try {
        await _speechOutput.stop();
      } catch (error) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text("Unable to stop playback.\n$error")),
          );
        }
      } finally {
        if (mounted) {
          setState(() {
            isSpeaking = false;
          });
        }
      }
      return;
    }

    if (currentMessage.isEmpty) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text("Message cannot be empty.")));
      return;
    }

    setState(() {
      isSpeaking = true;
    });

    try {
      await _speechOutput.speak(currentMessage);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text("Unable to read the message aloud.\n$error")),
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          isSpeaking = false;
        });
      }
    }
  }

  // ==========================================================
  // SEND SMS
  // ==========================================================

  Future<void> sendSms(BuildContext context) async {
    // --------------------------------------------------------
    // Contact validation
    // --------------------------------------------------------

    if (widget.contacts.isEmpty) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text("No contact selected.")));
      return;
    }

    // --------------------------------------------------------
    // Message validation
    // --------------------------------------------------------

    final String message = currentMessage;

    if (message.isEmpty) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text("Message cannot be empty.")));
      return;
    }

    // --------------------------------------------------------
    // Contact
    // --------------------------------------------------------

    final recipients = widget.contacts
        .where((contact) => contact.phone.trim().isNotEmpty)
        .toList();

    if (recipients.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text("Selected contacts do not have phone numbers."),
        ),
      );
      return;
    }

    // ========================================================
    // NATIVE ANDROID SMS
    // ========================================================

    const MethodChannel smsChannel = MethodChannel("echoagent/sms");

    try {
      final dynamic rawResult = await smsChannel.invokeMethod("sendSms", {
        "phoneNumbers": recipients
            .map((contact) => contact.phone.trim())
            .toList(),
        "message": message,
      });

      if (!context.mounted) {
        return;
      }

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            describeSmsResult(rawResult, recipientCount: recipients.length),
          ),
        ),
      );
    } on PlatformException catch (e) {
      if (!context.mounted) {
        return;
      }

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text("Unable to send SMS.\n${e.message ?? e.code}")),
      );
    } catch (e) {
      if (!context.mounted) {
        return;
      }

      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text("Unable to send SMS.\n$e")));
    }
  }

  // Turns the native "sendSms" result into a user-facing status message.
  //
  // Expected shapes from the Android side:
  //   * Fallback opened:   {"openedExternally": true, "fallbackReason": ...}
  //   * Real send attempt: {"openedExternally": false,
  //                         "results": [{"phoneNumber": ..., "status":
  //                         "sent" | "failed" | "unknown", "reason": ...}]}
  @visibleForTesting
  static String describeSmsResult(
    dynamic rawResult, {
    required int recipientCount,
  }) {
    if (rawResult is! Map) {
      // Unexpected/legacy payload shape; avoid claiming a false success.
      return "Message sent.";
    }

    final bool openedExternally = rawResult["openedExternally"] == true;

    if (openedExternally) {
      return "SMS app opened - please tap send.";
    }

    final List<dynamic> results =
        (rawResult["results"] as List<dynamic>?) ?? const [];

    if (results.isEmpty) {
      return "Message sent.";
    }

    final int total = results.length;
    int sentCount = 0;

    for (final entry in results) {
      if (entry is Map && entry["status"] == "sent") {
        sentCount++;
      }
    }

    if (sentCount == 0) {
      return "Unable to send the message to any contact.";
    }

    if (sentCount == total) {
      return total == 1
          ? "Message sent."
          : "Sent to all $total contacts.";
    }

    return "Sent to $sentCount of $total contacts.";
  }

  // ==========================================================
  // EDIT MESSAGE
  // ==========================================================

  Future<void> startEditing() async {
    if (isSpeaking) {
      try {
        await _speechOutput.stop();
      } catch (error) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text("Unable to stop playback.\n$error")),
          );
        }
      }
    }

    if (!mounted) {
      return;
    }

    setState(() {
      isSpeaking = false;
      isEditing = true;
    });
  }

  // ==========================================================
  // SAVE EDITED MESSAGE
  // ==========================================================

  void saveEditedMessage() {
    if (messageController.text.trim().isEmpty) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text("Message cannot be empty.")));
      return;
    }

    setState(() {
      isEditing = false;
    });

    ScaffoldMessenger.of(
      context,
    ).showSnackBar(const SnackBar(content: Text("Message updated.")));
  }

  // ==========================================================
  // REMINDER DIALOG
  // ==========================================================

  Future<void> showReminderDialog() async {
    if (currentMessage.isEmpty) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text("Message cannot be empty.")));
      return;
    }

    final selectedDuration = await showDialog<Duration>(
      context: context,
      builder: (dialogContext) {
        return AlertDialog(
          scrollable: true,
          backgroundColor: const Color(0xFF151B23),
          surfaceTintColor: Colors.transparent,
          insetPadding: const EdgeInsets.symmetric(
            horizontal: 20,
            vertical: 24,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24),
            side: BorderSide(color: modeColor.withValues(alpha: 0.26)),
          ),
          titlePadding: const EdgeInsets.fromLTRB(20, 20, 20, 8),
          contentPadding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
          actionsPadding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
          title: Row(
            children: [
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(
                  color: modeColor.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(13),
                ),
                child: Icon(Icons.alarm_add_rounded, color: modeColor),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      "Set a reminder",
                      style: TextStyle(
                        color: Colors.white,
                        fontSize: 18,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      "Choose when to follow up",
                      style: TextStyle(
                        color: Colors.white.withValues(alpha: 0.58),
                        fontSize: 12,
                        fontWeight: FontWeight.w400,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                "QUICK REMINDERS",
                style: TextStyle(
                  color: modeColor,
                  fontSize: 10,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 1,
                ),
              ),
              const SizedBox(height: 10),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  _quickReminderButton(
                    dialogContext,
                    "5 min",
                    const Duration(minutes: 5),
                  ),
                  _quickReminderButton(
                    dialogContext,
                    "15 min",
                    const Duration(minutes: 15),
                  ),
                  _quickReminderButton(
                    dialogContext,
                    "30 min",
                    const Duration(minutes: 30),
                  ),
                  _quickReminderButton(
                    dialogContext,
                    "1 hour",
                    const Duration(hours: 1),
                  ),
                  _quickReminderButton(
                    dialogContext,
                    "2 hours",
                    const Duration(hours: 2),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              const Divider(),
              const SizedBox(height: 12),
              const Text(
                "CUSTOM TIME",
                style: TextStyle(
                  color: Colors.white70,
                  fontSize: 10,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 1,
                ),
              ),
              const SizedBox(height: 9),
              TextField(
                controller: customMinutesController,
                keyboardType: TextInputType.number,
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w600,
                ),
                decoration: InputDecoration(
                  labelText: "Minutes from now",
                  hintText: "For example, 45",
                  labelStyle: TextStyle(
                    color: modeColor.withValues(alpha: 0.9),
                  ),
                  hintStyle: TextStyle(
                    color: Colors.white.withValues(alpha: 0.38),
                  ),
                  prefixIcon: Icon(Icons.schedule_rounded, color: modeColor),
                  filled: true,
                  fillColor: const Color(0xFF0B0F14),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(15),
                    borderSide: BorderSide(
                      color: Colors.white.withValues(alpha: 0.12),
                    ),
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(15),
                    borderSide: BorderSide(
                      color: Colors.white.withValues(alpha: 0.12),
                    ),
                  ),
                  focusedBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(15),
                    borderSide: BorderSide(color: modeColor, width: 1.5),
                  ),
                ),
              ),
              const SizedBox(height: 10),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  onPressed: () {
                    final minutes = int.tryParse(
                      customMinutesController.text.trim(),
                    );

                    if (minutes == null || minutes <= 0) {
                      ScaffoldMessenger.of(dialogContext).showSnackBar(
                        const SnackBar(
                          content: Text("Enter a valid number of minutes."),
                        ),
                      );
                      return;
                    }

                    Navigator.pop(dialogContext, Duration(minutes: minutes));
                  },
                  style: ElevatedButton.styleFrom(
                    backgroundColor: modeColor,
                    foregroundColor: Colors.black,
                    minimumSize: const Size.fromHeight(48),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(14),
                    ),
                  ),
                  child: const Text(
                    "Set custom reminder",
                    style: TextStyle(fontWeight: FontWeight.w800),
                  ),
                ),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              style: TextButton.styleFrom(
                foregroundColor: Colors.white.withValues(alpha: 0.7),
              ),
              child: const Text("Cancel"),
            ),
          ],
        );
      },
    );

    customMinutesController.clear();

    if (selectedDuration == null) {
      return;
    }

    await scheduleReminder(selectedDuration);
  }

  // ==========================================================
  // QUICK REMINDER BUTTON
  // ==========================================================

  Widget _quickReminderButton(
    BuildContext dialogContext,
    String label,
    Duration duration,
  ) {
    return SizedBox(
      width: 126,
      height: 40,
      child: OutlinedButton(
        onPressed: () => Navigator.pop(dialogContext, duration),
        style: OutlinedButton.styleFrom(
          foregroundColor: Colors.white,
          backgroundColor: modeColor.withValues(alpha: 0.07),
          side: BorderSide(color: modeColor.withValues(alpha: 0.25)),
          padding: const EdgeInsets.symmetric(horizontal: 8),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(13),
          ),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.alarm_rounded, size: 15, color: modeColor),
            const SizedBox(width: 6),
            Text(
              label,
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // RETRY WITH AI (offline template only)
  // ==========================================================

  Future<void> retryWithAi() async {
    final retry = widget.onRetryWithAi;
    if (retry == null || isRetryingWithAi) {
      return;
    }

    setState(() {
      isRetryingWithAi = true;
    });

    try {
      final aiMessage = (await retry()).trim();

      if (!mounted) {
        return;
      }

      if (aiMessage.isEmpty) {
        throw StateError("empty message");
      }

      if (currentMessage != widget.message.trim()) {
        final replace = await showDialog<bool>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: const Text("Replace your edits?"),
            content: Text(aiMessage),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext, false),
                child: const Text("Keep mine"),
              ),
              TextButton(
                onPressed: () => Navigator.pop(dialogContext, true),
                child: const Text("Use AI message"),
              ),
            ],
          ),
        );

        if (replace != true || !mounted) {
          return;
        }
      }

      setState(() {
        messageController.text = aiMessage;
        isOfflineTemplate = false;
      });

      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text("Replaced with an AI-generated message.")),
      );
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              error is ApiException
                  ? "${error.message}\nThe offline template is still available."
                  : "Could not reach the AI service. The offline template is still available.",
            ),
          ),
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          isRetryingWithAi = false;
        });
      }
    }
  }

  // ==========================================================
  // SCHEDULE REMINDER
  // ==========================================================

  Future<void> scheduleReminder(Duration duration) async {
    if (widget.contacts.isEmpty) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text("No contact selected.")));
      return;
    }

    setState(() {
      isScheduling = true;
    });

    try {
      final recipientNames = widget.contacts
          .map((contact) => contact.name)
          .where((name) => name.trim().isNotEmpty)
          .toList();
      final recipientLabel = recipientNames.isEmpty
          ? "your selected contacts"
          : recipientNames.join(", ");
      final reminderTitle = recipientNames.length == 1
          ? "Call ${recipientNames.first}"
          : "Get back to your contacts";
      final reminderBody = recipientNames.length == 1
          ? "You wanted to get back to ${recipientNames.first}."
          : "You wanted to get back to $recipientLabel.";

      final scheduledFor = DateTime.now().add(duration);
      final notificationId = DateTime.now().millisecondsSinceEpoch & 0x7FFFFFFF;

      await (widget.reminderScheduler ?? NotificationService.instance)
          .scheduleReminder(
            id: notificationId,
            title: reminderTitle,
            body: reminderBody,
            delay: duration,
          );

      if (!mounted) {
        return;
      }

      final totalMinutes = duration.inMinutes;

      String timeText;

      if (totalMinutes < 60) {
        timeText = "$totalMinutes ${totalMinutes == 1 ? "minute" : "minutes"}";
      } else if (totalMinutes % 60 == 0 && totalMinutes < 1440) {
        final hours = totalMinutes ~/ 60;
        timeText = "$hours ${hours == 1 ? "hour" : "hours"}";
      } else if (totalMinutes >= 1440 && totalMinutes % 1440 == 0) {
        final days = totalMinutes ~/ 1440;
        timeText = "$days ${days == 1 ? "day" : "days"}";
      } else {
        final hours = totalMinutes ~/ 60;
        final minutes = totalMinutes % 60;
        timeText =
            "${hours > 0 ? "$hours ${hours == 1 ? "hour" : "hours"} " : ""}"
            "$minutes ${minutes == 1 ? "minute" : "minutes"}";
      }

      final clockHour = scheduledFor.hour % 12 == 0
          ? 12
          : scheduledFor.hour % 12;
      final clockTime =
          "$clockHour:${scheduledFor.minute.toString().padLeft(2, "0")} "
          "${scheduledFor.hour >= 12 ? "PM" : "AM"}";

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text("Reminder set for $timeText (around $clockTime)."),
        ),
      );
    } catch (e) {
      if (!mounted) {
        return;
      }

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            e is NotificationPermissionDeniedException
                ? e.toString()
                : "Could not schedule reminder.\n$e",
          ),
        ),
      );
    } finally {
      if (mounted) {
        setState(() {
          isScheduling = false;
        });
      }
    }
  }

  // ==========================================================
  // BUILD
  // ==========================================================

  @override
  Widget build(BuildContext context) {
    final recipientName = widget.contacts.length == 1
        ? widget.contacts.first.name
        : "${widget.contacts.length} contacts";

    final recipientPhone = widget.contacts.length == 1
        ? widget.contacts.first.phone
        : "";

    return Scaffold(
      backgroundColor: const Color(0xFF0B0F14),
      resizeToAvoidBottomInset: false,

      appBar: AppBar(
        backgroundColor: const Color(0xFF0B0F14),
        elevation: 0,
        centerTitle: false,
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: () => Navigator.pop(context),
        ),
        title: const Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              "Message Preview",
              style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
            ),
            SizedBox(height: 2),
            Text(
              "Review your message before sending",
              style: TextStyle(
                fontSize: 12,
                color: Colors.white54,
                fontWeight: FontWeight.w400,
              ),
            ),
          ],
        ),
      ),

      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(18, 8, 18, 10),

          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (widget.locationWarning != null) ...[
                Container(
                  width: double.infinity,
                  margin: const EdgeInsets.only(bottom: 16),
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: const Color(0xFF3B2F13),
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(
                      color: Colors.amber.withValues(alpha: 0.35),
                    ),
                  ),
                  child: Text(
                    "${widget.locationWarning} "
                    "This message was generated without location.",
                    style: const TextStyle(
                      color: Colors.amberAccent,
                      fontSize: 12,
                    ),
                  ),
                ),
              ],

              if (isOfflineTemplate) ...[
                Container(
                  key: const Key("offlineTemplateNotice"),
                  width: double.infinity,
                  margin: const EdgeInsets.only(bottom: 16),
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1E2A3A),
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(
                      color: const Color(0xFF38BDF8).withValues(alpha: 0.35),
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        widget.offlineNotice ?? "",
                        style: const TextStyle(
                          color: Color(0xFFBAE6FD),
                          fontSize: 12,
                          height: 1.4,
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextButton.icon(
                        key: const Key("retryWithAiButton"),
                        onPressed:
                            isRetryingWithAi ||
                                isEditing ||
                                widget.onRetryWithAi == null
                            ? null
                            : retryWithAi,
                        icon: isRetryingWithAi
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : const Icon(Icons.auto_awesome, size: 17),
                        label: Text(
                          isRetryingWithAi ? "Retrying..." : "Retry with AI",
                        ),
                      ),
                    ],
                  ),
                ),
              ],

              // =====================================================
              // RECIPIENT CARD
              // =====================================================
              if (widget.contacts.isNotEmpty) ...[
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(16),

                  decoration: BoxDecoration(
                    color: const Color(0xFF151B23),
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(
                      color: Colors.white.withValues(alpha: 0.07),
                    ),
                  ),

                  child: Row(
                    children: [
                      Container(
                        width: 48,
                        height: 48,

                        decoration: BoxDecoration(
                          color: const Color(0xFF202936),
                          shape: BoxShape.circle,
                        ),

                        child: const Icon(
                          Icons.person_outline,
                          color: Colors.white70,
                          size: 25,
                        ),
                      ),

                      const SizedBox(width: 14),

                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              "TO",
                              style: TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.w700,
                                letterSpacing: 1.2,
                                color: Colors.white38,
                              ),
                            ),

                            const SizedBox(height: 4),

                            Text(
                              recipientName,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                fontSize: 17,
                                fontWeight: FontWeight.w600,
                              ),
                            ),

                            if (recipientPhone.isNotEmpty) ...[
                              const SizedBox(height: 3),

                              Text(
                                recipientPhone,
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: Colors.white54,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),

                      const Icon(
                        Icons.verified_outlined,
                        size: 21,
                        color: Colors.white54,
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 24),
              ],

              // =====================================================
              // MESSAGE HEADER
              // =====================================================
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,

                children: [
                  const Text(
                    "YOUR MESSAGE",
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      letterSpacing: 1.3,
                      color: Colors.white60,
                    ),
                  ),

                  if (currentMessage.isNotEmpty)
                    Text(
                      "${currentMessage.length} characters",
                      style: const TextStyle(
                        fontSize: 11,
                        color: Colors.white38,
                      ),
                    ),
                ],
              ),

              const SizedBox(height: 10),

              // =====================================================
              // MESSAGE CARD
              // =====================================================
              Expanded(
                child: Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: [
                        modeColor.withValues(alpha: 0.13),
                        const Color(0xFF151B23),
                        const Color(0xFF111722),
                      ],
                    ),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(
                      color: modeColor.withValues(alpha: 0.28),
                    ),
                    boxShadow: [
                      BoxShadow(
                        blurRadius: 22,
                        offset: const Offset(0, 9),
                        color: modeColor.withValues(alpha: 0.08),
                      ),
                    ],
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            width: 42,
                            height: 42,
                            decoration: BoxDecoration(
                              color: modeColor.withValues(alpha: 0.16),
                              borderRadius: BorderRadius.circular(13),
                            ),
                            child: Icon(modeIcon, color: modeColor, size: 21),
                          ),
                          const SizedBox(width: 11),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text(
                                  "READY TO REVIEW",
                                  style: TextStyle(
                                    color: Colors.white,
                                    fontSize: 12,
                                    fontWeight: FontWeight.w800,
                                    letterSpacing: 0.8,
                                  ),
                                ),
                                const SizedBox(height: 3),
                                Text(
                                  widget.mode,
                                  style: TextStyle(
                                    color: modeColor,
                                    fontSize: 12,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          if (widget.audience.isNotEmpty)
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 10,
                                vertical: 6,
                              ),
                              decoration: BoxDecoration(
                                color: Colors.white.withValues(alpha: 0.06),
                                borderRadius: BorderRadius.circular(20),
                                border: Border.all(
                                  color: Colors.white.withValues(alpha: 0.08),
                                ),
                              ),
                              child: Text(
                                widget.audience,
                                style: const TextStyle(
                                  color: Colors.white70,
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                            ),
                          MessageDictationButton(
                            messageController: messageController,
                            color: modeColor,
                          ),
if (!isEditing)
                            IconButton(
                              onPressed: currentMessage.isEmpty
                                  ? null
                                  : toggleSpeechPlayback,
                              constraints: const BoxConstraints.tightFor(
                                width: 42,
                                height: 42,
                              ),
                              padding: EdgeInsets.zero,
                              visualDensity: VisualDensity.compact,
                              tooltip: isSpeaking
                                  ? "Stop speaking"
                                  : "Listen to message",
                              icon: Icon(
                                isSpeaking
                                    ? Icons.stop_circle_rounded
                                    : Icons.volume_up_rounded,
                                color: modeColor,
                              ),
                            ),
                        ],
                      ),
                      const SizedBox(height: 16),
                      Divider(
                        height: 1,
                        color: Colors.white.withValues(alpha: 0.09),
                      ),
                      const SizedBox(height: 16),
                      Expanded(
                        child: isEditing
                            ? TextField(
                                controller: messageController,
                                maxLines: null,
                                expands: true,
                                textAlignVertical: TextAlignVertical.top,
                                style: const TextStyle(
                                  fontSize: 16,
                                  height: 1.55,
                                  color: Colors.white,
                                ),
                                decoration: const InputDecoration(
                                  border: InputBorder.none,
                                  hintText: "Edit your message...",
                                  hintStyle: TextStyle(color: Colors.white30),
                                ),
                              )
                            : SingleChildScrollView(
                                child: Text(
                                  currentMessage,
                                  style: const TextStyle(
                                    fontSize: 17,
                                    height: 1.6,
                                    color: Color(0xFFF1F5F9),
                                  ),
                                ),
                              ),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Icon(
                            Icons.info_outline_rounded,
                            size: 15,
                            color: Colors.white.withValues(alpha: 0.48),
                          ),
                          const SizedBox(width: 7),
                          Expanded(
                            child: Text(
                              "You can edit it before opening your SMS app.",
                              style: TextStyle(
                                color: Colors.white.withValues(alpha: 0.52),
                                fontSize: 11,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),

              const SizedBox(height: 12),

              // =====================================================
              // GENERATED INDICATOR
              // =====================================================
              if (!isEditing)
                Row(
                  children: [
                    Icon(
                      isOfflineTemplate
                          ? Icons.edit_note_rounded
                          : Icons.auto_awesome,
                      size: 15,
                      color: Colors.white54,
                    ),

                    const SizedBox(width: 7),

                    Text(
                      isOfflineTemplate
                          ? "Offline template (not AI-generated)"
                          : "Generated message",
                      style: TextStyle(
                        fontSize: 12,
                        color: Colors.white.withValues(alpha: 0.45),
                      ),
                    ),
                  ],
                ),

              const SizedBox(height: 16),

              // =====================================================
              // ACTIONS
              // =====================================================
              if (isEditing) ...[
                // SAVE
                SizedBox(
                  width: double.infinity,
                  height: 56,
                  child: ElevatedButton(
                    onPressed: saveEditedMessage,
                    style: ElevatedButton.styleFrom(
                      backgroundColor: modeColor,
                      foregroundColor: Colors.black,
                      elevation: 5,
                      shadowColor: modeColor.withValues(alpha: 0.28),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(17),
                      ),
                    ),
                    child: const Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(Icons.check_circle_outline_rounded, size: 21),
                        SizedBox(width: 10),
                        Text(
                          "Save Changes",
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),

                const SizedBox(height: 10),

                // CANCEL
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: OutlinedButton(
                    onPressed: () {
                      setState(() {
                        messageController.text = widget.message;
                        isEditing = false;
                      });
                    },
                    style: OutlinedButton.styleFrom(
                      foregroundColor: Colors.white.withValues(alpha: 0.82),
                      backgroundColor: Colors.white.withValues(alpha: 0.035),
                      side: BorderSide(
                        color: Colors.white.withValues(alpha: 0.12),
                      ),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(15),
                      ),
                    ),
                    child: const Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(Icons.close_rounded, size: 18),
                        SizedBox(width: 8),
                        Text(
                          "Cancel Edit",
                          style: TextStyle(fontWeight: FontWeight.w600),
                        ),
                      ],
                    ),
                  ),
                ),
              ]
              // =====================================================
              // NORMAL ACTIONS
              // =====================================================
              else ...[
                // SEND MESSAGE
                SizedBox(
                  width: double.infinity,
                  height: 60,
                  child: ElevatedButton(
                    onPressed: () => sendSms(context),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.white,
                      foregroundColor: Colors.black,
                      elevation: 5,
                      shadowColor: modeColor.withValues(alpha: 0.22),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(18),
                      ),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(Icons.send_rounded, size: 21, color: modeColor),
                        const SizedBox(width: 10),
                        const Text(
                          "Send Message",
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Icon(
                          Icons.arrow_forward_rounded,
                          size: 19,
                          color: Colors.black.withValues(alpha: 0.48),
                        ),
                      ],
                    ),
                  ),
                ),

                const SizedBox(height: 12),

                // SECONDARY ACTIONS
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: isScheduling ? null : showReminderDialog,
                        style: OutlinedButton.styleFrom(
                          minimumSize: const Size(0, 62),
                          padding: const EdgeInsets.symmetric(
                            horizontal: 8,
                            vertical: 8,
                          ),
                          foregroundColor: Colors.white,
                          backgroundColor: modeColor.withValues(alpha: 0.09),
                          side: BorderSide(
                            color: modeColor.withValues(alpha: 0.28),
                          ),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(16),
                          ),
                        ),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            if (isScheduling)
                              SizedBox(
                                width: 19,
                                height: 19,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: modeColor,
                                ),
                              )
                            else
                              Icon(
                                Icons.alarm_add_rounded,
                                size: 20,
                                color: modeColor,
                              ),
                            const SizedBox(width: 8),
                            Flexible(
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    isScheduling ? "Setting..." : "Remind Me",
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  if (!isScheduling)
                                    Text(
                                      "Set a follow-up",
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        fontSize: 10,
                                        color: Colors.white.withValues(
                                          alpha: 0.55,
                                        ),
                                      ),
                                    ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),

                    const SizedBox(width: 10),

                    Expanded(
                      child: OutlinedButton(
                        onPressed: startEditing,
                        style: OutlinedButton.styleFrom(
                          minimumSize: const Size(0, 62),
                          padding: const EdgeInsets.symmetric(
                            horizontal: 8,
                            vertical: 8,
                          ),
                          foregroundColor: Colors.white,
                          backgroundColor: Colors.white.withValues(
                            alpha: 0.035,
                          ),
                          side: BorderSide(
                            color: Colors.white.withValues(alpha: 0.12),
                          ),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(16),
                          ),
                        ),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(
                              Icons.edit_note_rounded,
                              size: 20,
                              color: modeColor,
                            ),
                            const SizedBox(width: 8),
                            Flexible(
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text(
                                    "Edit",
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  Text(
                                    "Make changes",
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                      fontSize: 10,
                                      color: Colors.white.withValues(
                                        alpha: 0.55,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),

                const SizedBox(height: 10),

                // GO BACK
                SizedBox(
                  width: double.infinity,
                  height: 42,
                  child: TextButton.icon(
                    onPressed: () {
                      Navigator.pop(context);
                    },
                    icon: const Icon(Icons.arrow_back_rounded, size: 17),
                    label: const Text("Go Back"),
                    style: TextButton.styleFrom(
                      foregroundColor: Colors.white.withValues(alpha: 0.68),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(13),
                      ),
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
