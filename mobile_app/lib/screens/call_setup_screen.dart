import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/call_event_service.dart';

class CallSetupScreen extends StatefulWidget {
  const CallSetupScreen({super.key, this.channel});

  /// Overrides the platform channel (used in tests).
  final MethodChannel? channel;

  @override
  State<CallSetupScreen> createState() => _CallSetupScreenState();
}

class _CallSetupScreenState extends State<CallSetupScreen> {
  MethodChannel get _channel => widget.channel ?? defaultCallChannel;

  bool _isDefaultDialer = false;
  bool _loading = true;
  String? _errorMessage;

  static const _unsupportedMessage =
      'Calling is not supported on this device or platform.';

  @override
  void initState() {
    super.initState();
    _checkDefaultDialer();
  }

  Future<void> _checkDefaultDialer() async {
    try {
      final result = await _channel.invokeMethod<bool>('isDefaultDialer');

      if (!mounted) return;

      setState(() {
        _isDefaultDialer = result ?? false;
        _loading = false;
        _errorMessage = null;
      });
    } on MissingPluginException {
      if (!mounted) return;

      setState(() {
        _loading = false;
        _errorMessage = _unsupportedMessage;
      });
    } catch (_) {
      if (!mounted) return;

      setState(() {
        _loading = false;
        _errorMessage = "Unable to check dialer status. Please try again.";
      });
    }
  }

  Future<void> _requestDefaultDialer() async {
    setState(() {
      _loading = true;
      _errorMessage = null;
    });

    try {
      final result = await _channel.invokeMethod<bool>('requestDefaultDialer');

      if (!mounted) return;

      setState(() {
        _isDefaultDialer = result ?? false;
        _loading = false;
      });
    } on MissingPluginException {
      if (!mounted) return;

      setState(() {
        _loading = false;
        _errorMessage = _unsupportedMessage;
      });
    } catch (_) {
      if (!mounted) return;

      setState(() {
        _loading = false;
        _errorMessage =
            "Could not set EchoAgent as the phone app. Please try again.";
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF0B0F14),

      appBar: AppBar(
        backgroundColor: const Color(0xFF0B0F14),
        foregroundColor: Colors.white,
        title: const Text('EchoAgent Call Setup'),
      ),

      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),

          child: _loading
              ? const CircularProgressIndicator()
              : Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Icon(
                      Icons.phone_in_talk_rounded,
                      size: 72,
                      color: Colors.white70,
                    ),

                    const SizedBox(height: 24),

                    Text(
                      _isDefaultDialer
                          ? 'EchoAgent is the default phone app'
                          : 'EchoAgent is not the default phone app',
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 20,
                        fontWeight: FontWeight.w700,
                      ),
                    ),

                    const SizedBox(height: 16),

                    const Text(
                      'Making EchoAgent your phone app lets you place calls '
                      'from its dialer and keeps a call log (number, time, '
                      'duration) on this device.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Colors.white54, fontSize: 14),
                    ),

                    const SizedBox(height: 12),

                    const Text(
                      'Not available yet: AI call answering and call '
                      'transcription. Call audio is not recorded or '
                      'transcribed.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Colors.white38, fontSize: 12.5),
                    ),

                    const SizedBox(height: 32),

                    if (_errorMessage != null) ...[
                      Text(
                        _errorMessage!,
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: Colors.redAccent),
                      ),
                      const SizedBox(height: 16),
                    ],

                    if (!_isDefaultDialer)
                      SizedBox(
                        width: double.infinity,
                        height: 54,
                        child: ElevatedButton(
                          onPressed: _loading ? null : _requestDefaultDialer,
                          child: const Text(
                            'Set EchoAgent as Phone App',
                            style: TextStyle(fontWeight: FontWeight.w700),
                          ),
                        ),
                      ),
                  ],
                ),
        ),
      ),
    );
  }
}
