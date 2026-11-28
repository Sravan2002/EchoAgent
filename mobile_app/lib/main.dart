import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'providers/chat_provider.dart';
import 'screens/splash_screen.dart';
import 'services/notification_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Initialize EchoAgent notifications
  await NotificationService.instance.initialize();

  runApp(
    ChangeNotifierProvider(
      create: (_) => ChatProvider(),
      child: const EchoAgentApp(),
    ),
  );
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
