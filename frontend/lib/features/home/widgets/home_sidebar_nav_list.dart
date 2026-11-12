import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../auth/models/user_model.dart';
import 'sidebar/sidebar_auxiliary_tools.dart';
import 'sidebar/sidebar_dashboard_reports.dart';
import 'sidebar/sidebar_lifecycle_phases.dart';
import 'sidebar/sidebar_master_data.dart';
import 'sidebar/sidebar_shipment_file.dart';
import 'sidebar/sidebar_soon.dart';

/// Main navigation list orchestrator for the home sidebar.
///
/// Organized according to the Canonical Enterprise Architecture:
/// - [SidebarMasterDataSection]: Master Data & Tables.
/// - [SidebarShipmentFileSection]: Shipment Management & Files.
/// - [SidebarLifecyclePhases]: The 9 Chronological Lifecycle Phases.
/// - [SidebarInquiriesSection]: Inquiries & Calculators.
/// - [SidebarDashboardReportsSection]: System Governance, Observability & Custom Reports.
class HomeSidebarNavList extends ConsumerWidget {
  final String searchQuery;
  final int selectedIndex;
  final UserModel? user;

  const HomeSidebarNavList({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
    required this.user,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return ListView(
      padding: const EdgeInsetsDirectional.symmetric(vertical: 2),
      children: [
        SidebarMasterDataSection(
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarShipmentFileSection(
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarLifecyclePhases(
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarInquiriesSection(
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarDashboardReportsSection(
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
          user: user,
        ),
        SidebarSoonSection(
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
      ],
    );
  }
}
