import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../../auth/models/user_model.dart';
import '../../auth/providers/auth_provider.dart';
import '../../auth/providers/rbac_provider.dart';
import '../models/step_config_model.dart';
import '../providers/step_config_provider.dart';
import '../widgets/step_config_access_denied_view.dart';
import '../widgets/step_config_audit_history_dialog.dart';
import '../widgets/step_config_edit_dialog.dart';
import '../widgets/step_config_filter_bar.dart';
import '../widgets/step_config_table_view.dart';

/// Screen for managing lifecycle step skip policies, approval workflows, and audit history.
class StepConfigManagementScreen extends ConsumerStatefulWidget {
  const StepConfigManagementScreen({super.key});

  @override
  ConsumerState<StepConfigManagementScreen> createState() =>
      _StepConfigManagementScreenState();
}

class _StepConfigManagementScreenState
    extends ConsumerState<StepConfigManagementScreen> {
  final TextEditingController _searchController = TextEditingController();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      ref.read(rbacProvider.notifier).fetchRbacData();
    });
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  bool _canManageUsers(UserModel? user) {
    if (user == null) return false;
    if (user.isAdmin) return true;
    final rbacState = ref.watch(rbacProvider);
    final userRole = rbacState.roles
        .where((r) => r.roleCode.toUpperCase() == user.role.toUpperCase())
        .firstOrNull;
    if (userRole != null) {
      return userRole.permissions.contains('*') ||
          userRole.permissions.contains('users.manage');
    }
    return false;
  }

  void _showEditDialog(BuildContext context, StepConfigModel config) {
    if (!_canManageUsers(ref.read(authProvider).user)) return;
    showDialog(
      context: context,
      builder: (dialogCtx) => StepConfigEditDialog(config: config),
    );
  }

  void _showAuditDialog(BuildContext context, StepConfigModel config) {
    showDialog(
      context: context,
      builder: (dialogCtx) => StepConfigAuditHistoryDialog(config: config),
    );
  }

  @override
  Widget build(BuildContext context) {
    final authState = ref.watch(authProvider);
    final user = authState.user;
    final isAuthorized = user?.canManageStepConfig ?? false;

    // Surface backend load errors (e.g. 403 detail) instead of failing silently.
    ref.listen<StepConfigState>(stepConfigProvider, (prev, next) {
      final loadFinished = (prev?.isLoading ?? false) && !next.isLoading;
      if (loadFinished && next.errorMessage != null && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(next.errorMessage!), backgroundColor: AppTheme.crimson),
        );
      }
    });

    return SelectionArea(
      child: Scaffold(
        backgroundColor: const Color(0xFFF8FAFC),
        body: isAuthorized
            ? _buildAuthorizedManagementView()
            : const StepConfigAccessDeniedView(),
      ),
    );
  }

  Widget _buildAuthorizedManagementView() {
    final state = ref.watch(stepConfigProvider);
    final notifier = ref.read(stepConfigProvider.notifier);
    final l = context.l10n;
    final canManage = _canManageUsers(ref.watch(authProvider).user);

    if (state.isLoading) {
      return const Center(child: AppLoadingState());
    }

    if (state.errorMessage != null && state.configs.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.error_outline_rounded, size: 48, color: AppTheme.crimson),
            const SizedBox(height: 12),
            Text(
              state.errorMessage!,
              style: const TextStyle(color: AppTheme.crimson, fontSize: 14),
            ),
            const SizedBox(height: 16),
            AppButton(
              variant: AppButtonVariant.primary,
              size: AppButtonSize.small,
              onPressed: () => notifier.fetchConfigs(),
              icon: Icons.refresh_rounded,
              label: l.retry,
            ),
          ],
        ),
      );
    }

    return Column(
      children: [
        _buildHeader(notifier),
        StepConfigFilterBar(
          state: state,
          notifier: notifier,
          searchController: _searchController,
          onClearSearch: () {
            _searchController.clear();
            notifier.setSearchQuery('');
            setState(() {});
          },
        ),
        Expanded(
          child: state.filteredConfigs.isEmpty
              ? _buildEmptyView()
              : StepConfigTableView(
                  configs: state.filteredConfigs,
                  canManage: canManage,
                  onShowEdit: (cfg) => _showEditDialog(context, cfg),
                  onShowAudit: (cfg) => _showAuditDialog(context, cfg),
                ),
        ),
      ],
    );
  }

  Widget _buildHeader(StepConfigNotifier notifier) {
    final l = context.l10n;
    final density = ref.watch(displayDensityProvider);

    return Container(
      padding: density.headerPadding,
      decoration: const BoxDecoration(
        color: AppTheme.white,
        border: Border(bottom: BorderSide(color: Color(0xFFE2E8F0))),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: AppTheme.flatCobalt.withValues(alpha: 0.1),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Icon(
              Icons.admin_panel_settings_rounded,
              color: AppTheme.flatCobalt,
              size: density.headerIconSize,
            ),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  l.stepConfigTitle,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize),
                    fontWeight: FontWeight.bold,
                    color: const Color(0xFF2C3E50),
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  l.stepConfigSubtitle,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(density.headerSubtitleFontSize),
                    color: const Color(0xFF7F8C8D),
                  ),
                ),
              ],
            ),
          ),
          IconButton(
            tooltip: l.stepConfigRefreshTooltip,
            icon: const Icon(Icons.refresh_rounded, color: Color(0xFF2C3E50)),
            onPressed: () => notifier.fetchConfigs(),
          ),
        ],
      ),
    );
  }

  Widget _buildEmptyView() {
    final l = context.l10n;

    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.filter_list_off_rounded, size: 48, color: AppTheme.textMuted),
          const SizedBox(height: 12),
          Text(
            l.stepConfigEmptySearch,
            style: const TextStyle(color: Color(0xFF64748B), fontSize: 14),
          ),
        ],
      ),
    );
  }
}
