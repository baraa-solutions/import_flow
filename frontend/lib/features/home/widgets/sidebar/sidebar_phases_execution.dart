import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import 'sidebar_nav_widgets.dart';

/// Operational & Execution Lifecycle Phase Hubs (Phases 5 through 9).
class SidebarPhasesExecution extends StatelessWidget {
  final String searchQuery;
  final int selectedIndex;

  const SidebarPhasesExecution({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        // ── Phase 5: Active Tracking & Field Operations ★ NEW ──
        SidebarHubTile(
          icon: Icons.directions_boat_outlined,
          titleEn: '5. Active Tracking & Field Operations',
          titleAr: 'المرحلة 5: التتبع الميداني والعمليات الحية',
          color: AppTheme.sorourDeepBlue,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.directions_boat_outlined,
              titleEn: 'Cargo Shipping & In-Transit Tracking',
              titleAr: 'حركة وتتبع الشحن الحي وتوزيع الحاويات',
              index: 26,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.radar_outlined,
              titleEn: 'Live Vessel & Flight Traffic Radar',
              titleAr: 'رادار التتبع الحي لخطوط الملاحة والموانئ والسفن',
              index: 71,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.warning_amber_rounded,
              titleEn: 'Logistics Exceptions & Disputes',
              titleAr: 'استثناءات الشحن وتأخيرات المسار ونزاعات التثمين',
              index: 85,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),

        // ── Phase 6: Document Review Hub ★ NEW ──
        SidebarHubTile(
          icon: Icons.fact_check_outlined,
          titleEn: '6. Document Review Hub',
          titleAr: 'المرحلة 6: مراجعة وتدقيق المستندات الواردة',
          color: AppTheme.orange,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.fact_check_outlined,
              titleEn: '1. PO & Packing Reconciliation',
              titleAr: '1. مطابقة الفاتورة والباكينج مع أمر الشراء',
              index: 21,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.assignment_turned_in_outlined,
              titleEn: '2. Draft B/L or AWB Review',
              titleAr: '2. مراجعة واعتماد مسودة بوليصة الشحن أو AWB',
              index: 18,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.auto_awesome,
              titleEn: '3. Smart Invoice vs B/L Match',
              titleAr: '3. المطابقة الذكية بين الفاتورة والبوليصة',
              index: 22,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.flag_circle_outlined,
              titleEn: '4. Draft COO & EUR.1 Review',
              titleAr: '4. مسودة شهادة المنشأ و EUR.1',
              index: 19,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.security_outlined,
              titleEn: '5. Inspection Review (COC)',
              titleAr: '5. شهادات الفحص والتفتيش والمطابقة (COC)',
              index: 53,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.verified_user_outlined,
              titleEn: '6. Docs Customs Approval Hub',
              titleAr: '6. مركز اعتماد المستندات وتعديلات المورد',
              index: 20,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.inventory_2_outlined,
              titleEn: 'Central Docs Archive & Discrepancies',
              titleAr: 'الأرشيف المركزي لمستندات وتعديلات الشحنة',
              index: 51,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.document_scanner_outlined,
              titleEn: 'AI Document Extraction Hub',
              titleAr: 'مركز الاستخراج والتدقيق الذكي للمستندات بالذكاء الاصطناعي',
              index: 75,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),

        // ── Phase 7: Digital & Banking Finalization ──
        SidebarHubTile(
          icon: Icons.verified_user_outlined,
          titleEn: '7. Digital & Banking Finalization',
          titleAr: 'المرحلة 7: التوثيق الرقمي والاعتماد البنكي النهائي',
          color: AppTheme.crimson,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.cloud_upload_outlined,
              titleEn: 'Original Docs & CargoX Hub',
              titleAr: 'أصول المستندات ومنظومة CargoX الرقمية',
              index: 54,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.account_balance_outlined,
              titleEn: 'Bank Form 4 Initiation',
              titleAr: 'فتح نموذج 4 المبدئي والملف المصرفي',
              index: 16,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.account_balance_wallet_outlined,
              titleEn: 'Bank Form 4 Finalization & Swift',
              titleAr: 'استكمال نموذج 4 البنكي ومطابقة سداد السويفت',
              index: 46,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.mark_email_read_outlined,
              titleEn: 'Formal Letters Drafting & Approvals',
              titleAr: 'محرر ومولد الخطابات الرسمية المعتمدة والتفويضات',
              index: 73,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),

        // ── Phase 8: Port Operations & Customs Clearance ──
        SidebarHubTile(
          icon: Icons.anchor_outlined,
          titleEn: '8. Port Operations & Customs Clearance',
          titleAr: 'المرحلة 8: الميناء والتخليص الجمركي',
          color: AppTheme.cobalt,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.description_outlined,
              titleEn: 'Customs Declaration 46',
              titleAr: 'شهادة الإجراءات الجمركية إقرار 46 ك.م',
              index: 23,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.fact_check_outlined,
              titleEn: 'Customs Clearance Hub',
              titleAr: 'متابعة التخليص والكشف وسحب العينات والرسوم',
              index: 27,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.account_balance_wallet_outlined,
              titleEn: 'Customs Special Regimes',
              titleAr: 'النظم الجمركية المعلقة والمناطق الحرة والسماح المؤقت',
              index: 83,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.shield_outlined,
              titleEn: 'Customs Custody Release',
              titleAr: 'الإفراج تحت التحفظ وتعهدات البضائع',
              index: 74,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.timer_outlined,
              titleEn: 'Demurrage & Detention Free Time',
              titleAr: 'تتبع غرامات الأرضيات وفترة السماح وحراسات الحاويات',
              index: 44,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.inventory_2_outlined,
              titleEn: 'Container Lifecycle & Empty Return',
              titleAr: 'دورة حياة الحاويات الفردية وإعادة الفارغ',
              index: 80,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),

        // ── Phase 9: Inbound Logistics & File Closure ──
        SidebarHubTile(
          icon: Icons.inventory_outlined,
          titleEn: '9. Inbound Logistics & File Closure',
          titleAr: 'المرحلة 9: الاستلام المخزني والتسوية المالية والإغلاق',
          color: AppTheme.emerald,
          searchQuery: searchQuery,
          children: [
            SidebarMenuItem(
              icon: Icons.warehouse_outlined,
              titleEn: 'Inbound Delivery & Warehouse Hub',
              titleAr: 'مركز الاستلام والمخازن وأذون الإضافة (GRN)',
              index: 28,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.receipt_long_outlined,
              titleEn: 'Logistics Service Invoices & Payments',
              titleAr: 'مركز فواتير ومدفوعات الخدمات اللوجستية والتخليص',
              index: 70,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.savings_outlined,
              titleEn: 'Refundable Deposits & Guarantees Recovery',
              titleAr: 'استرداد تأمينات الحاويات والضمانات البنكية',
              index: 86,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.price_check_outlined,
              titleEn: 'Landed Cost & Settlement Hub',
              titleAr: 'تكلفة الوصول والتسوية المالية ومقارنة الفروق',
              index: 29,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
            SidebarMenuItem(
              icon: Icons.task_alt_outlined,
              titleEn: 'Import File Final Administrative & Financial Closure',
              titleAr: 'الإغلاق المالي والإداري النهائي لملف الاستيراد',
              index: 30,
              searchQuery: searchQuery,
              selectedIndex: selectedIndex,
            ),
          ],
        ),
      ],
    );
  }
}
