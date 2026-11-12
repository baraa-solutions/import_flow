import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import 'sidebar_nav_widgets.dart';

/// Master Data & Reference Tables navigation section.
class SidebarMasterDataSection extends StatelessWidget {
  final String searchQuery;
  final int selectedIndex;

  const SidebarMasterDataSection({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
  });

  @override
  Widget build(BuildContext context) {
    return SidebarHubTile(
      icon: Icons.table_chart_outlined,
      titleEn: 'Master Data & Tables',
      titleAr: 'الجداول والبيانات الأساسية',
      color: AppTheme.charcoal,
      searchQuery: searchQuery,
      children: [
        SidebarMenuItem(
          icon: Icons.business_outlined,
          titleEn: 'Import Companies',
          titleAr: 'الشركات المستوردة والبطاقات الضريبية',
          index: 32,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.groups_outlined,
          titleEn: 'Overseas Suppliers',
          titleAr: 'الموردين وجهات التصدير الخارجية',
          index: 33,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.category_outlined,
          titleEn: 'Master Items & Catalogs',
          titleAr: 'الأصناف ودليل الكتالوج المرجعي',
          index: 76,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.trending_up_outlined,
          titleEn: 'Item Price Trends Radar',
          titleAr: 'رادار اتجاه الأسعار ومقارنة الصفقات',
          index: 77,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.handshake_outlined,
          titleEn: 'Partners & Banks',
          titleAr: 'المخلصين والخطوط الملاحية والشركاء',
          index: 34,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.account_tree_outlined,
          titleEn: 'Projects & Cost Centers',
          titleAr: 'المشاريع ومراكز التكلفة والموازنات',
          index: 31,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.location_on_outlined,
          titleEn: 'Transport Locations & Seaports',
          titleAr: 'الموانئ ومواقع الوصول والمستودعات',
          index: 37,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.rule_outlined,
          titleEn: 'Incoterms Delivery Terms',
          titleAr: 'شروط الشحن والتسليم والتأمين',
          index: 35,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.request_quote_outlined,
          titleEn: 'Egyptian Customs Tariff',
          titleAr: 'التعريفة الجمركية والضرائب وضريبة القيمة المضافة',
          index: 36,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.attach_money_outlined,
          titleEn: 'Currencies & Exchange Rates',
          titleAr: 'العملات وأسعار الصرف الرسمية والتجارية',
          index: 38,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.receipt_long_outlined,
          titleEn: 'Standard Logistics Expense Catalog',
          titleAr: 'كتالوج المصروفات الجمركية واللوجستية القياسي',
          index: 72,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.policy_outlined,
          titleEn: 'Regulatory Import Matrix',
          titleAr: 'مصفوفة المتطلبات والجهات الرقابية',
          index: 78,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.handshake_outlined,
          titleEn: 'Preferential Trade Agreements',
          titleAr: 'الاتفاقيات التفضيلية وشهادات المنشأ',
          index: 84,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
      ],
    );
  }
}
