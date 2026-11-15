import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/freight_booking_model.dart';
import '../providers/freight_booking_provider.dart';

/// Tab for confirming Actual Time of Arrival (ATA) or displaying confirmed arrival state
class VesselAtaConfirmationTab extends StatefulWidget {
  final ShipmentBookingModel booking;
  final WidgetRef ref;
  final bool isArrived;

  const VesselAtaConfirmationTab({
    super.key,
    required this.booking,
    required this.ref,
    required this.isArrived,
  });

  @override
  State<VesselAtaConfirmationTab> createState() => _VesselAtaConfirmationTabState();
}

class _VesselAtaConfirmationTabState extends State<VesselAtaConfirmationTab> {
  final _ataFormKey = GlobalKey<FormState>();
  late TextEditingController _ataRemarksController;
  DateTime _confirmedAta = DateTime.now();
  bool _isSubmittingAta = false;

  @override
  void initState() {
    super.initState();
    _ataRemarksController = TextEditingController();
  }

  @override
  void dispose() {
    _ataRemarksController.dispose();
    super.dispose();
  }

  Future<void> _submitConfirmAta() async {
    if (!_ataFormKey.currentState!.validate()) return;
    setState(() => _isSubmittingAta = true);
    try {
      final payload = {
        'confirmed_ata': _confirmedAta.toUtc().toIso8601String(),
        'remarks': _ataRemarksController.text.trim().isNotEmpty
            ? _ataRemarksController.text.trim()
            : 'Vessel berthed at destination port (ATA Confirmed)',
      };

      await widget.ref.read(freightBookingProvider.notifier).confirmAta(widget.booking.bookingId, payload);
      widget.ref.invalidate(etaTrackingLogsProvider(widget.booking.bookingId));

      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            context.l10n.isArabic
                ? 'تم تأكيد الوصول الفعلي للميناء (ATA) وتحديث حالة الحجز والمخطط الزمني'
                : 'Actual Port Arrival (ATA) confirmed and timeline synchronized',
            severity: AppSeverity.success,
          ),
        );
        Navigator.of(context).pop(true);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            context.l10n.isArabic
                ? 'فشل تأكيد الوصول الفعلي: $e'
                : 'Failed to confirm port arrival: $e',
            severity: AppSeverity.danger,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isSubmittingAta = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    if (widget.isArrived) {
      return Center(
        child: Padding(
          padding: const EdgeInsetsDirectional.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.check_circle_rounded, size: 56, color: AppTheme.severityForegroundOf(context, AppSeverity.success)),
              const SizedBox(height: 14),
              Text(
                l.isArabic ? 'تم تأكيد وصول السفينة ورسوها بالميناء بالكامل' : 'Vessel Port Arrival (ATA) Already Confirmed',
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              Text(
                'ATA: ${widget.booking.ata ?? "-"}',
                style: TextStyle(fontSize: 13, color: AppTheme.textSecondaryOf(context)),
              ),
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 10),
                decoration: BoxDecoration(
                  color: AppTheme.charcoalSurface,
                  borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                ),
                child: Text(
                  l.isArabic
                      ? 'الشحنة جاهزة الآن للبدء في إجراءات الفحص والتخليص الجمركي واستلام إذن التسليم.'
                      : 'Shipment is ready for port delivery order and customs clearance inspections.',
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 12),
                ),
              ),
            ],
          ),
        ),
      );
    }

    return SingleChildScrollView(
      padding: const EdgeInsetsDirectional.all(24),
      child: Form(
        key: _ataFormKey,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsetsDirectional.all(12),
              decoration: BoxDecoration(
                color: AppTheme.severityBackgroundOf(context, AppSeverity.warning),
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                border: Border.all(color: AppTheme.orange.withValues(alpha: 0.3)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.info_outline, color: AppTheme.orange, size: 20),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      l.isArabic
                          ? 'تأكيد الـ ATA ينقل حالة الشحنة إلى "Arrived" ويطلق المزامنة الفورية للمراحل التشغيلية الـ 25.'
                          : 'Confirming ATA sets booking status to "Arrived" and triggers 25-stage operational timeline sync.',
                      style: const TextStyle(fontSize: 12),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            Text(
              l.isArabic ? 'بيانات الوصول الفعلي والرسو بالميناء:' : 'Actual Time of Arrival (ATA) Details:',
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
            ),
            const SizedBox(height: 14),
            AppDatePickerField(
              label: l.isArabic ? 'تاريخ ووقت الوصول الفعلي (Confirmed ATA) *' : 'Confirmed ATA Date & Time *',
              value: _confirmedAta,
              firstDate: DateTime(2020),
              lastDate: DateTime(2035),
              onChanged: (d) {
                if (d != null) setState(() => _confirmedAta = d);
              },
            ),
            const SizedBox(height: 14),
            TextFormField(
              controller: _ataRemarksController,
              maxLines: 3,
              decoration: InputDecoration(
                labelText: l.isArabic ? 'بيانات الرصيف أو ملاحظات الميناء' : 'Berth Details / Port Notes',
                hintText: l.isArabic ? 'مثال: رسو السفينة على رصيف 42 بميناء الإسكندرية وبدء تفريغ الحاويات' : 'e.g. Berthed at berth 42, discharge started',
                border: const OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 24),
            Center(
              child: AppButton(
                label: l.isArabic ? 'تأكيد وصول السفينة ورسوها (Confirm ATA)' : 'Confirm Vessel Port Arrival (ATA)',
                icon: Icons.anchor_rounded,
                variant: AppButtonVariant.success,
                size: AppButtonSize.large,
                isLoading: _isSubmittingAta,
                onPressed: _isSubmittingAta ? null : _submitConfirmAta,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
