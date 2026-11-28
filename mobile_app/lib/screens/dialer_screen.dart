import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/call_event_service.dart';
import 'call_setup_screen.dart';

class DialerScreen extends StatefulWidget {
  const DialerScreen({super.key, this.initialNumber, this.channel});

  /// Number to prefill (e.g. from a tel: link). The call is never auto-dialed.
  final String? initialNumber;

  /// Overrides the platform channel (used in tests).
  final MethodChannel? channel;

  /// User-facing text for each `placeCall` PlatformException code.
  static String messageForCode(String code) {
    switch (code) {
      case 'invalid_number':
        return 'That number is not valid. Check it and try again.';
      case 'permission_denied':
        return 'Phone permission was denied. Allow the Phone permission in '
            'system settings to place calls.';
      case 'not_default_dialer':
        return 'EchoAgent must be your default phone app to place calls.';
      case 'place_call_failed':
        return 'The call could not be placed. Please try again.';
      default:
        return 'Something went wrong while placing the call.';
    }
  }

  @override
  State<DialerScreen> createState() => _DialerScreenState();
}

class _DialerScreenState extends State<DialerScreen> {
  static const int _maxDigits = 32;
  static const _keys = [
    ['1', '2', '3'],
    ['4', '5', '6'],
    ['7', '8', '9'],
    ['*', '0', '#'],
  ];

  late String _number;
  bool _calling = false;
  String? _error;
  bool _needsSetup = false;

  MethodChannel get _channel => widget.channel ?? defaultCallChannel;

  @override
  void initState() {
    super.initState();
    _number = sanitizePhoneNumber(widget.initialNumber) ?? '';
  }

  void _append(String digit) {
    if (_number.length >= _maxDigits) {
      // Tell the user why further digits are ignored instead of failing
      // silently.
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Maximum number length is $_maxDigits digits.')),
      );
      return;
    }
    setState(() {
      _number += digit;
      _error = null;
      _needsSetup = false;
    });
  }

  void _backspace() {
    if (_number.isEmpty) return;
    setState(() {
      _number = _number.substring(0, _number.length - 1);
      _error = null;
      _needsSetup = false;
    });
  }

  Future<void> _call() async {
    if (_number.isEmpty || _calling) return;
    setState(() {
      _calling = true;
      _error = null;
      _needsSetup = false;
    });
    try {
      await _channel.invokeMethod<bool>('placeCall', {'number': _number});
      if (!mounted) return;
      setState(() => _calling = false);
    } on PlatformException catch (error) {
      if (!mounted) return;
      setState(() {
        _calling = false;
        _error = DialerScreen.messageForCode(error.code);
        _needsSetup = error.code == 'not_default_dialer';
      });
    } on MissingPluginException {
      if (!mounted) return;
      setState(() {
        _calling = false;
        _error = 'Calling is not available on this device.';
      });
    }
  }

  void _openSetup() {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => CallSetupScreen(channel: _channel)),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF080B12),
      appBar: AppBar(
        backgroundColor: const Color(0xFF080B12),
        foregroundColor: Colors.white,
        title: const Text('Dialer'),
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 8, 24, 16),
          child: Column(
            children: [
              SizedBox(
                height: 56,
                child: Row(
                  children: [
                    Expanded(
                      child: FittedBox(
                        fit: BoxFit.scaleDown,
                        child: Text(
                          _number.isEmpty ? 'Enter a number' : _number,
                          key: const Key('dialerNumberDisplay'),
                          style: TextStyle(
                            color: _number.isEmpty
                                ? const Color(0xFF64748B)
                                : const Color(0xFFF8FAFC),
                            fontSize: 32,
                            fontWeight: FontWeight.w600,
                            letterSpacing: 1.5,
                          ),
                        ),
                      ),
                    ),
                    GestureDetector(
                      onLongPress: () => setState(() {
                        _number = '';
                        _error = null;
                        _needsSetup = false;
                      }),
                      child: IconButton(
                        key: const Key('dialerBackspace'),
                        tooltip: 'Delete digit (hold to clear everything)',
                        onPressed: _number.isEmpty ? null : _backspace,
                        icon: const Icon(Icons.backspace_outlined),
                        color: const Color(0xFF94A3B8),
                      ),
                    ),
                  ],
                ),
              ),
              if (_error != null) ...[
                Text(
                  _error!,
                  key: const Key('dialerError'),
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: Colors.redAccent),
                ),
                if (_needsSetup)
                  TextButton(
                    key: const Key('dialerSetupButton'),
                    onPressed: _openSetup,
                    child: const Text('Set up EchoAgent as phone app'),
                  ),
              ],
              Expanded(
                child: Column(
                  children: [
                    for (final row in _keys)
                      Expanded(
                        child: Row(
                          children: [for (final key in row) _buildKey(key)],
                        ),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              SizedBox(
                width: 72,
                height: 72,
                child: FloatingActionButton(
                  key: const Key('dialerCallButton'),
                  heroTag: 'dialerCall',
                  onPressed: _number.isEmpty || _calling ? null : _call,
                  backgroundColor: _number.isEmpty
                      ? const Color(0xFF1E293B)
                      : const Color(0xFF22C55E),
                  foregroundColor: Colors.white,
                  tooltip: 'Call',
                  shape: const CircleBorder(),
                  child: _calling
                      ? const SizedBox(
                          width: 24,
                          height: 24,
                          child: CircularProgressIndicator(
                            strokeWidth: 2.5,
                            color: Colors.white,
                          ),
                        )
                      : const Icon(Icons.call_rounded, size: 30),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildKey(String label) {
    return Expanded(
      child: Center(
        child: InkResponse(
          key: Key('dialKey-$label'),
          onTap: () => _append(label),
          radius: 36,
          child: Container(
            width: 64,
            height: 64,
            alignment: Alignment.center,
            decoration: const BoxDecoration(
              color: Color(0xFF111722),
              shape: BoxShape.circle,
            ),
            child: Text(
              label,
              style: const TextStyle(
                color: Color(0xFFF8FAFC),
                fontSize: 26,
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
        ),
      ),
    );
  }
}
