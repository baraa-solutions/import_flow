import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/freight_booking_model.dart';
import '../providers/freight_booking_provider.dart';
import 'freight_booking_ui.dart';

/// Tab for viewing periodic tracking log history and submitting a new 3-day ETA update
class VesselEtaTrackingHistoryTab extends StatefulWidget {
  final ShipmentBookingModel booking;
  final WidgetRef ref;

  const VesselEtaTrackingHistoryTab({
    super.key,
    required this.booking,
    required this.ref,
  });

  @override
  State<VesselEtaTrackingHistoryTab> createState() => _VesselEtaTrackingHistoryTabState();
}

class _VesselEtaTrackingHistoryTabState extends State<VesselEtaTrackingHistoryTab> {
  final _trackingFormKey = GlobalKey<FormState>();
  late TextEditingController _locationController;
  late TextEditingController _trackingRemarksController;
  DateTime _currentEta = DateTime.now().add(const Duration(days: 7));
  bool _isSubmittingLog = false;

  @override
  void initState() {
    super.initState();
    _locationController = TextEditingController();
    _trackingRemarksController = TextEditingController();

    if (widget.booking.eta != null) {
      final parsed = DateTime.tryParse(widget.booking.eta!);
      if (parsed != null) _currentEta = parsed;
    }
  }

  @override
  void dispose() {
    _locationController.dispose();
    _trackingRemarksController.dispose();
    super.dispose();
  }

  Future<void> _submitNewTrackingLog() async {
    if (!_trackingFormKey.currentState!.validate()) return;
    setState(() => _isSubmittingLog = true);
    try {
      final payload = {
        'booking_id': widget.booking.bookingId,
        'import_file_id': widget.booking.importFileId ?? 0,
        'tracking_date': DateTime.now().toUtc().toIso8601String(),
        'vessel_location': _locationController.text.trim(),
        'current_eta': _currentEta.toUtc().toIso8601String(),
        'remarks': _trackingRemarksController.text.trim().isNotEmpty
            ? _trackingRemarksController.text.trim()
            : null,
      };

      await widget.ref.read(freightBookingProvider.notifier).createEtaTrackingLog(payload);
      widget.ref.invalidate(etaTrackingLogsProvider(widget.booking.bookingId));

      if (mounted) {
        _locationController.clear();
        _trackingRemarksController.clear();
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            context.l10n.isArabic
                ? 'تم تسجيل تحديث المسار الدوري واحتساب الانحراف الزمني بنجاح'
                : 'Transit tracking log recorded successfully',
            severity: AppSeverity.success,
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            context.l10n.isArabic
                ? 'فشل تسجيل تحديث المسار: $e'
                : 'Failed to record tracking log: $e',
            severity: AppSeverity.danger,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isSubmittingLog = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final logsAsync = widget.ref.watch(etaTrackingLogsProvider(widget.booking.bookingId));

    return Padding(
      padding: const EdgeInsetsDirectional.all(16),
      child: Column(
        children: [
          // History List
          Expanded(
            child: logsAsync.when(
              loading: () => const AppLoadingState.section(),
              error: (err, _) => Center(
                child: AppErrorState(
                  error: err,
                  onRetry: () => widget.ref.invalidate(etaTrackingLogsProvider(widget.booking.bookingId)),
                ),
              ),
              data: (logs) {
                if (logs.isEmpty) {
                  return Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(Icons.timeline_rounded, size: 40, color: AppTheme.textSecondaryOf(context).withValues(alpha: 0.5)),
                        const SizedBox(height: 8),
                        Text(
                          l.isArabic
                              ? 'لا توجد تحديثات مسار مسجلة بعد لهذه الشحنة.'
                              : 'No vessel tracking logs recorded yet.',
                          style: TextStyle(color: AppTheme.textSecondaryOf(context)),
                        ),
                      ],
                    ),
                  );
                }
                return ListView.separated(
                  itemCount: logs.length,
                  separatorBuilder: (_, __) => const Divider(height: 1),
                  itemBuilder: (context, index) {
                    final log = logs[index];
                    final isAta = log.isAtaConfirmed;
                    return ListTile(
                      dense: true,
                      contentPadding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
                      leading: CircleAvatar(
                        radius: 16,
                        backgroundColor: isAta
                            ? AppTheme.severityBackgroundOf(context, AppSeverity.success)
                            : AppTheme.severityBackgroundOf(context, AppSeverity.info),
                        child: Icon(
                          isAta ? Icons.anchor : Icons.navigation_rounded,
                          size: 16,
                          color: isAta
                              ? AppTheme.severityForegroundOf(context, AppSeverity.success)
                              : AppTheme.cobalt,
                        ),
                      ),
                      title: Row(
                        children: [
                          Flexible(
                            child: Text(
                              log.vesselLocation ?? (l.isArabic ? 'موقع بالبحر' : 'At Sea'),
                              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          const SizedBox(width: 8),
                          if (log.etaSource != null && log.etaSource!.isNotEmpty) ...[
                            FbkEtaSourceBadge(eta: log.currentEta, etaSource: log.etaSource),
                            const SizedBox(width: 6),
                          ],
                          if (log.delayDays > 0)
                            Container(
                              padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                              decoration: BoxDecoration(
                                color: AppTheme.severityBackgroundOf(context, AppSeverity.danger),
                                borderRadius: BorderRadius.circular(4),
                              ),
                              child: Text(
                                '+${log.delayDays} ${l.isArabic ? "أيام تأخير" : "days delay"}',
                                style: TextStyle(
                                  fontSize: 10,
                                  fontWeight: FontWeight.bold,
                                  color: AppTheme.severityForegroundOf(context, AppSeverity.danger),
                                ),
                              ),
                            ),
                          const Spacer(),
                          Text(
                            log.trackingDate.length >= 10 ? log.trackingDate.substring(0, 10) : log.trackingDate,
                            style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
                          ),
                        ],
                      ),
                      subtitle: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const SizedBox(height: 2),
                          Text(
                            '${log.previousEta != null ? "Old ETA: ${log.previousEta!.length >= 10 ? log.previousEta!.substring(0, 10) : log.previousEta} ➔ " : ""}'
                            'ETA: ${log.currentEta.length >= 10 ? log.currentEta.substring(0, 10) : log.currentEta}'
                            '${log.remarks != null ? " | ${log.remarks}" : ""}',
                            style: TextStyle(fontSize: 11.5, color: AppTheme.textPrimaryOf(context)),
                          ),
                        ],
                      ),
                    );
                  },
                );
              },
            ),
          ),

          const Divider(height: 24),

          // Form to add new 3-day ETA log
          Form(
            key: _trackingFormKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  l.isArabic ? 'تسجيل تحديث مسار جديد (كل 3 أيام):' : 'Record New 3-Day Transit Update:',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      flex: 3,
                      child: TextFormField(
                        controller: _locationController,
                        decoration: InputDecoration(
                          labelText: l.isArabic ? 'موقع السفينة الحالي *' : 'Current Vessel Location *',
                          hintText: l.isArabic ? 'مثال: مضيق باب المندب / البحر الأحمر' : 'e.g. Bab El-Mandeb / Red Sea',
                          isDense: true,
                          border: const OutlineInputBorder(),
                        ),
                        validator: (v) => (v == null || v.trim().isEmpty)
                            ? (l.isArabic ? 'مطلوب إدخال الموقع' : 'Location required')
                            : null,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      flex: 2,
                      child: AppDatePickerField(
                        label: l.isArabic ? 'تاريخ الـ ETA المحدث *' : 'Updated ETA Date *',
                        value: _currentEta,
                        firstDate: DateTime(2020),
                        lastDate: DateTime(2035),
                        onChanged: (d) {
                          if (d != null) setState(() => _currentEta = d);
                        },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _trackingRemarksController,
                        decoration: InputDecoration(
                          labelText: l.isArabic ? 'ملاحظات المسار أو سبب التعديل' : 'Transit Remarks / Delay Reason',
                          isDense: true,
                          border: const OutlineInputBorder(),
                        ),
                      ),
                    ),
                    const SizedBox(width: 12),
                    AppButton(
                      label: l.isArabic ? 'تسجيل التحديث' : 'Save Update',
                      icon: Icons.add_location_alt_rounded,
                      variant: AppButtonVariant.primary,
                      isLoading: _isSubmittingLog,
                      onPressed: _isSubmittingLog ? null : _submitNewTrackingLog,
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
