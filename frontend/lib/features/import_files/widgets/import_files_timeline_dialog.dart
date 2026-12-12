// ignore_for_file: deprecated_member_use

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/helpers/table_copy_helper.dart';
import '../../../core/widgets/widgets.dart';
import '../models/import_file_model.dart';

/// Matrix section displaying the 25-stage lifecycle timeline comparison for an import file.
class ImportFilesTimelineMatrixSection extends ConsumerWidget {
  final List<ImportFileModel> files;
  final ImportFileModel? targetFile;

  const ImportFilesTimelineMatrixSection({
    super.key,
    required this.files,
    this.targetFile,
  });

  static const String _notAvailable = 'غير متاح';

  static const List<(String, String, String)> _stageDefinitions = [
    ('STEP_01', 'دراسات ومفاضلة نولون الشحن', 'Phase 1'),
    ('STEP_02', 'الدراسات والاستشارات الجمركية', 'Phase 1'),
    ('STEP_03', 'متطلبات واشتراطات الاستيراد للشحنة', 'Phase 1'),
    ('STEP_04', 'اعتمادات الميزانية وسداد الموردين', 'Phase 1'),
    ('STEP_05', 'الرقم التعريفي المبدئي للشحنة ACID', 'Phase 2'),
    ('STEP_06', 'حجز النولون وتأكيد الخط الملاحي', 'Phase 3'),
    ('STEP_07', 'تخصيص وتوزيع الحاويات والبضائع', 'Phase 3'),
    ('STEP_08_PO', 'مطابقة الفاتورة وقائمة التعبئة مع أمر الشراء', 'Phase 3'),
    ('STEP_08_BL', 'مراجعة واعتماد مسودة بوليصة الشحن', 'Phase 3'),
    ('STEP_08_MATCH', 'المطابقة الذكية بين الفاتورة والبوليصة', 'Phase 3'),
    ('STEP_08_COO', 'مسودة شهادة المنشأ و EUR.1', 'Phase 3'),
    ('STEP_08_COC', 'شهادات الفحص والتفتيش والمطابقة', 'Phase 3'),
    ('STEP_09', 'الاعتماد النهائي للمستندات الجمركية', 'Phase 4'),
    ('STEP_10', 'رفع ومتابعة مستندات CargoX', 'Phase 4'),
    ('STEP_11', 'تحصيل واستلام أصول المستندات', 'Phase 4'),
    ('STEP_12', 'استخراج واعتماد نموذج 4 البنكي', 'Phase 4'),
    ('STEP_13', 'قيد ومطابقة إقرار 46 ك.م', 'Phase 5'),
    ('STEP_14', 'متابعة الكشف والتثمين', 'Phase 5'),
    ('STEP_15', 'سحب العينات / محاضر العجز', 'Phase 5'),
    ('STEP_16', 'محاضر المعاينة والأضرار', 'Phase 5'),
    ('STEP_17', 'الحساب والسداد الجمركي النهائي', 'Phase 5'),
    ('STEP_18', 'إدارة الغرامات وفترات السماح', 'Phase 5'),
    ('STEP_19', 'إذن الإضافة والاستلام المخزني GRN', 'Phase 6'),
    ('STEP_20', 'تسوية التكلفة الاستيرادية الشاملة', 'Phase 6'),
    ('STEP_21', 'الإغلاق النهائي للملف الاستيرادي', 'Phase 6'),
  ];

  static String? _dateOnly(String? raw) {
    final trimmed = raw?.trim();
    if (trimmed == null || trimmed.isEmpty) return null;
    return trimmed.split('T').first;
  }

  static String _varianceFor(String? planned, String? actual) {
    final p = planned != null ? DateTime.tryParse(planned) : null;
    final a = actual != null ? DateTime.tryParse(actual) : null;
    if (p == null || a == null) return _notAvailable;
    final diff = a.difference(p).inDays;
    return diff <= 0 ? 'في الموعد' : '+$diff يوم';
  }

  static List<Map<String, dynamic>> getTimelineStagesForFile(ImportFileModel file) {
    final values = <String, ({String? planned, String? actual, bool done, String? note})>{
      'STEP_01': (
        planned: file.fileOpeningDate,
        actual: file.fileOpeningDate,
        done: file.fileOpeningDate != null,
        note: file.selectedScenario != null ? 'السيناريو المختار: ${file.selectedScenario}' : null,
      ),
      'STEP_02': (
        planned: null,
        actual: null,
        done: file.hsCode != null && file.hsCode!.trim().isNotEmpty,
        note: file.hsCode != null ? 'البند الجمركي: ${file.hsCode}' : null,
      ),
      'STEP_03': (planned: null, actual: null, done: false, note: file.shipmentCategory),
      'STEP_04': (
        planned: null,
        actual: null,
        done: file.invoicesData.isNotEmpty,
        note: file.invoicesData.isNotEmpty
            ? 'الفاتورة: ${file.invoicesData.first.invoiceNo}'
            : (file.piNumber != null ? 'الفاتورة المبدئية: ${file.piNumber}' : null),
      ),
      'STEP_05': (
        planned: file.acidRequestDate ?? file.cargoReadyDate,
        actual: file.acidIssueDate,
        done: file.acidNumber != null && file.acidNumber!.trim().isNotEmpty,
        note: file.acidNumber != null
            ? 'رقم ACID: ${file.acidNumber}${file.acidExpiryDate != null ? ' | الانتهاء: ${_dateOnly(file.acidExpiryDate)}' : ''}'
            : null,
      ),
      'STEP_06': (
        planned: file.cargoReadyDate,
        actual: null,
        done: file.bookingNo != null && file.bookingNo!.trim().isNotEmpty,
        note: file.bookingNo != null
            ? 'حجز الشحن: ${file.bookingNo}${file.vesselName != null ? ' | السفينة: ${file.vesselName}' : ''}'
            : (file.vesselName != null ? 'السفينة: ${file.vesselName}' : null),
      ),
      'STEP_07': (
        planned: file.cargoReadyDate,
        actual: null,
        done: file.packingListsData.isNotEmpty,
        note: file.packingListsData.isNotEmpty ? 'عدد قوائم التعبئة: ${file.packingListsData.length}' : null,
      ),
      'STEP_08_PO': (
        planned: null,
        actual: null,
        done: file.poNumber != null && file.poNumber!.trim().isNotEmpty,
        note: file.poNumber != null ? 'أمر الشراء: ${file.poNumber}' : null,
      ),
      'STEP_08_BL': (
        planned: null,
        actual: null,
        done: file.blNumber != null && file.blNumber!.trim().isNotEmpty,
        note: file.blNumber != null ? 'بوليصة الشحن: ${file.blNumber}' : null,
      ),
      'STEP_08_MATCH': (planned: null, actual: null, done: false, note: null),
      'STEP_08_COO': (planned: null, actual: null, done: false, note: null),
      'STEP_08_COC': (planned: null, actual: null, done: false, note: null),
      'STEP_09': (planned: null, actual: null, done: false, note: null),
      'STEP_10': (
        planned: null,
        actual: file.cargoxTransferredAt,
        done: file.cargoxEnvelopeId != null || file.cargoxTransferredAt != null,
        note: file.cargoxEnvelopeCode != null ? 'ظرف CargoX: ${file.cargoxEnvelopeCode}' : null,
      ),
      'STEP_11': (
        planned: null,
        actual: file.originalDocumentsReceivedAt,
        done: file.originalDocumentsStatus == 'FULLY_RECEIVED' || file.originalDocumentsStatus == 'FULLY_VERIFIED',
        note: file.originalDocumentsStatus != null ? 'حالة الأصول: ${file.originalDocumentsStatus}' : null,
      ),
      'STEP_12': (
        planned: null,
        actual: file.form4ReceivedDate ?? file.form4RequestDate,
        done: file.form4No != null && file.form4No!.trim().isNotEmpty,
        note: file.form4No != null ? 'نموذج 4: ${file.form4No}' : null,
      ),
      'STEP_13': (
        planned: file.requiredEta,
        actual: file.form46Date,
        done: file.form46No != null && file.form46No!.trim().isNotEmpty,
        note: file.form46No != null ? 'إقرار 46 ك.م: ${file.form46No}' : null,
      ),
      'STEP_14': (planned: null, actual: null, done: false, note: null),
      'STEP_15': (planned: null, actual: null, done: false, note: null),
      'STEP_16': (planned: null, actual: null, done: false, note: null),
      'STEP_17': (
        planned: null,
        actual: file.customsReleasedAt ?? file.customsDutyPaymentDate,
        done: file.customsReleasePermitNo != null || file.isCustomsReleased,
        note: file.customsReleasePermitNo != null ? 'إذن الإفراج: ${file.customsReleasePermitNo}' : null,
      ),
      'STEP_18': (
        planned: null,
        actual: file.inlandDepartureDate,
        done: file.inlandDepartureDate != null,
        note: file.targetFreeDays != null ? 'فترة السماح المستهدفة: ${file.targetFreeDays} يوم' : null,
      ),
      'STEP_19': (
        planned: null,
        actual: file.inlandActualArrivalDate,
        done: file.inlandActualArrivalDate != null,
        note: null,
      ),
      'STEP_20': (
        planned: null,
        actual: file.actualLandedCostCalculatedAt ?? file.financialSettlementDate,
        done: file.actualLandedCostTotalEgp > 0,
        note: file.financialSettlementStatus != null ? 'حالة التسوية: ${file.financialSettlementStatus}' : null,
      ),
      'STEP_21': (
        planned: null,
        actual: file.dossierExportedAt,
        done: file.status == 'Closed',
        note: file.status == 'Closed' ? 'الملف مغلق' : null,
      ),
    };

    return [
      for (var i = 0; i < _stageDefinitions.length; i++)
        () {
          final (code, name, phase) = _stageDefinitions[i];
          final v = values[code]!;
          final planned = _dateOnly(v.planned);
          final actual = _dateOnly(v.actual);
          final isSkipped = file.skippedStages.contains(code);
          final status = isSkipped
              ? 'متخطاة'
              : v.done
                  ? 'منجز'
                  : (file.currentStepCode == code ? 'قيد التنفيذ' : 'قيد الانتظار');
          return <String, dynamic>{
            'num': i + 1,
            'code': code,
            'name': name,
            'phase': phase,
            'planned': planned ?? _notAvailable,
            'actual': actual ?? _notAvailable,
            'variance': isSkipped ? '—' : _varianceFor(planned, actual),
            'status': status,
            'note': v.note ?? _notAvailable,
          };
        }(),
    ];
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);
    final effectiveTarget = targetFile ?? (files.isNotEmpty ? files.first : null);
    if (effectiveTarget == null) return const SizedBox.shrink();
    final stages = getTimelineStagesForFile(effectiveTarget);

    return Container(
      margin: const EdgeInsets.only(bottom: 20),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkCardBackground : Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.cobalt.withValues(alpha: 0.3)),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: isDark ? 0.2 : 0.03),
            blurRadius: 4,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Row(
                  children: [
                    Text(
                      isAr ? 'بيانات الجدول الزمني لشحنة: ' : 'Timeline data for: ',
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      ),
                    ),
                    Flexible(
                      child: CopyableText(
                        '${effectiveTarget.customFileNumber ?? effectiveTarget.importFileCode} (${effectiveTarget.companyName})',
                        showIcon: false,
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                          color: AppTheme.cobalt,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton.icon(
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppTheme.cobalt,
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
                ),
                icon: const Icon(Icons.copy, size: 14, color: Colors.white),
                label: Text(
                  isAr ? 'نسخ الجدول الزمني' : 'Copy Timeline',
                  style: const TextStyle(fontSize: 11, color: Colors.white, fontWeight: FontWeight.bold),
                ),
                onPressed: () {
                  final headers = [
                    'م',
                    'كود المرحلة',
                    'اسم المرحلة',
                    'الحزمة',
                    'المخطط',
                    'الفعلي',
                    'الفارق',
                    'الحالة',
                    'الملاحظات التشغيلية',
                  ];
                  final rows = stages.map((s) => [
                    s['num'].toString(),
                    s['code'].toString(),
                    s['name'].toString(),
                    s['phase'].toString(),
                    s['planned'].toString(),
                    s['actual'].toString(),
                    s['variance'].toString(),
                    s['status'].toString(),
                    s['note'].toString(),
                  ]).toList();

                  TableCopyHelper.copyTable(
                    context,
                    headers,
                    rows,
                    customMessage: isAr ? 'تم نسخ الجدول الزمني (25 مرحلة) بنجاح' : 'Timeline table copied successfully',
                  );
                },
              ),
            ],
          ),
          const SizedBox(height: 12),
          SelectionArea(
            child: LayoutBuilder(
              builder: (context, constraints) => SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: ConstrainedBox(
                  constraints: BoxConstraints(minWidth: constraints.maxWidth),
                  child: DataTable(
                    headingRowColor: WidgetStateProperty.all(isDark ? AppTheme.darkCardBackground : AppTheme.charcoal.withValues(alpha: 0.06)),
                    headingTextStyle: TextStyle(color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal, fontWeight: FontWeight.bold, fontSize: headerFontSize),
                    headingRowHeight: density.tableHeadingHeight,
                    dataRowMinHeight: density.tableRowHeight,
                    dataRowMaxHeight: density.tableRowHeight + 8,
                    columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                    horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                    columns: [
                      DataColumn(label: Text(isAr ? 'م' : '#')),
                      DataColumn(label: Text(isAr ? 'كود المرحلة' : 'Code')),
                      DataColumn(label: Text(isAr ? 'المرحلة الإجرائية' : 'Stage')),
                      DataColumn(label: Text(isAr ? 'الحزمة' : 'Phase')),
                      DataColumn(label: Text(isAr ? 'التاريخ المخطط' : 'Planned')),
                      DataColumn(label: Text(isAr ? 'التاريخ الفعلي' : 'Actual')),
                      DataColumn(label: Text(isAr ? 'الفارق' : 'Variance')),
                      DataColumn(label: Text(isAr ? 'الحالة' : 'Status')),
                      DataColumn(label: Text(isAr ? 'الملاحظات التشغيلية والتوجيهات الحتمية' : 'Operational Notes')),
                    ],
                    rows: stages.map((s) {
                      final isDone = s['status'] == 'منجز';
                      final isCurrent = s['status'] == 'قيد التنفيذ';
                      final statusColor = isDone ? AppTheme.emerald : (isCurrent ? Colors.orange.shade800 : Colors.grey);
                      return DataRow(
                        cells: [
                          DataCell(Text(s['num'].toString(), style: TextStyle(fontSize: cellFontSize))),
                          DataCell(Text(s['code'].toString(), style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.bold))),
                          DataCell(Text(s['name'].toString(), style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.w600))),
                          DataCell(Text(s['phase'].toString(), style: TextStyle(fontSize: cellFontSize))),
                          DataCell(Text(s['planned'].toString(), style: TextStyle(fontSize: cellFontSize))),
                          DataCell(Text(s['actual'].toString(), style: TextStyle(fontSize: cellFontSize, fontWeight: isDone ? FontWeight.bold : FontWeight.normal))),
                          DataCell(Text(
                            s['variance'].toString(),
                            style: TextStyle(
                              fontSize: cellFontSize,
                              color: s['variance'] == 'في الموعد'
                                  ? AppTheme.emerald
                                  : (s['variance'] == _notAvailable ? Colors.grey : Colors.red.shade700),
                            ),
                          )),
                          DataCell(
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                              decoration: BoxDecoration(
                                color: statusColor.withValues(alpha: 0.12),
                                borderRadius: BorderRadius.circular(4),
                                border: Border.all(color: statusColor.withValues(alpha: 0.5)),
                              ),
                              child: Text(s['status'].toString(), style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.bold, color: statusColor)),
                            ),
                          ),
                          DataCell(
                            SizedBox(
                              width: 340,
                              child: Text(
                                s['note'].toString(),
                                style: TextStyle(fontSize: cellFontSize, color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal, fontStyle: FontStyle.italic),
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                          ),
                        ],
                      );
                    }).toList(),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Standalone dialog presenting the 25-stage lifecycle timeline comparison.
class ImportFilesTimelineDialog extends StatelessWidget {
  final ImportFileModel file;
  final List<ImportFileModel>? allFiles;

  const ImportFilesTimelineDialog({
    super.key,
    required this.file,
    this.allFiles,
  });

  static Future<void> show(
    BuildContext context, {
    required ImportFileModel file,
    List<ImportFileModel>? allFiles,
  }) {
    return showDialog(
      context: context,
      builder: (ctx) => ImportFilesTimelineDialog(
        file: file,
        allFiles: allFiles,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final l = AppLocalizations.of(context);

    return Dialog(
      backgroundColor: isDark ? AppTheme.darkCardBackground : Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: isDark ? AppTheme.darkBorder : Colors.transparent),
      ),
      child: SelectionArea(
        child: Container(
          width: MediaQuery.of(context).size.width * 0.90,
          height: MediaQuery.of(context).size.height * 0.85,
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Header
              Row(
                children: [
                  const Icon(Icons.timeline_outlined, color: AppTheme.cobalt, size: 26),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      isAr
                          ? '⏱️ الجدول الزمني ومراحل دورة حياة الشحنة (25 مرحلة)'
                          : '⏱️ Shipment 25-Stage Lifecycle Timeline',
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        fontSize: 17,
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      ),
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close),
                    tooltip: l.close,
                    onPressed: () => Navigator.of(context).pop(),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              // Body Matrix
              Expanded(
                child: SingleChildScrollView(
                  child: ImportFilesTimelineMatrixSection(
                    files: allFiles ?? [file],
                    targetFile: file,
                  ),
                ),
              ),
              const SizedBox(height: 12),
              // Footer
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  OutlinedButton(
                    onPressed: () => Navigator.of(context).pop(),
                    child: Text(l.close),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
