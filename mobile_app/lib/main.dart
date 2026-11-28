import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'providers/chat_provider.dart';
import 'screens/splash_screen.dart';
import 'services/notification_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  startEchoAgent();
}

/// Starts the app immediately. Notification setup runs in the background so a
/// slow or failing plugin can never block or abort launch.
void startEchoAgent({Future<void> Function()? initializeNotifications}) {
  runApp(
    ChangeNotifierProvider(
      create: (_) => ChatProvider(),
      child: const EchoAgentApp(),
    ),
  );

  unawaited(
    _initializeNotificationsSafely(
      initializeNotifications ?? NotificationService.instance.initialize,
    ),
  );
}

Future<void> _initializeNotificationsSafely(
  Future<void> Function() initialize,
) async {
  try {
    await initialize();
  } catch (error) {
    // Only the error type is logged; messages may contain personal data.
    // Initialization is retried when the user schedules a reminder.
    debugPrint('Notification initialization failed: ${error.runtimeType}');
  }
}

class EchoAgentApp extends StatelessWidget {
  const EchoAgentApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: "EchoAgent",
      theme: ThemeData.dark(useMaterial3: true),
      home: const SplashScreen(),
    );
  }
}
