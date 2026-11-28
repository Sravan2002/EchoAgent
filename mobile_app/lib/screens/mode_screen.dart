import 'package:flutter/material.dart';
import 'contact_picker_screen.dart';

class ModeScreen extends StatelessWidget {
  static const Color background = Color(0xFF080B12);

  static const Color surface = Color(0xFF111722);

  static const Color textSecondary = Color(0xFF94A3B8);
  final String emoji;
  final String title;
  final String subtitle;
  final String explanation;
  final String example;
  final Color color;
  final String mode;
  final String recipientTitle;
  final String recipientSubtitle;

  const ModeScreen({
    super.key,
    required this.emoji,
    required this.title,
    required this.subtitle,
    required this.explanation,
    required this.example,
    required this.color,
    required this.mode,
    required this.recipientTitle,
    required this.recipientSubtitle,
  });

  List<_AudienceOption> get _audienceOptions {
    if (mode.toLowerCase() == 'broadcast') {
      return const [
        _AudienceOption(
          title: 'Personal',
          description: 'Family and personal contacts',
          icon: Icons.favorite_rounded,
          color: Color(0xFFEC4899),
        ),
        _AudienceOption(
          title: 'Friends',
          description: 'Friends and close contacts',
          icon: Icons.people_alt_rounded,
          color: Color(0xFFF59E0B),
        ),
        _AudienceOption(
          title: 'Professional',
          description: 'Work and professional contacts',
          icon: Icons.business_center_rounded,
          color: Color(0xFF3B82F6),
        ),
        _AudienceOption(
          title: 'Custom',
          description: 'Choose exactly who receives it',
          icon: Icons.tune_rounded,
          color: Color(0xFFA855F7),
        ),
      ];
    }

    return const [
      _AudienceOption(
        title: 'Family',
        description: 'People closest to you',
        icon: Icons.family_restroom_rounded,
        color: Color(0xFF22C55E),
      ),
      _AudienceOption(
        title: 'Friends',
        description: 'Friends and close contacts',
        icon: Icons.people_alt_rounded,
        color: Color(0xFFF59E0B),
      ),
      _AudienceOption(
        title: 'Office',
        description: 'Work and professional contacts',
        icon: Icons.business_center_rounded,
        color: Color(0xFF3B82F6),
      ),
      _AudienceOption(
        title: 'Custom',
        description: 'Choose exactly who receives it',
        icon: Icons.tune_rounded,
        color: Color(0xFFA855F7),
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,

      appBar: AppBar(
        backgroundColor: background,
        foregroundColor: Colors.white,
        elevation: 0,
        title: Row(
          children: [
            Text(emoji, style: const TextStyle(fontSize: 21)),
            const SizedBox(width: 9),
            Text(title),
          ],
        ),
      ),

      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 30),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _hero(),

              const SizedBox(height: 18),

              _infoCard(),

              const SizedBox(height: 18),

              _exampleCard(),

              const SizedBox(height: 30),

              Text(
                recipientTitle,
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 21,
                  fontWeight: FontWeight.w800,
                ),
              ),

              const SizedBox(height: 6),

              Text(
                recipientSubtitle,
                style: const TextStyle(
                  color: textSecondary,
                  fontSize: 13,
                  height: 1.4,
                ),
              ),

              const SizedBox(height: 18),

              for (final option in _audienceOptions) _audience(context, option),
            ],
          ),
        ),
      ),
    );
  }

  // ==========================================================
  // HERO
  // ==========================================================

  Widget _hero() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(26),

        gradient: LinearGradient(
          colors: [color.withValues(alpha: 0.20), surface],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),

        border: Border.all(color: color.withValues(alpha: 0.22)),
      ),

      child: Row(
        children: [
          Container(
            width: 58,
            height: 58,
            decoration: BoxDecoration(
              color: color.withValues(alpha: 0.13),
              borderRadius: BorderRadius.circular(18),
            ),

            child: Center(
              child: Text(emoji, style: const TextStyle(fontSize: 27)),
            ),
          ),

          const SizedBox(width: 15),

          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 25,
                    fontWeight: FontWeight.w800,
                  ),
                ),

                const SizedBox(height: 5),

                Text(
                  subtitle,
                  style: const TextStyle(
                    color: textSecondary,
                    fontSize: 13,
                    height: 1.35,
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
  // INFO CARD
  // ==========================================================

  Widget _infoCard() {
    return _sectionCard(
      label: 'WHEN TO USE IT',
      icon: Icons.lightbulb_outline_rounded,
      child: Text(
        explanation,
        style: const TextStyle(
          color: Color(0xFFCBD5E1),
          fontSize: 13,
          height: 1.55,
        ),
      ),
    );
  }

  // ==========================================================
  // EXAMPLE CARD
  // ==========================================================

  Widget _exampleCard() {
    return _sectionCard(
      label: 'EXAMPLE',
      icon: Icons.chat_bubble_outline_rounded,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            Icons.format_quote_rounded,
            color: color.withValues(alpha: 0.70),
            size: 22,
          ),

          const SizedBox(width: 8),

          Expanded(
            child: Text(
              example,
              style: const TextStyle(
                color: Color(0xFFE2E8F0),
                fontSize: 14,
                height: 1.55,
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // SECTION CARD
  // ==========================================================

  Widget _sectionCard({
    required String label,
    required IconData icon,
    required Widget child,
  }) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(17),

      decoration: BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(20),

        border: Border.all(color: Colors.white.withValues(alpha: 0.055)),
      ),

      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: color, size: 17),

              const SizedBox(width: 7),

              Text(
                label,
                style: TextStyle(
                  color: color,
                  fontSize: 10,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 1,
                ),
              ),
            ],
          ),

          const SizedBox(height: 11),

          child,
        ],
      ),
    );
  }

  // ==========================================================
  // AUDIENCE
  // ==========================================================

  Widget _audience(BuildContext context, _AudienceOption option) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 11),

      child: Material(
        color: surface,
        borderRadius: BorderRadius.circular(19),

        child: InkWell(
          borderRadius: BorderRadius.circular(19),

          onTap: () {
            Navigator.push(
              context,
              MaterialPageRoute(
                builder: (_) =>
                    ContactPickerScreen(audience: option.title, mode: mode),
              ),
            );
          },

          child: Container(
            padding: const EdgeInsets.all(14),

            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(19),

              border: Border.all(color: option.color.withValues(alpha: 0.15)),
            ),

            child: Row(
              children: [
                Container(
                  width: 46,
                  height: 46,

                  decoration: BoxDecoration(
                    color: option.color.withValues(alpha: 0.11),
                    borderRadius: BorderRadius.circular(14),
                  ),

                  child: Icon(option.icon, color: option.color, size: 22),
                ),

                const SizedBox(width: 13),

                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        option.title,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                        ),
                      ),

                      const SizedBox(height: 3),

                      Text(
                        option.description,
                        style: const TextStyle(
                          color: textSecondary,
                          fontSize: 11.5,
                        ),
                      ),
                    ],
                  ),
                ),

                Icon(
                  Icons.arrow_forward_ios_rounded,
                  color: option.color.withValues(alpha: 0.65),
                  size: 15,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _AudienceOption {
  final String title;
  final String description;
  final IconData icon;
  final Color color;

  const _AudienceOption({
    required this.title,
    required this.description,
    required this.icon,
    required this.color,
  });
}
