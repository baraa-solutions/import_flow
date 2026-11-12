import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import 'control_bar_models.dart';

/// Zone 1: Executive Top Control Bar matching the operational dashboard blueprint.
///
/// Features:
/// - Right: Title "داشبورد عمليات الاستيراد" with badge "(9 مراحل و 37 خطوة)".
/// - Middle-Right: Scope selector dropdown using canonical [SearchableDropdownField].
/// - Middle-Left: B/L Search bar using canonical [CustomTextField].
/// - Reset Button: Canonical [AppButton] (outline variant).
/// - Far-Left: Mode switcher toggle buttons `[التشغيل] | [التحليلات]` ([DashboardViewMode]).
/// - Strictly RTL compliant via [EdgeInsetsDirectional].
/// - Wrapped in [SelectionArea].
class DashboardTopControlBar extends StatefulWidget {
  final String selectedScopeId;
  final List<DashboardScopeOption> scopes;
  final ValueChanged<String>? onScopeChanged;
  final TextEditingController? searchController;
  final ValueChanged<String>? onSearchChanged;
  final VoidCallback? onReset;
  final DashboardViewMode currentViewMode;
  final ValueChanged<DashboardViewMode>? onViewModeChanged;
  final String? title;
  final String? subtitle;

  const DashboardTopControlBar({
    super.key,
    this.selectedScopeId = 'all',
    this.scopes = DashboardScopeOption.defaultScopes,
    this.onScopeChanged,
    this.searchController,
    this.onSearchChanged,
    this.onReset,
    this.currentViewMode = DashboardViewMode.operational,
    this.onViewModeChanged,
    this.title,
    this.subtitle,
  });

  @override
  State<DashboardTopControlBar> createState() => _DashboardTopControlBarState();
}

class _DashboardTopControlBarState extends State<DashboardTopControlBar> {
  late TextEditingController _internalSearchController;
  bool _ownsController = false;

  @override
  void initState() {
    super.initState();
    if (widget.searchController != null) {
      _internalSearchController = widget.searchController!;
      _ownsController = false;
    } else {
      _internalSearchController = TextEditingController();
      _ownsController = true;
    }
    _internalSearchController.addListener(_handleSearchChanged);
  }

  @override
  void didUpdateWidget(covariant DashboardTopControlBar oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.searchController != widget.searchController) {
      if (_ownsController) {
        _internalSearchController.removeListener(_handleSearchChanged);
        _internalSearchController.dispose();
      } else {
        _internalSearchController.removeListener(_handleSearchChanged);
      }
      if (widget.searchController != null) {
        _internalSearchController = widget.searchController!;
        _ownsController = false;
      } else {
        _internalSearchController = TextEditingController();
        _ownsController = true;
      }
      _internalSearchController.addListener(_handleSearchChanged);
    }
  }

  @override
  void dispose() {
    _internalSearchController.removeListener(_handleSearchChanged);
    if (_ownsController) {
      _internalSearchController.dispose();
    }
    super.dispose();
  }

  void _handleSearchChanged() {
    widget.onSearchChanged?.call(_internalSearchController.text);
  }

  void _handleReset() {
    _internalSearchController.clear();
    widget.onReset?.call();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final isArabic = Directionality.of(context) == TextDirection.rtl;
    final barBg = isDark ? AppTheme.darkScaffoldBackground : AppTheme.charcoal;
    final bottomBorderColor = isDark ? AppTheme.darkBorder : AppTheme.border;

    final resolvedTitle = widget.title ?? (isArabic ? 'داشبورد عمليات الاستيراد' : 'Import Operations Dashboard');
    final resolvedSubtitle = widget.subtitle ?? (isArabic ? '(9 مراحل و 37 خطوة)' : '(9 Phases & 37 Steps)');

    return SelectionArea(
      child: Container(
        constraints: const BoxConstraints(minHeight: 52, maxHeight: 56),
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 6),
        decoration: BoxDecoration(
          color: barBg,
          border: Border(
            bottom: BorderSide(color: bottomBorderColor, width: 1),
          ),
        ),
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          physics: const BouncingScrollPhysics(),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              // ── Right: Title & Subtitle Badge ──
              _buildTitleAndBadge(resolvedTitle, resolvedSubtitle),
              const SizedBox(width: 18),

              // ── Middle-Right: Scope Selector Dropdown ──
              _buildScopeSelector(isDark, isArabic),
              const SizedBox(width: 12),

              // ── Middle-Left: B/L Search Bar ──
              _buildSearchBar(context, isDark, isArabic),
              const SizedBox(width: 10),

              // ── Reset Button ──
              AppButton(
                label: isArabic ? 'إعادة ضبط' : 'Reset',
                icon: Icons.refresh,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: _handleReset,
              ),
              const SizedBox(width: 16),

              // ── Far-Left: Mode Switcher Toggle Buttons ──
              _buildModeSwitcher(isDark, isArabic),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildTitleAndBadge(String title, String subtitle) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: const TextStyle(
            fontSize: 15,
            fontWeight: FontWeight.bold,
            color: AppTheme.white,
            letterSpacing: 0,
          ),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
        const SizedBox(height: 2),
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 6,
              height: 6,
              decoration: const BoxDecoration(
                color: AppTheme.emerald,
                shape: BoxShape.circle,
              ),
            ),
            const SizedBox(width: 6),
            Text(
              subtitle,
              style: TextStyle(
                fontSize: 11.0,
                fontWeight: FontWeight.w500,
                color: AppTheme.sorourIceBlue.withValues(alpha: 0.9),
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildScopeSelector(bool isDark, bool isArabic) {
    return SizedBox(
      width: 250,
      height: 38,
      child: SearchableDropdownField<String>(
        value: widget.selectedScopeId,
        labelText: '',
        hintText: isArabic ? 'النطاق: كل المشاريع والعمليات' : 'Scope: All Projects & Operations',
        searchHintText: isArabic ? 'ابحث في النطاقات...' : 'Search scopes...',
        isDense: true,
        items: widget.scopes.map((scope) {
          return SearchableDropdownItem<String>(
            value: scope.id,
            label: scope.localizedLabel(isArabic),
            icon: Icons.layers_outlined,
          );
        }).toList(),
        decoration: InputDecoration(
          isDense: true,
          filled: true,
          fillColor: isDark ? AppTheme.darkInputBackground : AppTheme.surface,
          contentPadding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 8),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            borderSide: BorderSide(
              color: isDark ? AppTheme.darkBorder : AppTheme.border,
            ),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            borderSide: BorderSide(
              color: isDark ? AppTheme.darkBorder : AppTheme.border,
            ),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            borderSide: const BorderSide(color: AppTheme.cobalt, width: 1.5),
          ),
        ),
        onChanged: (newScopeId) {
          if (newScopeId != null) {
            widget.onScopeChanged?.call(newScopeId);
          }
        },
      ),
    );
  }

  Widget _buildSearchBar(BuildContext context, bool isDark, bool isArabic) {
    return SizedBox(
      width: 260,
      height: 38,
      child: ClipRect(
        child: OverflowBox(
          alignment: Alignment.bottomCenter,
          maxHeight: 62,
          child: Theme(
            data: Theme.of(context).copyWith(
              inputDecorationTheme: InputDecorationTheme(
                isDense: true,
                filled: true,
                fillColor: isDark ? AppTheme.darkInputBackground : AppTheme.surface,
                contentPadding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 8),
                hintStyle: TextStyle(
                  fontSize: 12,
                  color: isDark ? AppTheme.darkTextMuted : AppTheme.textSecondary,
                ),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  borderSide: BorderSide(
                    color: isDark ? AppTheme.darkBorder : AppTheme.border,
                  ),
                ),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  borderSide: BorderSide(
                    color: isDark ? AppTheme.darkBorder : AppTheme.border,
                  ),
                ),
                focusedBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  borderSide: const BorderSide(color: AppTheme.cobalt, width: 1.5),
                ),
              ),
            ),
            child: CustomTextField(
              controller: _internalSearchController,
              label: '',
              hint: isArabic ? 'بحث برقم B/L أو الملف أو الحاوية' : 'Search by B/L, File or Container',
              icon: Icons.search,
              textDirection: isArabic ? TextDirection.rtl : TextDirection.ltr,
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildModeSwitcher(bool isDark, bool isArabic) {
    return Container(
      height: 34,
      padding: const EdgeInsetsDirectional.all(2),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(
          color: isDark ? AppTheme.darkBorder : AppTheme.border,
        ),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          AppButton(
            label: isArabic ? 'التشغيل' : 'Operational',
            size: AppButtonSize.small,
            variant: widget.currentViewMode == DashboardViewMode.operational
                ? AppButtonVariant.primary
                : AppButtonVariant.ghost,
            onPressed: () => widget.onViewModeChanged?.call(DashboardViewMode.operational),
          ),
          const SizedBox(width: 4),
          AppButton(
            label: isArabic ? 'التحليلات' : 'Analytics',
            size: AppButtonSize.small,
            variant: widget.currentViewMode == DashboardViewMode.analytics
                ? AppButtonVariant.primary
                : AppButtonVariant.ghost,
            onPressed: () => widget.onViewModeChanged?.call(DashboardViewMode.analytics),
          ),
        ],
      ),
    );
  }
}
