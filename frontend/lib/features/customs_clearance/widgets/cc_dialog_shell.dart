import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/record_lock_service.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/ltr_text.dart';
import '../../../core/widgets/record_edit_lock_banner.dart';
import 'customs_ui.dart';

/// Small translucent chip shown in the dark header of a stage dialog
/// (import file code, declaration number, claim number ...).
class CcHeaderChip {
  const CcHeaderChip(this.icon, this.label, {this.ltr = false});

  final IconData icon;
  final String label;

  /// Codes / numbers keep left-to-right order inside the RTL header.
  final bool ltr;
}

/// Shared frame of the customs-clearance stage dialogs (CS-01..03, CL-01..05):
/// charcoal header (icon, title, chips, close), scrollable body, and the
/// standard footer with a neutral cancel and one primary action that shows an
/// in-button spinner while submitting.
class CcStageDialogShell extends ConsumerStatefulWidget {
  const CcStageDialogShell({
    super.key,
    required this.title,
    required this.icon,
    required this.body,
    required this.confirmLabel,
    required this.onConfirm,
    required this.isSubmitting,
    this.accent = AppTheme.cobalt,
    this.chips = const [],
    this.confirmKey,
    this.cancelKey,
    this.loadingLabel,
    this.confirmIcon = Icons.check_circle_rounded,
    this.confirmVariant = AppButtonVariant.success,
    this.maxWidth = 880,
    this.headerActions = const [],
    this.footerLeading,
    this.onCancel,
    this.closeKey,
    this.showCancel = true,
    this.lockKey,
  });

  final String title;
  final IconData icon;
  final Widget body;
  final String confirmLabel;
  final VoidCallback? onConfirm;
  final bool isSubmitting;
  final Color accent;
  final List<CcHeaderChip> chips;
  final Key? confirmKey;
  final Key? cancelKey;

  /// Label shown on the confirm button while [isSubmitting].
  final String? loadingLabel;
  final IconData confirmIcon;
  final AppButtonVariant confirmVariant;
  final double maxWidth;
  final List<Widget> headerActions;
  final Widget? footerLeading;

  /// Replaces the plain pop of the cancel / close buttons (e.g. unsaved-changes guard).
  final VoidCallback? onCancel;
  final Key? closeKey;

  /// Hide the neutral cancel button (read-only / close-only dialogs).
  final bool showCancel;

  /// Optional pessimistic edit-lock key. When provided, acquires on mount,
  /// renders [RecordEditLockBanner], tracks pointer activity, and disables
  /// the confirm button while read-only.
  final RecordLockKey? lockKey;

  @override
  ConsumerState<CcStageDialogShell> createState() => _CcStageDialogShellState();
}

class _CcStageDialogShellState extends ConsumerState<CcStageDialogShell> {
  void _acquireIfNeeded(RecordLockKey? key) {
    if (key == null) return;
    Future.microtask(() {
      if (!mounted || widget.lockKey != key) return;
      ref.read(recordLockControllerProvider(key).notifier).acquire();
    });
  }

  @override
  void initState() {
    super.initState();
    _acquireIfNeeded(widget.lockKey);
  }

  @override
  void didUpdateWidget(covariant CcStageDialogShell oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.lockKey != widget.lockKey) {
      _acquireIfNeeded(widget.lockKey);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final screen = MediaQuery.of(context).size;
    final dialogWidth =
        screen.width > widget.maxWidth + 40 ? widget.maxWidth : screen.width * 0.95;
    final lk = widget.lockKey;
    final lockState = lk != null
        ? ref.watch(recordLockControllerProvider(lk))
        : const RecordLockState();

    return Dialog(
      backgroundColor: AppTheme.surfaceOf(context),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusXl)),
      insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
      child: RecordLockActivityScope(
        lockKey: lk,
        child: Container(
          width: dialogWidth,
          constraints: BoxConstraints(maxHeight: screen.height * 0.90),
          child: SelectionArea(
            child: Column(
              children: [
                _header(context, l),
                if (lk != null)
                  RecordEditLockBanner(
                    lockKey: lk,
                    onRetryAcquire: () =>
                        ref.read(recordLockControllerProvider(lk).notifier).acquire(),
                  ),
                Expanded(
                  child: SingleChildScrollView(
                    padding: const EdgeInsetsDirectional.all(24),
                    child: widget.body,
                  ),
                ),
                _footer(context, l, isReadOnly: lockState.isReadOnly),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _header(BuildContext context, AppLocalizations l) {
    final onDark = AppTheme.white.withValues(alpha: 0.78);
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 24, vertical: 16),
      decoration: const BoxDecoration(
        color: AppTheme.charcoal,
        borderRadius: BorderRadiusDirectional.only(
          topStart: Radius.circular(AppTheme.radiusXl),
          topEnd: Radius.circular(AppTheme.radiusXl),
        ),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(8),
            decoration: BoxDecoration(
              color: widget.accent.withValues(alpha: 0.22),
              borderRadius: BorderRadius.circular(AppTheme.radiusMd),
            ),
            child: Icon(widget.icon, color: widget.accent, size: 24),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  widget.title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.white,
                  ),
                ),
                if (widget.chips.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 8,
                    runSpacing: 4,
                    children: [for (final c in widget.chips) _chip(c, onDark)],
                  ),
                ],
              ],
            ),
          ),
          ...widget.headerActions,
          IconButton(
            key: widget.closeKey,
            onPressed: widget.isSubmitting
                ? null
                : (widget.onCancel ?? () => Navigator.of(context).pop()),
            icon: Icon(Icons.close, color: onDark),
            tooltip: l.close,
          ),
        ],
      ),
    );
  }

  Widget _chip(CcHeaderChip c, Color onDark) {
    final style = TextStyle(fontSize: 11, color: onDark);
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: AppTheme.white.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(c.icon, size: 12, color: onDark),
          const SizedBox(width: 4),
          Flexible(
            child: c.ltr
                ? LtrText(c.label, style: style, maxLines: 1, overflow: TextOverflow.ellipsis)
                : Text(c.label, style: style, maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
        ],
      ),
    );
  }

  Widget _footer(BuildContext context, AppLocalizations l, {required bool isReadOnly}) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 24, vertical: 14),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: const BorderRadiusDirectional.only(
          bottomStart: Radius.circular(AppTheme.radiusXl),
          bottomEnd: Radius.circular(AppTheme.radiusXl),
        ),
        border: Border(top: BorderSide(color: AppTheme.borderOf(context))),
      ),
      child: LayoutBuilder(
        builder: (context, c) {
          final narrow = c.maxWidth < 760 && widget.footerLeading != null;
          final buttons = Row(
            children: [
              if (widget.showCancel)
                AppButton(
                  key: widget.cancelKey,
                  label: l.cancel,
                  icon: Icons.cancel_outlined,
                  variant: AppButtonVariant.secondary,
                  onPressed: widget.isSubmitting
                      ? null
                      : (widget.onCancel ?? () => Navigator.of(context).pop()),
                ),
              if (widget.footerLeading != null && !narrow)
                Expanded(
                  child: Padding(
                    padding: const EdgeInsetsDirectional.symmetric(horizontal: 12),
                    child: widget.footerLeading!,
                  ),
                )
              else
                const Spacer(),
              AppButton(
                key: widget.confirmKey,
                label: widget.isSubmitting
                    ? (widget.loadingLabel ?? widget.confirmLabel)
                    : widget.confirmLabel,
                icon: widget.confirmIcon,
                variant: widget.confirmVariant,
                isLoading: widget.isSubmitting,
                onPressed: (widget.isSubmitting || isReadOnly) ? null : widget.onConfirm,
              ),
            ],
          );
          if (!narrow) return buttons;
          return Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [widget.footerLeading!, const SizedBox(height: 8), buttons],
          );
        },
      ),
    );
  }
}

/// A form block: icon + title, divider, then [children] (CcSectionCard with the
/// dialog-form spacing).
class CcFormSection extends StatelessWidget {
  const CcFormSection({
    super.key,
    required this.title,
    required this.icon,
    required this.child,
    this.accent,
  });

  final String title;
  final IconData icon;
  final Widget child;
  final Color? accent;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsetsDirectional.all(18),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 18, color: accent ?? AppTheme.cobalt),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                ),
              ),
            ],
          ),
          Divider(height: 24, color: AppTheme.borderOf(context)),
          // Lets ListTile / Switch tiles paint ink on a transparent material
          // instead of tripping over the decorated container.
          Material(type: MaterialType.transparency, child: child),
        ],
      ),
    );
  }
}

/// Label above a field (the dialogs keep the label as a separate [Text]).
/// Pass [isRequired] to append the standard asterisk.
class CcField extends StatelessWidget {
  const CcField({super.key, required this.label, required this.child, this.isRequired = false});

  final String label;
  final Widget child;
  final bool isRequired;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          isRequired ? '$label *' : label,
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
        ),
        const SizedBox(height: 6),
        child,
      ],
    );
  }
}

/// Two fields side by side (stacked on narrow dialogs).
class CcFieldRow extends StatelessWidget {
  const CcFieldRow({super.key, required this.children, this.gap = 16});

  final List<Widget> children;
  final double gap;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, c) {
        if (c.maxWidth < 520 && children.length > 1) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (var i = 0; i < children.length; i++) ...[
                if (i > 0) SizedBox(height: gap),
                children[i],
              ],
            ],
          );
        }
        return Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (var i = 0; i < children.length; i++) ...[
              if (i > 0) SizedBox(width: gap),
              Expanded(child: children[i]),
            ],
          ],
        );
      },
    );
  }
}

/// Outlined input look shared by the stage dialogs.
InputDecoration ccInputDecoration({
  String? hint,
  IconData? prefix,
  Widget? suffix,
  String? suffixText,
}) =>
    InputDecoration(
      hintText: hint,
      prefixIcon: prefix == null ? null : Icon(prefix, size: 18),
      suffixIcon: suffix,
      suffixText: suffixText,
      isDense: true,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(AppTheme.radiusMd)),
      contentPadding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 10),
    );

/// Date-picker tile used inside [CcField] (same look as the text fields).
class CcDateTile extends StatelessWidget {
  const CcDateTile({super.key, required this.date, required this.onTap, this.placeholder});

  final DateTime? date;
  final VoidCallback onTap;
  final String? placeholder;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppTheme.radiusMd),
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(
          border: Border.all(color: AppTheme.borderOf(context)),
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          color: AppTheme.surfaceOf(context),
        ),
        child: Row(
          children: [
            const Icon(Icons.calendar_month_rounded, size: 18, color: AppTheme.cobalt),
            const SizedBox(width: 8),
            Expanded(
              child: date == null
                  ? Text(
                      placeholder ?? '',
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 13, color: AppTheme.textMutedOf(context)),
                    )
                  : LtrText(
                      CcFormat.date(date!),
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                    ),
            ),
            Icon(Icons.arrow_drop_down, color: AppTheme.textSecondaryOf(context)),
          ],
        ),
      ),
    );
  }
}
