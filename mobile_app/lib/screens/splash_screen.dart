import 'dart:async';

import 'package:flutter/material.dart';

import 'main_shell.dart';

class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});

  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen>
    with TickerProviderStateMixin {
  late AnimationController _logoController;
  late AnimationController _textController;
  late AnimationController _subtitleController;

  late Animation<double> _logoScale;
  late Animation<double> _logoFade;
  late Animation<double> _textFade;
  late Animation<Offset> _textSlide;
  late Animation<double> _subtitleFade;
  late Animation<Offset> _subtitleSlide;

  @override
  void initState() {
    super.initState();

    // ======================================================
    // LOGO ANIMATION
    // ======================================================

    _logoController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    );

    _logoScale = CurvedAnimation(
      parent: _logoController,
      curve: Curves.easeOutBack,
    );

    _logoFade = CurvedAnimation(parent: _logoController, curve: Curves.easeOut);

    // ======================================================
    // TITLE ANIMATION
    // ======================================================

    _textController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 700),
    );

    _textFade = CurvedAnimation(parent: _textController, curve: Curves.easeOut);

    _textSlide = Tween<Offset>(begin: const Offset(0, 0.25), end: Offset.zero)
        .animate(
          CurvedAnimation(parent: _textController, curve: Curves.easeOutCubic),
        );

    // ======================================================
    // SUBTITLE ANIMATION
    // ======================================================

    _subtitleController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 700),
    );

    _subtitleFade = CurvedAnimation(
      parent: _subtitleController,
      curve: Curves.easeOut,
    );

    _subtitleSlide =
        Tween<Offset>(begin: const Offset(0, 0.20), end: Offset.zero).animate(
          CurvedAnimation(
            parent: _subtitleController,
            curve: Curves.easeOutCubic,
          ),
        );

    // ======================================================
    // START ANIMATIONS
    // ======================================================

    _startAnimations();

    // ======================================================
    // MOVE TO MAIN SHELL
    //
    // The full animation sequence completes by roughly 1.6 s, so the
    // shell opens shortly after instead of holding the user on the
    // splash for an artificially long fixed delay.
    // ======================================================

    Timer(const Duration(milliseconds: 1900), _openMainShell);
  }

  Future<void> _startAnimations() async {
    await Future.delayed(const Duration(milliseconds: 150));

    if (!mounted) return;

    _logoController.forward();

    await Future.delayed(const Duration(milliseconds: 450));

    if (!mounted) return;

    _textController.forward();

    await Future.delayed(const Duration(milliseconds: 250));

    if (!mounted) return;

    _subtitleController.forward();
  }

  void _openMainShell() {
    if (!mounted) return;

    Navigator.pushReplacement(
      context,
      PageRouteBuilder(
        transitionDuration: const Duration(milliseconds: 600),
        pageBuilder: (_, animation, secondaryAnimation) => const MainShell(),
        transitionsBuilder: (_, animation, secondaryAnimation, child) {
          return FadeTransition(
            opacity: CurvedAnimation(parent: animation, curve: Curves.easeOut),
            child: child,
          );
        },
      ),
    );
  }

  @override
  void dispose() {
    _logoController.dispose();
    _textController.dispose();
    _subtitleController.dispose();

    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF080B12),

      body: Stack(
        children: [
          // ==================================================
          // BACKGROUND GLOW
          // ==================================================
          Positioned(
            top: -120,
            right: -100,
            child: Container(
              width: 300,
              height: 300,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: const Color(0xFF6366F1).withValues(alpha: 0.10),
              ),
            ),
          ),

          Positioned(
            bottom: -150,
            left: -100,
            child: Container(
              width: 320,
              height: 320,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: const Color(0xFF8B5CF6).withValues(alpha: 0.08),
              ),
            ),
          ),

          // ==================================================
          // MAIN CONTENT
          // ==================================================
          Center(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 30),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  // ==================================================
                  // LOGO
                  // ==================================================
                  FadeTransition(
                    opacity: _logoFade,
                    child: ScaleTransition(
                      scale: _logoScale,
                      child: Container(
                        width: 105,
                        height: 105,
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(30),
                          gradient: const LinearGradient(
                            colors: [Color(0xFF6366F1), Color(0xFF8B5CF6)],
                            begin: Alignment.topLeft,
                            end: Alignment.bottomRight,
                          ),
                          boxShadow: [
                            BoxShadow(
                              color: const Color(
                                0xFF6366F1,
                              ).withValues(alpha: 0.30),
                              blurRadius: 35,
                              spreadRadius: 3,
                            ),
                          ],
                        ),
                        child: const Center(
                          child: Text("🤖", style: TextStyle(fontSize: 50)),
                        ),
                      ),
                    ),
                  ),

                  const SizedBox(height: 32),

                  // ==================================================
                  // TITLE
                  // ==================================================
                  SlideTransition(
                    position: _textSlide,
                    child: FadeTransition(
                      opacity: _textFade,
                      child: const Text(
                        "EchoAgent",
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          color: Color(0xFFF8FAFC),
                          fontSize: 38,
                          fontWeight: FontWeight.w800,
                          letterSpacing: -1.2,
                        ),
                      ),
                    ),
                  ),

                  const SizedBox(height: 10),

                  // ==================================================
                  // SUBTITLE
                  // ==================================================
                  SlideTransition(
                    position: _subtitleSlide,
                    child: FadeTransition(
                      opacity: _subtitleFade,
                      child: const Column(
                        children: [
                          Text(
                            "Your personal AI",
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              color: Color(0xFFCBD5E1),
                              fontSize: 17,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                          Text(
                            "communication assistant",
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              color: Color(0xFFCBD5E1),
                              fontSize: 17,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),

                  const SizedBox(height: 28),

                  // ==================================================
                  // TAGLINE
                  // ==================================================
                  FadeTransition(
                    opacity: _subtitleFade,
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 18,
                        vertical: 10,
                      ),
                      decoration: BoxDecoration(
                        color: const Color(0xFF6366F1).withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(30),
                        border: Border.all(
                          color: const Color(
                            0xFF6366F1,
                          ).withValues(alpha: 0.15),
                        ),
                      ),
                      child: const Text(
                        "Communicate once. Reach naturally.",
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          color: Color(0xFFA5B4FC),
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),

          // ==================================================
          // BOTTOM LOADING INDICATOR
          // ==================================================
          Positioned(
            left: 0,
            right: 0,
            bottom: 45,
            child: FadeTransition(
              opacity: _subtitleFade,
              child: Column(
                children: [
                  SizedBox(
                    width: 22,
                    height: 22,
                    child: CircularProgressIndicator(
                      strokeWidth: 2,
                      valueColor: AlwaysStoppedAnimation(
                        const Color(0xFF6366F1).withValues(alpha: 0.8),
                      ),
                    ),
                  ),

                  const SizedBox(height: 12),

                  const Text(
                    "Preparing EchoAgent...",
                    style: TextStyle(color: Color(0xFF64748B), fontSize: 11),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
