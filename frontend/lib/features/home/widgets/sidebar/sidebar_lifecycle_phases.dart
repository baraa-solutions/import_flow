import 'package:flutter/material.dart';

import 'sidebar_phases_early.dart';
import 'sidebar_phases_execution.dart';

/// Renders the 9 Canonical Master Lifecycle Phase Hubs (Phases 1 through 9).
/// Decomposed into [SidebarPhasesEarly] (1-4) and [SidebarPhasesExecution] (5-9)
/// to strictly adhere to Rule 1 (< 400 lines per file).
class SidebarLifecyclePhases extends StatelessWidget {
  final String searchQuery;
  final int selectedIndex;

  const SidebarLifecyclePhases({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        SidebarPhasesEarly(
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarPhasesExecution(
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
      ],
    );
  }
}
