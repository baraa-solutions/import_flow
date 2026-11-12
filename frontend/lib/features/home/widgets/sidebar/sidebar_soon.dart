import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/locale_provider.dart';
import '../../../../core/providers/navigation_provider.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/integration_pending_banner.dart';
import '../../../customs_declaration_46/screens/customs_declaration46_screen.dart'
    as legacy_decl46;
import '../../../demurrage_detention/widgets/freight_data_monitor_dialog.dart';
import '../../../freight_quotations/screens/freight_quotations_comparison_screen.dart';
import '../../../import_files/providers/import_files_provider.dart';
import '../../../legal_claims/legal_claims_dialog.dart';
import '../../../logistics_rules/screens/logistics_rules_screen.dart';
import '../../../simulation/widgets/what_if_simulator_dialog.dart';
import '../../../streamlit_board/screens/streamlit_board_screen.dart';
import 'sidebar_nav_widgets.dart';

/// Archived & pending-integration features section at the end of the sidebar.
/// All items remain available for display and live preview with a warning banner
/// so no existing feature code is lost or permanently deleted.
class SidebarSoonSection extends ConsumerWidget {
  final String searchQuery;
  final int selectedIndex;

  const SidebarSoonSection({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final files = ref.watch(importFilesProvider).valueOrNull ?? [];
    final defaultFileId = files.isNotEmpty ? files.first.importFileId : 1;

    return SidebarHubTile(
      icon: Icons.schedule_outlined,
      titleEn: 'Soon',
      titleAr: 'لاحقاً',
      color: AppTheme.textSecondary,
      searchQuery: searchQuery,
      children: [
        SidebarActionMenuItem(
          icon: Icons.cloud_done_outlined,
          titleEn: 'Nafeza API Integration',
          titleAr: 'الربط الآلي مع نافذة',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => selectNavigationIndex(ref, 11),
        ),
        SidebarActionMenuItem(
          icon: Icons.hub_outlined,
          titleEn: 'CargoX Blockchain Sync',
          titleAr: 'منظومة CargoX الرقمية',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => selectNavigationIndex(ref, 54),
        ),
        SidebarActionMenuItem(
          icon: Icons.description_outlined,
          titleEn: 'Declaration 46 Prototype',
          titleAr: 'نموذج إقرار 46 الأرشيفي',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => _SoonPreviewDialog.show(
            context,
            titleEn: 'Declaration 46 Prototype',
            titleAr: 'نموذج إقرار 46 الأرشيفي',
            child: const legacy_decl46.CustomsDeclaration46Screen(),
          ),
        ),
        SidebarActionMenuItem(
          icon: Icons.compare_arrows_outlined,
          titleEn: 'Legacy Freight Comparison',
          titleAr: 'مقارنة النولون الأرشيفية',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => _SoonPreviewDialog.show(
            context,
            titleEn: 'Legacy Freight Comparison',
            titleAr: 'مقارنة النولون الأرشيفية',
            child: const FreightQuotationsComparisonScreen(),
          ),
        ),
        SidebarActionMenuItem(
          icon: Icons.rule_folder_outlined,
          titleEn: 'Logistics Operating Rules',
          titleAr: 'قواعد التشغيل اللوجستي',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => _SoonPreviewDialog.show(
            context,
            titleEn: 'Logistics Operating Rules',
            titleAr: 'قواعد التشغيل اللوجستي',
            child: const LogisticsRulesScreen(),
          ),
        ),
        SidebarActionMenuItem(
          icon: Icons.gavel_outlined,
          titleEn: 'Legal Claims & Arbitration',
          titleAr: 'المطالبات القانونية والتحكيم',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => LegalClaimsDialog.show(context, importFileId: defaultFileId),
        ),
        SidebarActionMenuItem(
          icon: Icons.bar_chart_outlined,
          titleEn: 'Legacy Analytics Board',
          titleAr: 'لوحة التحليلات الأرشيفية',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => _SoonPreviewDialog.show(
            context,
            titleEn: 'Legacy Analytics Board',
            titleAr: 'لوحة التحليلات الأرشيفية',
            child: const StreamlitBoardScreen(),
          ),
        ),
        SidebarActionMenuItem(
          icon: Icons.cable_outlined,
          titleEn: 'Freight Data Connector',
          titleAr: 'موصل بيانات النولون الخارجي',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => showFreightDataMonitorDialog(context, ref),
        ),
        SidebarActionMenuItem(
          icon: Icons.science_outlined,
          titleEn: 'What-If Cost Simulation',
          titleAr: 'مختبر محاكاة التكاليف',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => showDialog(
            context: context,
            barrierDismissible: true,
            builder: (_) => WhatIfSimulatorDialog(initialImportFileId: defaultFileId),
          ),
        ),
        SidebarActionMenuItem(
          icon: Icons.local_shipping_outlined,
          titleEn: 'Goods In Transit Preview',
          titleAr: 'معاينة البضاعة بالطريق',
          color: AppTheme.cloudWhite,
          searchQuery: searchQuery,
          onTap: () => selectNavigationIndex(ref, 63),
        ),
      ],
    );
  }
}

class _SoonPreviewDialog extends ConsumerWidget {
  final String titleEn;
  final String titleAr;
  final Widget child;

  const _SoonPreviewDialog({
    required this.titleEn,
    required this.titleAr,
    required this.child,
  });

  static Future<void> show(
    BuildContext context, {
    required String titleEn,
    required String titleAr,
    required Widget child,
  }) {
    return showDialog(
      context: context,
      barrierDismissible: true,
      builder: (_) => _SoonPreviewDialog(
        titleEn: titleEn,
        titleAr: titleAr,
        child: child,
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final size = MediaQuery.sizeOf(context);

    return SelectionArea(
      child: Dialog(
        backgroundColor: AppTheme.surfaceOf(context),
        insetPadding: const EdgeInsets.all(24),
        child: SizedBox(
          width: size.width * 0.88,
          height: size.height * 0.86,
          child: Column(
            children: [
              Container(
                padding: const EdgeInsetsDirectional.fromSTEB(16, 10, 10, 10),
                color: AppTheme.charcoal,
                child: Row(
                  children: [
                    const Icon(Icons.schedule_outlined, color: AppTheme.cloudWhite, size: 18),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        isArabic ? titleAr : titleEn,
                        style: TextStyle(
                          color: AppTheme.white,
                          fontWeight: FontWeight.bold,
                          fontSize: DisplayDensityMode.clampFontSize(14),
                        ),
                      ),
                    ),
                    IconButton(
                      icon: Icon(
                        Icons.close,
                        color: AppTheme.white,
                        size: density.buttonIconSize,
                      ),
                      onPressed: () => Navigator.of(context).pop(),
                    ),
                  ],
                ),
              ),
              const IntegrationPendingBanner(
                messageAr:
                    'وضع المعاينة والعرض — هذه الميزة محفوظة ضمن قسم لاحقاً وقيد التجهيز أو الربط الرسمي.',
                messageEn:
                    'Preview mode — this module is archived under Soon pending activation or official integration.',
              ),
              Expanded(child: child),
            ],
          ),
        ),
      ),
    );
  }
}
