import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import 'sidebar_nav_widgets.dart';

/// Shipment Management & Files navigation section (إدارة ملفات الشحن والتوريد).
class SidebarShipmentFileSection extends StatelessWidget {
  final String searchQuery;
  final int selectedIndex;

  const SidebarShipmentFileSection({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
  });

  @override
  Widget build(BuildContext context) {
    return SidebarHubTile(
      icon: Icons.folder_special_outlined,
      titleEn: 'Shipment Management & Files',
      titleAr: 'إدارة ملفات الشحن والتوريد',
      color: AppTheme.sorourCobalt,
      searchQuery: searchQuery,
      children: [
        SidebarMenuItem(
          icon: Icons.folder_special_outlined,
          titleEn: 'Import Files Master Hub',
          titleAr: 'ملفات الشحنات الاستيرادية',
          index: 1,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.shopping_cart_outlined,
          titleEn: 'Purchase Orders & Proforma Invoices',
          titleAr: 'أوامر الشراء والفواتير المبدئية وإثبات المنشأ',
          index: 2,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
      ],
    );
  }
}
