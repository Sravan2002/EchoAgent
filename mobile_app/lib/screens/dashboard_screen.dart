import 'package:flutter/material.dart';

import 'busy_mode_screen.dart';
import 'memory_screen.dart';
import 'emergency_mode_screen.dart';
import 'travel_mode_screen.dart';
import 'hospital_mode_screen.dart';
import 'broadcast_mode_screen.dart';
import 'call_setup_screen.dart';
import 'dialer_screen.dart';
import 'voice_command_screen.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key});

  // ==========================================================
  // COLORS
  // ==========================================================

  static const Color background = Color(0xFF080B12);

  static const Color surface = Color(0xFF111722);

  static const Color surfaceLight = Color(0xFF171E2B);

  static const Color textPrimary = Color(0xFFF8FAFC);

  static const Color textSecondary = Color(0xFF94A3B8);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,

      body: SafeArea(
        child: SingleChildScrollView(
          physics: const BouncingScrollPhysics(),

          padding: const EdgeInsets.fromLTRB(20, 18, 20, 30),

          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,

            children: [
              // ==================================================
              // HEADER
              // ==================================================
              _buildHeader(),

              const SizedBox(height: 26),

              // ==================================================
              // AI HERO CARD
              // ==================================================
              _buildAiHeroCard(context),

              const SizedBox(height: 30),

              // ==================================================
              // CALL AGENT
              // ==================================================
              _buildCallAgentCard(context),

              const SizedBox(height: 12),

              _buildDialerButton(context),

              const SizedBox(height: 30),

              // ==================================================
              // SECTION TITLE
              // ==================================================
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,

                children: [
                  const Text(
                    "Communication Modes",
                    style: TextStyle(
                      color: textPrimary,
                      fontSize: 19,
                      fontWeight: FontWeight.w700,
                    ),
                  ),

                  Text(
                    "5 modes",
                    style: TextStyle(color: textSecondary, fontSize: 13),
                  ),
                ],
              ),

              const SizedBox(height: 15),

              // ==================================================
              // MODE GRID
              // ==================================================
              Row(
                children: [
                  Expanded(
                    child: _buildModeCard(
                      context: context,
                      icon: Icons.access_time_rounded,
                      emoji: "🟢",
                      title: "Busy",
                      subtitle: "Can't talk right now",
                      accent: const Color(0xFF22C55E),
                      screen: const BusyModeScreen(),
                    ),
                  ),

                  const SizedBox(width: 14),

                  Expanded(
                    child: _buildModeCard(
                      context: context,
                      icon: Icons.warning_amber_rounded,
                      emoji: "🚨",
                      title: "Emergency",
                      subtitle: "Need help quickly",
                      accent: const Color(0xFFEF4444),
                      screen: const EmergencyModeScreen(),
                    ),
                  ),
                ],
              ),

              const SizedBox(height: 14),

              Row(
                children: [
                  Expanded(
                    child: _buildModeCard(
                      context: context,
                      icon: Icons.flight_takeoff_rounded,
                      emoji: "✈️",
                      title: "Travel",
                      subtitle: "On the move",
                      accent: const Color(0xFFF59E0B),
                      screen: const TravelModeScreen(),
                    ),
                  ),

                  const SizedBox(width: 14),

                  Expanded(
                    child: _buildModeCard(
                      context: context,
                      icon: Icons.local_hospital_rounded,
                      emoji: "🏥",
                      title: "Hospital",
                      subtitle: "Health updates",
                      accent: const Color(0xFF3B82F6),
                      screen: const HospitalModeScreen(),
                    ),
                  ),
                ],
              ),

              const SizedBox(height: 14),

              // ==================================================
              // BROADCAST
              // ==================================================
              _buildWideModeCard(
                context: context,
                emoji: "📢",
                title: "Broadcast",
                subtitle: "Reach multiple contacts with one message",
                accent: const Color(0xFFA855F7),
                screen: const BroadcastModeScreen(),
              ),

              const SizedBox(height: 28),

              // ==================================================
              // MEMORY
              // ==================================================
              const Text(
                "Personalization",
                style: TextStyle(
                  color: textPrimary,
                  fontSize: 19,
                  fontWeight: FontWeight.w700,
                ),
              ),

              const SizedBox(height: 14),

              _buildMemoryCard(context),

              const SizedBox(height: 28),

              // ==================================================
              // FOOTER
              // ==================================================
              Center(
                child: Text(
                  "EchoAgent • Communicate once. Reach naturally.",
                  style: TextStyle(
                    color: textSecondary.withValues(alpha: 0.65),
                    fontSize: 11,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  // ==========================================================
  // HEADER
  // ==========================================================

  Widget _buildHeader() {
    return Row(
      children: [
        Container(
          width: 48,
          height: 48,

          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(15),

            gradient: const LinearGradient(
              colors: [Color(0xFF6366F1), Color(0xFF8B5CF6)],
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
            ),

            boxShadow: [
              BoxShadow(
                color: const Color(0xFF6366F1).withValues(alpha: 0.25),
                blurRadius: 18,
                spreadRadius: 1,
              ),
            ],
          ),

          child: const Center(
            child: Text("🤖", style: TextStyle(fontSize: 24)),
          ),
        ),

        const SizedBox(width: 13),

        const Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,

            children: [
              Text(
                "EchoAgent",
                style: TextStyle(
                  color: textPrimary,
                  fontSize: 22,
                  fontWeight: FontWeight.w800,
                  letterSpacing: -0.4,
                ),
              ),

              SizedBox(height: 2),

              Text(
                "Your personal communication assistant",
                style: TextStyle(color: textSecondary, fontSize: 12),
              ),
            ],
          ),
        ),

        Container(
          width: 38,
          height: 38,

          decoration: BoxDecoration(
            color: surfaceLight,
            borderRadius: BorderRadius.circular(12),
          ),

          child: IconButton(
            key: const Key('settingsUnavailableButton'),
            onPressed: null,
            tooltip: 'Settings unavailable',
            disabledColor: textSecondary.withValues(alpha: 0.55),
            icon: const Icon(Icons.settings_outlined, size: 20),
          ),
        ),
      ],
    );
  }

  // ==========================================================
  // AI HERO CARD
  // ==========================================================

  Widget _buildAiHeroCard(BuildContext context) {
    return GestureDetector(
      onTap: () {
        Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const VoiceCommandScreen()),
        );
      },

      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(20),

        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(24),

          gradient: const LinearGradient(
            colors: [Color(0xFF1E1B4B), Color(0xFF312E81), Color(0xFF1E293B)],
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
          ),

          border: Border.all(
            color: const Color(0xFF6366F1).withValues(alpha: 0.25),
          ),
        ),

        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,

                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 9,
                      vertical: 5,
                    ),

                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(20),
                    ),

                    child: const Text(
                      "✨ AI COMMUNICATION",
                      style: TextStyle(
                        color: Color(0xFFC4B5FD),
                        fontSize: 10,
                        fontWeight: FontWeight.w700,
                        letterSpacing: 0.7,
                      ),
                    ),
                  ),

                  const SizedBox(height: 12),

                  const Text(
                    "Communicate smarter.",
                    style: TextStyle(
                      color: textPrimary,
                      fontSize: 21,
                      fontWeight: FontWeight.w800,
                    ),
                  ),

                  const SizedBox(height: 5),

                  const Text(
                    "Choose a mode and let EchoAgent "
                    "handle the message.",
                    style: TextStyle(
                      color: Color(0xFFCBD5E1),
                      fontSize: 12.5,
                      height: 1.4,
                    ),
                  ),
                ],
              ),
            ),

            const SizedBox(width: 15),

            Container(
              width: 58,
              height: 58,

              decoration: BoxDecoration(
                color: Colors.white.withValues(alpha: 0.10),
                shape: BoxShape.circle,

                border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
              ),

              child: const Icon(
                Icons.mic_none_rounded,
                color: Colors.white,
                size: 28,
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // CALL AGENT CARD
  // ==========================================================

  Widget _buildCallAgentCard(BuildContext context) {
    return GestureDetector(
      onTap: () {
        Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const CallSetupScreen()),
        );
      },
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(18),

        decoration: BoxDecoration(
          color: surface,
          borderRadius: BorderRadius.circular(22),

          border: Border.all(
            color: const Color(0xFF06B6D4).withValues(alpha: 0.18),
          ),

          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.18),
              blurRadius: 15,
              offset: const Offset(0, 7),
            ),
          ],
        ),

        child: Row(
          children: [
            Container(
              width: 52,
              height: 52,

              decoration: BoxDecoration(
                color: const Color(0xFF06B6D4).withValues(alpha: 0.12),

                borderRadius: BorderRadius.circular(15),
              ),

              child: const Center(
                child: Icon(
                  Icons.phone_in_talk_rounded,
                  color: Color(0xFF67E8F9),
                  size: 25,
                ),
              ),
            ),

            const SizedBox(width: 14),

            const Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    "Phone & Calls",
                    style: TextStyle(
                      color: textPrimary,
                      fontSize: 17,
                      fontWeight: FontWeight.w700,
                    ),
                  ),

                  SizedBox(height: 4),

                  Text(
                    "Phone app setup and call log",
                    style: TextStyle(color: textSecondary, fontSize: 12),
                  ),
                ],
              ),
            ),

            const Icon(
              Icons.arrow_forward_ios_rounded,
              color: Color(0xFF67E8F9),
              size: 17,
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // DIALER ENTRY
  // ==========================================================

  Widget _buildDialerButton(BuildContext context) {
    return SizedBox(
      width: double.infinity,
      child: OutlinedButton.icon(
        key: const Key('openDialerButton'),
        onPressed: () {
          Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const DialerScreen()),
          );
        },
        icon: const Icon(Icons.dialpad_rounded, size: 20),
        label: const Text("Open dialer"),
        style: OutlinedButton.styleFrom(
          foregroundColor: const Color(0xFF67E8F9),
          side: BorderSide(
            color: const Color(0xFF06B6D4).withValues(alpha: 0.35),
          ),
          padding: const EdgeInsets.symmetric(vertical: 14),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
          ),
        ),
      ),
    );
  }

  // ==========================================================
  // MODE CARD
  // ==========================================================

  Widget _buildModeCard({
    required BuildContext context,
    required IconData icon,
    required String emoji,
    required String title,
    required String subtitle,
    required Color accent,
    required Widget screen,
  }) {
    return GestureDetector(
      onTap: () {
        Navigator.push(context, MaterialPageRoute(builder: (_) => screen));
      },

      child: Container(
        height: 165,
        padding: const EdgeInsets.all(16),

        decoration: BoxDecoration(
          color: surface,
          borderRadius: BorderRadius.circular(22),

          border: Border.all(color: Colors.white.withValues(alpha: 0.055)),

          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.20),
              blurRadius: 15,
              offset: const Offset(0, 7),
            ),
          ],
        ),

        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,

          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,

              children: [
                Container(
                  width: 43,
                  height: 43,

                  decoration: BoxDecoration(
                    color: accent.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(13),
                  ),

                  child: Center(
                    child: Text(emoji, style: const TextStyle(fontSize: 21)),
                  ),
                ),

                Icon(
                  Icons.arrow_outward_rounded,
                  color: accent.withValues(alpha: 0.65),
                  size: 19,
                ),
              ],
            ),

            const Spacer(),

            Text(
              title,
              style: const TextStyle(
                color: textPrimary,
                fontSize: 17,
                fontWeight: FontWeight.w700,
              ),
            ),

            const SizedBox(height: 4),

            Text(
              subtitle,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(color: textSecondary, fontSize: 11.5),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // WIDE BROADCAST CARD
  // ==========================================================

  Widget _buildWideModeCard({
    required BuildContext context,
    required String emoji,
    required String title,
    required String subtitle,
    required Color accent,
    required Widget screen,
  }) {
    return GestureDetector(
      onTap: () {
        Navigator.push(context, MaterialPageRoute(builder: (_) => screen));
      },

      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(18),

        decoration: BoxDecoration(
          color: surface,
          borderRadius: BorderRadius.circular(22),

          border: Border.all(color: accent.withValues(alpha: 0.16)),
        ),

        child: Row(
          children: [
            Container(
              width: 50,
              height: 50,

              decoration: BoxDecoration(
                color: accent.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(15),
              ),

              child: Center(
                child: Text(emoji, style: const TextStyle(fontSize: 23)),
              ),
            ),

            const SizedBox(width: 14),

            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,

                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      color: textPrimary,
                      fontSize: 17,
                      fontWeight: FontWeight.w700,
                    ),
                  ),

                  const SizedBox(height: 4),

                  Text(
                    subtitle,
                    style: const TextStyle(color: textSecondary, fontSize: 12),
                  ),
                ],
              ),
            ),

            Icon(
              Icons.arrow_forward_ios_rounded,
              color: accent.withValues(alpha: 0.7),
              size: 17,
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // MEMORY CARD
  // ==========================================================

  Widget _buildMemoryCard(BuildContext context) {
    return GestureDetector(
      onTap: () {
        Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const MemoryScreen()),
        );
      },

      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(18),

        decoration: BoxDecoration(
          color: surface,
          borderRadius: BorderRadius.circular(22),

          border: Border.all(color: Colors.white.withValues(alpha: 0.055)),
        ),

        child: Row(
          children: [
            Container(
              width: 48,
              height: 48,

              decoration: BoxDecoration(
                color: const Color(0xFF14B8A6).withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(14),
              ),

              child: const Center(
                child: Text("🧠", style: TextStyle(fontSize: 23)),
              ),
            ),

            const SizedBox(width: 14),

            const Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,

                children: [
                  Text(
                    "Contact Memory",
                    style: TextStyle(
                      color: textPrimary,
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                    ),
                  ),

                  SizedBox(height: 4),

                  Text(
                    "Help EchoAgent communicate "
                    "more personally",
                    style: TextStyle(color: textSecondary, fontSize: 12),
                  ),
                ],
              ),
            ),

            const Icon(
              Icons.arrow_forward_ios_rounded,
              color: textSecondary,
              size: 16,
            ),
          ],
        ),
      ),
    );
  }
}
