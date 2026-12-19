import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../auth/providers/auth_provider.dart';
import '../../auth/providers/current_permissions_provider.dart';
import '../providers/email_settings_provider.dart';
import 'email_settings_dialog.dart';
import 'smart_email_logs_tab.dart';
import 'smart_email_parse_tab.dart';

class SmartEmailListenerDialog extends ConsumerStatefulWidget {
  const SmartEmailListenerDialog({super.key});

  static Future<void> show(BuildContext context) {
    return showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => const SmartEmailListenerDialog(),
    );
  }

  @override
  ConsumerState<SmartEmailListenerDialog> createState() => _SmartEmailListenerDialogState();
}

class _SmartEmailListenerDialogState extends ConsumerState<SmartEmailListenerDialog> with SingleTickerProviderStateMixin {
  late TabController _tabController;
  final GlobalKey<SmartEmailLogsTabState> _logsTabKey = GlobalKey<SmartEmailLogsTabState>();
  bool _isProcessing = false;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _fetchInboxLive() async {
    setState(() => _isProcessing = true);
    final res = await ref.read(emailSettingsProvider.notifier).fetchInboxNow();
    if (mounted) {
      setState(() => _isProcessing = false);
      if (res != null) {
        _logsTabKey.currentState?.fetchLogs();
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            res.message,
            severity: res.matchedFilesCount > 0 ? AppSeverity.success : AppSeverity.info,
          ),
        );
      } else {
        final err = ref.read(emailSettingsProvider).error;
        if (err != null && err.isNotEmpty) {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(context, err, severity: AppSeverity.danger),
          );
        }
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final user = ref.watch(authProvider).user;
    final perms = ref.watch(currentPermissionsProvider).valueOrNull;
    final canFetchInbox = perms?.can('import_files.edit') ?? false;
    final canManageEmailSettings = EmailSettingsDialog.canAccess(user);

    return Dialog(
      backgroundColor: isDark ? AppTheme.darkSurface : AppTheme.surface,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: SelectionArea(
        child: Container(
          width: 860,
          height: 680,
          padding: const EdgeInsets.all(24),
          child: Column(
            children: [
              // Header
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppTheme.cobalt.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: const Icon(Icons.mark_email_read_outlined, color: AppTheme.cobalt, size: 28),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          l.smartEmailListenerDialogTitle,
                          style: TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.bold,
                            color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          l.smartEmailListenerBtnTooltip,
                          style: TextStyle(fontSize: 12, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                        ),
                      ],
                    ),
                  ),
                  if (canFetchInbox) ...[
                    AppButton(
                      label: l.smartEmailCheckInboxBtn,
                      icon: Icons.sync_rounded,
                      variant: AppButtonVariant.secondary,
                      size: AppButtonSize.small,
                      isLoading: _isProcessing,
                      onPressed: _isProcessing ? null : _fetchInboxLive,
                    ),
                    const SizedBox(width: 8),
                  ],
                  if (canManageEmailSettings) ...[
                    AppButton(
                      label: l.smartEmailSettingsBtn,
                      icon: Icons.settings_suggest_rounded,
                      variant: AppButtonVariant.primary,
                      size: AppButtonSize.small,
                      onPressed: () => EmailSettingsDialog.show(context),
                    ),
                    const SizedBox(width: 8),
                  ],
                  IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: () => Navigator.of(context).pop(),
                  ),
                ],
              ),
              const SizedBox(height: 16),

              // Tab Bar
              TabBar(
                controller: _tabController,
                labelColor: AppTheme.cobalt,
                unselectedLabelColor: isDark ? AppTheme.darkTextMuted : AppTheme.textMuted,
                indicatorColor: AppTheme.cobalt,
                onTap: (index) {
                  if (index == 1) _logsTabKey.currentState?.fetchLogs();
                },
                tabs: [
                  Tab(
                    icon: const Icon(Icons.auto_fix_high, size: 18),
                    text: l.smartEmailListenerPreviewBtn,
                  ),
                  Tab(
                    icon: const Icon(Icons.history, size: 18),
                    text: l.smartEmailListenerLogsTabTitle,
                  ),
                ],
              ),
              const SizedBox(height: 16),

              // Tab Views
              Expanded(
                child: TabBarView(
                  controller: _tabController,
                  children: [
                    SmartEmailParseTab(isDark: isDark),
                    SmartEmailLogsTab(key: _logsTabKey, isDark: isDark),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
