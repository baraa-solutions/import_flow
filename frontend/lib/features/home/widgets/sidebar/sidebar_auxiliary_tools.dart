import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import 'sidebar_nav_widgets.dart';

/// Inquiries & Calculators navigation section (الاستعلامات والحاسبات).
class SidebarInquiriesSection extends StatelessWidget {
  final String searchQuery;
  final int selectedIndex;

  const SidebarInquiriesSection({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
  });

  @override
  Widget build(BuildContext context) {
    return SidebarHubTile(
      icon: Icons.manage_search_outlined,
      titleEn: 'Inquiries & Tools',
      titleAr: 'استعلامات وأدوات',
      color: AppTheme.sorourDeepBlue,
      searchQuery: searchQuery,
      children: [
        SidebarMenuItem(
          icon: Icons.travel_explore_rounded,
          titleEn: 'Shipment History & Inquiry',
          titleAr: 'استعلام وسجل الشحنات والتكاليف التاريخية',
          index: 68,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.request_quote_outlined,
          titleEn: 'Freight RFQ & Quotations Comparison',
          titleAr: 'طلب ومقارنة عروض النولون والترسية',
          index: 49,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.calculate_outlined,
          titleEn: 'Cargo Measurement Engine',
          titleAr: 'حاسبة الأحجام وتوزيع الحاويات',
          index: 3,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
      ],
    );
  }
}
