import 'package:flutter/material.dart';

import 'dashboard_screen.dart';
import 'history_screen.dart';
import '../services/call_history_service.dart';

class MainShell extends StatefulWidget {
  const MainShell({super.key, this.historyService});

  final CallHistoryService? historyService;

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int _selectedIndex = 0;
  bool _historyInitialized = false;

  static const _backgroundColor = Color(0xFF080B12);
  static const _surfaceColor = Color(0xFF111722);
  static const _selectedColor = Color(0xFF818CF8);
  static const _unselectedColor = Color(0xFF94A3B8);

  @override
  Widget build(BuildContext context) {
    final screens = <Widget>[
      const DashboardScreen(),
      if (_historyInitialized)
        HistoryScreen(historyService: widget.historyService),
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
