import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'dashboard_screen.dart';
import 'dialer_screen.dart';
import 'history_screen.dart';
import '../services/call_event_service.dart';
import '../services/call_history_service.dart';

class MainShell extends StatefulWidget {
  const MainShell({super.key, this.historyService, this.callChannel});

  final CallHistoryService? historyService;

  /// Overrides the native call channel (used by tests).
  final MethodChannel? callChannel;

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> with WidgetsBindingObserver {
  int _selectedIndex = 0;
  bool _historyInitialized = false;
  late final CallHistoryService _historyService;
  late final CallEventService _callEvents;
  Route<void>? _dialerRoute;

  static const _backgroundColor = Color(0xFF080B12);
  static const _surfaceColor = Color(0xFF111722);
  static const _selectedColor = Color(0xFF818CF8);
  static const _unselectedColor = Color(0xFF94A3B8);

  @override
  void initState() {
    super.initState();
    _historyService = widget.historyService ?? CallHistoryService();
    _callEvents = CallEventService(
      historyService: _historyService,
      channel: widget.callChannel,
    );
    WidgetsBinding.instance.addObserver(this);
    _syncNativeCalls(start: true);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _callEvents.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _syncNativeCalls();
    }
  }

  Future<void> _syncNativeCalls({bool start = false}) async {
    if (start) {
      await _callEvents.start();
    } else {
      await _callEvents.drain();
    }
    final number = await _callEvents.consumePendingDialNumber();
    if (number != null && mounted) _openDialer(number);
  }

  void _openDialer(String number) {
    final navigator = Navigator.of(context);
    final previous = _dialerRoute;
    if (previous != null && previous.isActive) navigator.removeRoute(previous);
    final route = MaterialPageRoute<void>(
      builder: (_) =>
          DialerScreen(initialNumber: number, channel: widget.callChannel),
    );
    _dialerRoute = route;
    navigator.push(route);
  }

  @override
  Widget build(BuildContext context) {
    final screens = <Widget>[
      const DashboardScreen(),
      if (_historyInitialized)
        HistoryScreen(
          historyService: _historyService,
          refresh: _callEvents.historyRevision,
        ),
    ];

    return Scaffold(
      backgroundColor: _backgroundColor,
      body: IndexedStack(index: _selectedIndex, children: screens),
      bottomNavigationBar: Container(
        decoration: const BoxDecoration(
          color: _surfaceColor,
          border: Border(top: BorderSide(color: Color(0xFF1E293B))),
        ),
        child: SafeArea(
          top: false,
          child: BottomNavigationBar(
            currentIndex: _selectedIndex,
            onTap: (index) => setState(() {
              _selectedIndex = index;
              if (index == 1) {
                _historyInitialized = true;
              }
            }),
            type: BottomNavigationBarType.fixed,
            showUnselectedLabels: true,
            backgroundColor: _surfaceColor,
            elevation: 0,
            selectedItemColor: _selectedColor,
            unselectedItemColor: _unselectedColor,
            selectedLabelStyle: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
            ),
            unselectedLabelStyle: const TextStyle(fontSize: 12),
            items: const [
              BottomNavigationBarItem(
                icon: Icon(Icons.home_rounded),
                label: 'Home',
              ),
              BottomNavigationBarItem(
                icon: Icon(Icons.history_rounded),
                label: 'History',
              ),
            ],
          ),
        ),
      ),
    );
  }
}
