import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../auth/models/user_model.dart';
import '../../../smart_tasks/widgets/email_settings_dialog.dart';
import '../../../smart_tasks/widgets/smart_email_listener_dialog.dart';
import 'sidebar_nav_widgets.dart';

/// Governance, Observability & Reports navigation section (الرقابة وإدارة النظام).
class SidebarDashboardReportsSection extends StatelessWidget {
  final String searchQuery;
  final int selectedIndex;
  final UserModel? user;

  const SidebarDashboardReportsSection({
    super.key,
    required this.searchQuery,
    required this.selectedIndex,
    required this.user,
  });

  @override
  Widget build(BuildContext context) {
    return SidebarHubTile(
      icon: Icons.admin_panel_settings_outlined,
      titleEn: 'System Governance & Reports',
      titleAr: 'لوحة الرقابة والتقارير وإدارة النظام',
      color: AppTheme.charcoal,
      searchQuery: searchQuery,
      children: [
        SidebarMenuItem(
          icon: Icons.dashboard_customize_outlined,
          titleEn: 'Operational Dashboard',
          titleAr: 'لوحة التحكم ومؤشرات الأداء',
          index: 0,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.monitor_heart_outlined,
          titleEn: "Today's Operational Pulse",
          titleAr: 'نبضة اليوم',
          index: 89,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.view_kanban_outlined,
          titleEn: 'Shipment Lifecycle Operations Board',
          titleAr: 'لوحة تتبع ومراحل الشحنات التفاعلية',
          index: 48,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.summarize_outlined,
          titleEn: 'Master Shipment Report',
          titleAr: 'تقرير الشحنة الشامل المدمج',
          index: 47,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.assessment_outlined,
          titleEn: 'Dynamic Report Builder',
          titleAr: 'مُنشئ التقارير المخصصة',
          index: 41,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.published_with_changes_outlined,
          titleEn: 'Quick Update Engine',
          titleAr: 'محرك التحديث السريع',
          index: 42,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.task_alt_outlined,
          titleEn: 'Smart Tasks & Alerts',
          titleAr: 'المهام والتنبيهات الذكية',
          index: 40,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarActionMenuItem(
          icon: Icons.mark_email_read_outlined,
          titleEn: 'Smart Email & Inbox Listener',
          titleAr: 'المستمع الذكي للبريد وإشعارات الوصول',
          color: AppTheme.cobalt,
          searchQuery: searchQuery,
          onTap: () => SmartEmailListenerDialog.show(context),
        ),
        if (EmailSettingsDialog.canAccess(user))
          SidebarActionMenuItem(
            icon: Icons.settings_suggest_rounded,
            titleEn: 'Email Server Settings',
            titleAr: 'إعدادات ربط خادم البريد',
            color: AppTheme.sorourSky,
            searchQuery: searchQuery,
            onTap: () => EmailSettingsDialog.show(context),
          ),
        SidebarMenuItem(
          icon: Icons.history_edu_outlined,
          titleEn: 'System Audit Logs',
          titleAr: 'سجل التدقيق والرقابة',
          index: 39,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        SidebarMenuItem(
          icon: Icons.sync_alt_rounded,
          titleEn: 'Production Sync Hub',
          titleAr: 'مركز مزامنة وتحديث الإنتاج',
          index: 59,
          searchQuery: searchQuery,
          selectedIndex: selectedIndex,
        ),
        if (user == null || user!.isAdmin || user!.isManager)
          SidebarMenuItem(
            icon: Icons.manage_accounts_rounded,
            titleEn: 'Users & Permissions',
            titleAr: 'إدارة المستخدمين والصلاحيات',
            index: 66,
            searchQuery: searchQuery,
            selectedIndex: selectedIndex,
          ),
        if (user != null && user!.canManageStepConfig)
          SidebarMenuItem(
            icon: Icons.admin_panel_settings_rounded,
            titleEn: 'Step Risk & Skip Config',
            titleAr: 'إعدادات تصنيف مخاطر المراحل وحوكمة التخطي',
            index: 67,
            searchQuery: searchQuery,
            selectedIndex: selectedIndex,
          ),
        if (user == null || user!.isAdmin || user!.isManager)
          SidebarMenuItem(
            icon: Icons.monitor_heart_outlined,
            titleEn: 'System Observability & Health',
            titleAr: 'مركز مراقبة وصحة النظام',
            index: 69,
            searchQuery: searchQuery,
            selectedIndex: selectedIndex,
          ),
      ],
    );
  }
}
