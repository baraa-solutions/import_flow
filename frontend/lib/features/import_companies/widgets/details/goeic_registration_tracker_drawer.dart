import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_company_model.dart';

enum GoeicTrackerType { decree43, whiteList }

class GoeicRegistrationTrackerDrawer extends StatefulWidget {
  final ImportCompanyModel company;
  final GoeicTrackerType initialType;

  const GoeicRegistrationTrackerDrawer({
    super.key,
    required this.company,
    this.initialType = GoeicTrackerType.decree43,
  });

  static Future<void> show(
    BuildContext context, {
    required ImportCompanyModel company,
    GoeicTrackerType initialType = GoeicTrackerType.decree43,
  }) {
    return showGeneralDialog(
      context: context,
      barrierDismissible: true,
      barrierLabel: 'Dismiss',
      barrierColor: AppTheme.charcoal.withValues(alpha: 0.45),
      transitionDuration: const Duration(milliseconds: 220),
      pageBuilder: (ctx, anim1, anim2) => GoeicRegistrationTrackerDrawer(company: company, initialType: initialType),
      transitionBuilder: (ctx, anim, _, child) {
        final isRtl = Directionality.of(ctx) == TextDirection.rtl;
        final begin = isRtl ? const Offset(-1.0, 0.0) : const Offset(1.0, 0.0);
        return SlideTransition(
          position: Tween<Offset>(begin: begin, end: Offset.zero).animate(
            CurvedAnimation(parent: anim, curve: Curves.easeOutCubic),
          ),
          child: child,
        );
      },
    );
  }

  @override
  State<GoeicRegistrationTrackerDrawer> createState() => _GoeicRegistrationTrackerDrawerState();
}

class _GoeicRegistrationTrackerDrawerState extends State<GoeicRegistrationTrackerDrawer> {
  late GoeicTrackerType _activeType;
  late List<GoeicTrackerStepModel> _decree43Steps;
  late List<GoeicTrackerStepModel> _whiteListSteps;

  @override
  void initState() {
    super.initState();
    _activeType = widget.initialType;
    _initSteps();
  }

  void _initSteps() {
    final certs = widget.company.certifications;
    _decree43Steps = List.from(certs.decree43Steps);
    _whiteListSteps = List.from(certs.whiteListSteps);
  }

  Widget _buildStepItem(BuildContext context, GoeicTrackerStepModel step, bool isLast) {
    final isArabic = context.l10n.isArabic;
    final stepColor = step.isCompleted ? AppTheme.emerald : (step.isInProgress ? AppTheme.cobalt : AppTheme.textSecondary);
    final stepIcon = step.isCompleted ? Icons.check_circle_rounded : (step.isInProgress ? Icons.hourglass_top_rounded : Icons.radio_button_unchecked_rounded);
    final isUploadStep = isLast;

    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 12),
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: step.isInProgress ? AppTheme.cobalt.withValues(alpha: 0.04) : AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: step.isInProgress ? AppTheme.cobalt.withValues(alpha: 0.4) : AppTheme.border, width: step.isInProgress ? 1.5 : 1.0),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(stepIcon, color: stepColor, size: 18),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  '${isArabic ? "الخطوة" : "Step"} ${step.stepNumber}: ${isArabic ? step.titleAr : step.titleEn}',
                  style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.bold, color: step.isPending ? AppTheme.textSecondary : AppTheme.charcoal),
                ),
              ),
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(color: stepColor.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(6)),
                child: Text(
                  step.isCompleted ? (isArabic ? 'مكتمل' : 'Completed') : (step.isInProgress ? (isArabic ? 'قيد التنفيذ' : 'In Progress') : (isArabic ? 'معلق' : 'Pending')),
                  style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: stepColor),
                ),
              ),
            ],
          ),
          if (step.employeeName != null) ...[
            const SizedBox(height: 5),
            Row(
              children: [
                const Icon(Icons.person_outline, size: 13, color: AppTheme.textSecondary),
                const SizedBox(width: 4),
                Text('${isArabic ? "المسؤول:" : "Officer:"} ${step.employeeName}', style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary)),
              ],
            ),
          ],
          if (step.notes != null) ...[
            const SizedBox(height: 3),
            Text(step.notes!, style: const TextStyle(fontSize: 11, color: AppTheme.charcoal)),
          ],
          if (step.documentName != null) ...[
            const SizedBox(height: 6),
            Container(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(color: AppTheme.crimson.withValues(alpha: 0.08), borderRadius: BorderRadius.circular(6), border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.25))),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.picture_as_pdf_rounded, size: 13, color: AppTheme.crimson),
                  const SizedBox(width: 5),
                  Flexible(
                    child: Text(
                      step.documentName!,
                      style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppTheme.crimson),
                      overflow: TextOverflow.ellipsis,
                      maxLines: 1,
                    ),
                  ),
                ],
              ),
            ),
          ],
          if (isUploadStep && !step.isCompleted) ...[
            const SizedBox(height: 8),
            AppButton(
              label: isArabic ? 'رفع PDF القرار الوزاري الرسمي' : 'Upload Official Decree PDF',
              icon: Icons.upload_file_rounded,
              variant: AppButtonVariant.primary,
              tooltip: isArabic ? 'الرفع غير متاح بعد' : 'Upload not available yet',
              onPressed: null,
            ),
            const SizedBox(height: 4),
            Text(
              isArabic ? 'الرفع غير متاح بعد' : 'Upload not available yet',
              style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = context.l10n.isArabic;
    final steps = _activeType == GoeicTrackerType.decree43 ? _decree43Steps : _whiteListSteps;
    final completedCount = steps.where((s) => s.isCompleted).length;
    final totalCount = steps.length;
    final progress = totalCount > 0 ? (completedCount / totalCount) : 0.0;

    return Align(
      alignment: AlignmentDirectional.centerEnd,
      child: Material(
        color: AppTheme.transparent,
        child: Container(
          width: 480,
          height: double.infinity,
          decoration: BoxDecoration(
            color: AppTheme.white,
            boxShadow: [
              BoxShadow(color: AppTheme.black.withValues(alpha: 0.2), blurRadius: 20, offset: const Offset(-4, 0)),
            ],
          ),
          child: SelectionArea(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 14),
                  color: AppTheme.charcoal,
                  child: Row(
                    children: [
                      Container(
                        padding: const EdgeInsetsDirectional.all(6),
                        decoration: BoxDecoration(color: AppTheme.cobalt.withValues(alpha: 0.3), borderRadius: BorderRadius.circular(8)),
                        child: const Icon(Icons.timeline_rounded, color: AppTheme.white, size: 18),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(isArabic ? 'مسار تسجيل الهيئة (GOEIC Tracker)' : 'GOEIC Registration Tracker', style: const TextStyle(color: AppTheme.white, fontWeight: FontWeight.bold, fontSize: 14)),
                            Text(widget.company.importerName, style: const TextStyle(color: AppTheme.cloudWhite, fontSize: 11.5), overflow: TextOverflow.ellipsis),
                          ],
                        ),
                      ),
                      IconButton(icon: const Icon(Icons.close, color: AppTheme.white, size: 18), onPressed: () => Navigator.of(context).pop()),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsetsDirectional.fromSTEB(14, 12, 14, 6),
                  child: Row(
                    children: [
                      Expanded(
                        child: AppButton(
                          label: isArabic ? 'القرار 43 (${_decree43Steps.length})' : 'Decree 43 (${_decree43Steps.length})',
                          variant: _activeType == GoeicTrackerType.decree43 ? AppButtonVariant.primary : AppButtonVariant.outline,
                          onPressed: () => setState(() => _activeType = GoeicTrackerType.decree43),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: AppButton(
                          label: isArabic ? 'القائمة البيضاء (${_whiteListSteps.length})' : 'White List (${_whiteListSteps.length})',
                          variant: _activeType == GoeicTrackerType.whiteList ? AppButtonVariant.primary : AppButtonVariant.outline,
                          onPressed: () => setState(() => _activeType = GoeicTrackerType.whiteList),
                        ),
                      ),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 6),
                  child: Container(
                    padding: const EdgeInsetsDirectional.all(10),
                    decoration: BoxDecoration(color: AppTheme.cloudWhite, borderRadius: BorderRadius.circular(8), border: Border.all(color: AppTheme.border)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Text(isArabic ? 'نسبة إنجاز المسار الرقابي' : 'Compliance Progress', style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: AppTheme.charcoal)),
                            ),
                            const SizedBox(width: 6),
                            Text('$completedCount / $totalCount ${isArabic ? "مكتمل" : "Completed"} (${(progress * 100).toInt()}%)', style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
                          ],
                        ),
                        const SizedBox(height: 6),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(4),
                          child: LinearProgressIndicator(value: progress, minHeight: 7, backgroundColor: AppTheme.border, valueColor: const AlwaysStoppedAnimation(AppTheme.cobalt)),
                        ),
                      ],
                    ),
                  ),
                ),
                Expanded(
                  child: steps.isEmpty
                      ? Center(
                          child: Padding(
                            padding: const EdgeInsetsDirectional.all(24),
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Icon(Icons.inbox_outlined, size: 40, color: AppTheme.textSecondary),
                                const SizedBox(height: 10),
                                Text(
                                  isArabic ? 'غير متوفر / لا توجد خطوات مسجلة' : 'Not Available / No registered steps',
                                  textAlign: TextAlign.center,
                                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: AppTheme.textSecondary),
                                ),
                              ],
                            ),
                          ),
                        )
                      : ListView.builder(
                          padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 6),
                          itemCount: steps.length,
                          itemBuilder: (context, index) => _buildStepItem(context, steps[index], index == steps.length - 1),
                        ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
