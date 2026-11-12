import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import 'sidebar_nav_widgets.dart';

/// Pre-Shipment Lifecycle Phase Hubs (Phases 1 through 4).
class SidebarPhasesEarly extends StatelessWidget {
  final String searchQuery;
  final int selectedIndex;

  const SidebarPhasesEarly({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        // ── Phase 1: Pre-Shipment Planning & Studies ──
        SidebarHubTile(
          icon: Icons.analytics_outlined,
          titleEn: '1. Pre-Shipment Planning & Studies',
          titleAr: 'المرحلة 1: التخطيط ودراسة الشحن',
          color: AppTheme.orange,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.analytics_outlined,
              titleEn: 'Freight Studies & Saved Log',
              titleAr: 'دراسة النولون والجدول الزمني والسجلات المحفوظة',
              index: 4,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.gavel_outlined,
              titleEn: 'Customs Studies & Clearance RFQ',
              titleAr: 'الدراسات الجمركية وعروض التخليص ومراجعة الضرائب',
              index: 6,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.verified_outlined,
              titleEn: 'Import Regulatory Requirements',
              titleAr: 'متطلبات واشتراطات الاستيراد للشحنة',
              index: 43,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.shield_outlined,
              titleEn: 'Cargo Insurance Policies & Declarations',
              titleAr: 'شهادات ووثائق التأمين على البضائع',
              index: 65,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.rate_review_outlined,
              titleEn: 'Pre-Shipment Inspection & Vendor Rating',
              titleAr: 'فحص ما قبل الشحن وتقييم أداء الموردين',
              index: 87,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),

        // ── Phase 2: Commercial & Budget Lock ──
        SidebarHubTile(
          icon: Icons.account_balance_wallet_outlined,
          titleEn: '2. Commercial & Budget Lock',
          titleAr: 'المرحلة 2: الحجز المالي والتعاقد',
          color: AppTheme.cobalt,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.account_balance_wallet_outlined,
              titleEn: 'Finance Approvals & Budget Lock',
              titleAr: 'اعتمادات الميزانية وسداد الموردين وحجز التمويل',
              index: 8,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.account_balance_outlined,
              titleEn: 'Trade Finance & Letters of Credit',
              titleAr: 'اعتمادات وتمويل الاستيراد والـ LC وفروق العملة',
              index: 79,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),

        // ── Phase 3: Pre-Shipment Registration ★ NEW ──
        SidebarHubTile(
          icon: Icons.app_registration_outlined,
          titleEn: '3. Pre-Shipment Registration',
          titleAr: 'المرحلة 3: التسجيل المسبق والتصاريح',
          color: AppTheme.cobalt,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.cloud_done_outlined,
              titleEn: 'ACID Operations & Nafeza Hub',
              titleAr: 'الرقم التعريفي المبدئي للشحنة ACID ومنظومة نافذة',
              index: 11,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),

        // ── Phase 4: Freight Booking ──
        SidebarHubTile(
          icon: Icons.bookmark_added_outlined,
          titleEn: '4. Freight Booking',
          titleAr: 'المرحلة 4: حجز الشحن والنولون',
          color: AppTheme.emerald,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.bookmark_added_outlined,
              titleEn: 'Freight Booking & Carrier Confirmation',
              titleAr: 'حجز النولون وتأكيد الخط الملاحي/الجوي',
              index: 25,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.flight_outlined,
              titleEn: 'Air Freight & Draft AWB',
              titleAr: 'عمليات الشحن الجوي وبوليصة AWB',
              index: 88,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.call_split_outlined,
              titleEn: 'Split Shipments & Allocations',
              titleAr: 'تجزئة الشحنات وتوزيع بنود أوامر الشراء',
              index: 81,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.flight_takeoff_outlined,
              titleEn: 'Specialized Freight Handling',
              titleAr: 'شحن ومناولة النمط المتخصص (Air / LCL / Bulk / Road)',
              index: 82,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),
      ],
    );
  }
}
