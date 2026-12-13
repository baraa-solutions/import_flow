import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../customs_clearance/widgets/cc_dialog_shell.dart';
import '../../customs_clearance/widgets/customs_ui.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/freight_booking_model.dart';

export 'screen/freight_booking_filter_bar.dart';
export 'screen/freight_booking_savings_summary.dart';
export 'screen/freight_booking_status_chip.dart';

/// Display helpers shared by the freight-booking widgets (presentation only).
class FbkFormat {
  FbkFormat._();

  /// `yyyy-MM-dd` of an ISO string, or an em dash when missing.
  static String isoDate(String? raw) =>
      raw != null && raw.length >= 10 ? raw.substring(0, 10) : '—';

  /// `yyyy-MM-dd` of a picked date (empty when not picked).
  static String pickedDate(DateTime? d) => d == null ? '' : CcFormat.date(d);

  /// `2x 40HC, 1x 20GP` (em dash when nothing is allocated).
  static String containers(ShipmentBookingModel b) => b.containersData.isEmpty
      ? '—'
      : b.containersData.map((c) => '${c.quantity}x ${c.containerType}').join(', ');

  static String orDash(String? v) => (v == null || v.trim().isEmpty) ? '—' : v;

  /// Resolves the import file code for an id from the given list of files.
  static String? fileCodeFor(int? id, List<ImportFileModel> files) {
    if (id == null) return null;
    for (final f in files) {
      if (f.importFileId == id) return f.importFileCode;
    }
    return null;
  }
}

/// Status style of a booking (chip colour / label / icon).
class FbkUi {
  FbkUi._();

  static ({AppSeverity severity, String label, IconData icon}) status(
      AppLocalizations l, String status) {
    switch (status) {
      case 'Confirmed':
        return (
          severity: AppSeverity.success,
          label: l.freightBookingStatusConfirmed,
          icon: Icons.verified_outlined
        );
      case 'Sailed':
        return (
          severity: AppSeverity.info,
          label: l.freightBookingStatusSailed,
          icon: Icons.sailing_rounded
        );
      case 'Booking Requested':
        return (
          severity: AppSeverity.warning,
          label: l.freightBookingStatusRequested,
          icon: Icons.schedule_send_outlined
        );
      case 'Draft':
        return (
          severity: AppSeverity.warning,
          label: l.freightBookingStatusDraft,
          icon: Icons.edit_note_rounded
        );
      case 'Amended':
        return (
          severity: AppSeverity.info,
          label: l.fbkStatusAmended,
          icon: Icons.published_with_changes_outlined
        );
      case 'Cancelled':
        return (
          severity: AppSeverity.danger,
          label: l.fbkStatusCancelled,
          icon: Icons.cancel_outlined
        );
      default:
        return (severity: AppSeverity.info, label: status, icon: Icons.info_outline);
    }
  }

  static bool canConfirm(String? status) =>
      status == 'Draft' || status == 'Booking Requested' || status == 'Amended';

  static bool canDepart(String? status) =>
      status == 'Confirmed' || status == 'Amended';

  static bool canDelete(String? status) =>
      status == 'Draft' || status == 'Booking Requested' || status == 'Cancelled';

  static bool canCancel(String? status) =>
      status != null && status != 'Cancelled' && status != 'Sailed';

  /// Floating severity SnackBar (single entry point for the whole feature).
  static void snack(BuildContext context, String message,
      {AppSeverity severity = AppSeverity.info}) {
    ScaffoldMessenger.of(context)
        .showSnackBar(AppTheme.snackBar(context, message, severity: severity));
  }

  /// Lets a (non-flexible) AppButton shrink instead of overflowing.
  static Widget fit(Widget button) => CcUi.fit(button);
}

/// Coloured inline notice (info / success / warning / danger) with an icon.
class FbkNotice extends StatelessWidget {
  const FbkNotice({
    super.key,
    required this.message,
    this.severity = AppSeverity.info,
    this.icon,
    this.trailing,
  });

  final String message;
  final AppSeverity severity;
  final IconData? icon;
  final String? trailing;

  @override
  Widget build(BuildContext context) {
    final fg = AppTheme.severityForegroundOf(context, severity);
    final bg = AppTheme.severityBackgroundOf(context, severity);
    return Container(
      width: double.infinity,
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: fg.withValues(alpha: 0.5)),
      ),
      child: Wrap(
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 8,
        runSpacing: 4,
        children: [
          Icon(icon ?? Icons.info_outline, size: 18, color: fg),
          Text(
            message,
            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: fg),
          ),
          if (trailing != null)
            Text(
              trailing!,
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.bold,
                color: AppTheme.textPrimaryOf(context),
              ),
            ),
        ],
      ),
    );
  }
}

/// Small prompt dialog (icon + title, body, action buttons) used for the
/// duplicate / mismatch / delete confirmations of the booking screens.
class FbkPromptDialog extends StatelessWidget {
  const FbkPromptDialog({
    super.key,
    required this.title,
    required this.icon,
    required this.content,
    required this.actions,
    this.severity = AppSeverity.warning,
    this.maxWidth = 520,
  });

  final String title;
  final IconData icon;
  final Widget content;
  final List<Widget> actions;
  final AppSeverity severity;
  final double maxWidth;

  @override
  Widget build(BuildContext context) {
    final fg = AppTheme.severityForegroundOf(context, severity);
    final bg = AppTheme.severityBackgroundOf(context, severity);
    final width = (MediaQuery.of(context).size.width - 32).clamp(280.0, maxWidth);
    return Dialog(
      backgroundColor: AppTheme.surfaceOf(context),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusXl)),
      insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
      child: SelectionArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(maxWidth: width),
          child: Padding(
            padding: const EdgeInsetsDirectional.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Container(
                      padding: const EdgeInsetsDirectional.all(8),
                      decoration: BoxDecoration(color: bg, shape: BoxShape.circle),
                      child: Icon(icon, color: fg, size: 24),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        title,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.textPrimaryOf(context),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Flexible(child: SingleChildScrollView(child: content)),
                const SizedBox(height: 16),
                Wrap(
                  alignment: WrapAlignment.end,
                  spacing: 8,
                  runSpacing: 8,
                  children: actions,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Date picker field (a [FormField] so required dates show a red error).
class FbkDateField extends FormField<DateTime> {
  FbkDateField({
    super.key,
    required String label,
    required DateTime? value,
    required VoidCallback onTap,
    required String placeholder,
    VoidCallback? onClear,
    bool isRequired = false,
    super.validator,
  }) : super(
          initialValue: value,
          autovalidateMode: AutovalidateMode.onUserInteraction,
          builder: (state) {
            final tile = Row(
              children: [
                Expanded(child: CcDateTile(date: value, onTap: onTap, placeholder: placeholder)),
                if (onClear != null && value != null)
                  IconButton(
                    icon: const Icon(Icons.clear, size: 16),
                    visualDensity: VisualDensity.compact,
                    onPressed: onClear,
                  ),
              ],
            );
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                CcField(label: label, isRequired: isRequired, child: tile),
                if (state.hasError)
                  Padding(
                    padding: const EdgeInsetsDirectional.only(top: 4, start: 12),
                    child: Text(
                      state.errorText!,
                      style: const TextStyle(fontSize: 12, color: AppTheme.crimson),
                    ),
                  ),
              ],
            );
          },
        );
}

/// A compact AppButton row that never overflows (wraps + shrinks).
class FbkButtonWrap extends StatelessWidget {
  const FbkButtonWrap({super.key, required this.buttons, this.alignment = WrapAlignment.start});

  final List<AppButton> buttons;
  final WrapAlignment alignment;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      alignment: alignment,
      spacing: 8,
      runSpacing: 8,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [for (final b in buttons) FbkUi.fit(b)],
    );
  }
}

/// Compact badge showing whether an ETA is from Live Tracking, Estimated (ETD + transit days), or Manual.
class FbkEtaSourceBadge extends StatelessWidget {
  const FbkEtaSourceBadge({
    super.key,
    required this.eta,
    this.etaSource,
    this.size = AppStatusBadgeSize.small,
  });

  final String? eta;
  final String? etaSource;
  final AppStatusBadgeSize size;

  static ({String label, AppSeverity severity, IconData icon}) resolve(
    AppLocalizations l,
    String? etaSource,
  ) {
    final normalized = (etaSource ?? '').trim().toUpperCase();
    if (normalized == 'TRACKING' ||
        normalized.startsWith('AIS') ||
        normalized.startsWith('VESSEL') ||
        normalized == 'SIMULATED') {
      return (
        label: l.freightBookingEtaSourceTracking,
        severity: AppSeverity.success,
        icon: Icons.satellite_alt_rounded,
      );
    }
    if (normalized == 'ESTIMATED') {
      return (
        label: l.freightBookingEtaSourceEstimated,
        severity: AppSeverity.warning,
        icon: Icons.calculate_outlined,
      );
    }
    return (
      label: l.freightBookingEtaSourceManual,
      severity: AppSeverity.info,
      icon: Icons.edit_calendar_outlined,
    );
  }

  @override
  Widget build(BuildContext context) {
    if (eta == null || eta!.trim().isEmpty) {
      return const SizedBox.shrink();
    }
    final meta = resolve(context.l10n, etaSource);
    return AppStatusBadge(
      label: meta.label,
      severity: meta.severity,
      size: size,
      icon: meta.icon,
    );
  }
}
