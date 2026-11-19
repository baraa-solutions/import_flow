import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/dedicated_stage_scaffold.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../providers/import_documentation_provider.dart';
import '../widgets/draft_bl_review_tab.dart';
import '../widgets/formal_letter_generator_dialog.dart';
import '../widgets/search_and_clone_draft_bl_dialog.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../widgets/idoc_ui.dart';

/// Stage 2 of Draft Documents: Draft B/L Review & Approval Screen (Full-Width View)
/// Enhanced in WP-2A with Optional Maritime Transit & Issuance details:
/// - Shipped On-Board Date (تاريخ الشحن على المتن)
/// - B/L Issue Date (تاريخ إصدار البوليصة)
/// - B/L Issue Place (مكان إصدار البوليصة)
/// - Pre-Carriage By (وسيلة النقل الداخلي المبدئي)
/// - Final Destination (الوجهة النهائية)
class DraftBLReviewScreen extends ConsumerStatefulWidget {
  final int? initialImportFileId;

  const DraftBLReviewScreen({
    super.key,
    this.initialImportFileId,
  });

  @override
  ConsumerState<DraftBLReviewScreen> createState() => _DraftBLReviewScreenState();
}

class _DraftBLReviewScreenState extends ConsumerState<DraftBLReviewScreen> {
  int? _selectedImportFileId;
  bool _showMaritimeDetailsPanel = false;

  // Optional Maritime transit controllers (WP-2A)
  final _onBoardDateCtrl = TextEditingController();
  final _issueDateCtrl = TextEditingController();
  final _issuePlaceCtrl = TextEditingController();
  final _preCarriageCtrl = TextEditingController();
  final _finalDestCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _selectedImportFileId = widget.initialImportFileId;
    Future.microtask(() => _refreshData());
  }

  @override
  void didUpdateWidget(covariant DraftBLReviewScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initialImportFileId != widget.initialImportFileId && widget.initialImportFileId != null) {
      setState(() {
        _selectedImportFileId = widget.initialImportFileId;
      });
    }
  }

  @override
  void dispose() {
    _onBoardDateCtrl.dispose();
    _issueDateCtrl.dispose();
    _issuePlaceCtrl.dispose();
    _preCarriageCtrl.dispose();
    _finalDestCtrl.dispose();
    super.dispose();
  }

  Future<void> _refreshData() async {
    if (!ref.read(importFilesProvider).isLoading) {
      await ref.read(importFilesProvider.notifier).fetchImportFiles();
    }
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    if (_selectedImportFileId == null && files.isNotEmpty && mounted) {
      setState(() {
        _selectedImportFileId = files.first.importFileId;
      });
    }
    _syncMaritimeFieldsFromActiveReview();
  }

  void _syncMaritimeFieldsFromActiveReview() {
    final allReviews = ref.read(draftBLReviewsProvider).valueOrNull ?? [];
    if (_selectedImportFileId == null || allReviews.isEmpty) return;
    final matching = allReviews.where((r) => r.importFileId == _selectedImportFileId).toList();
    if (matching.isNotEmpty) {
      final active = matching.first;
      final draftData = active.draftExtractedData ?? {};
      final sysData = active.systemDataSnapshot ?? {};

      if (_onBoardDateCtrl.text.isEmpty) {
        _onBoardDateCtrl.text = draftData['shipped_on_board_date']?.toString() ??
            draftData['on_board_date']?.toString() ??
            sysData['shipped_on_board_date']?.toString() ??
            '';
      }
      if (_issueDateCtrl.text.isEmpty) {
        _issueDateCtrl.text = draftData['bl_issue_date']?.toString() ??
            sysData['bl_issue_date']?.toString() ??
            '';
      }
      if (_issuePlaceCtrl.text.isEmpty) {
        _issuePlaceCtrl.text = draftData['bl_issue_place']?.toString() ??
            sysData['bl_issue_place']?.toString() ??
            '';
      }
      if (_preCarriageCtrl.text.isEmpty) {
        _preCarriageCtrl.text = draftData['pre_carriage_by']?.toString() ??
            sysData['pre_carriage_by']?.toString() ??
            '';
      }
      if (_finalDestCtrl.text.isEmpty) {
        _finalDestCtrl.text = draftData['final_destination']?.toString() ??
            sysData['final_destination']?.toString() ??
            '';
      }
    }
  }

  void _openSearchAndCloneDialog() {
    final allReviews = ref.read(draftBLReviewsProvider).valueOrNull ?? [];
    showDialog(
      context: context,
      builder: (ctx) => SearchAndCloneDraftBlDialog(
        reviews: allReviews,
        onSelectReview: (r) {
          setState(() {
            _selectedImportFileId = r.importFileId ?? _selectedImportFileId;
          });
          _syncMaritimeFieldsFromActiveReview();
        },
      ),
    );
  }

  void _openMaritimeDetailsDialog() {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    showDialog(
      context: context,
      builder: (dCtx) {
        return SelectionArea(
          child: AlertDialog(
            title: Row(
              children: [
                const Icon(Icons.sailing, color: AppTheme.emerald),
                const SizedBox(width: 8),
                Text(
                  isAr ? 'بيانات الشحن والتوثيق الإضافية (اختياري)' : 'Additional Maritime & Issuance Details (Optional)',
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                ),
              ],
            ),
            content: SizedBox(
              width: 580,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      isAr
                          ? 'كافة الحقول التالية اختيارية وتقبل تركها فارغة. يتم استخراجها تلقائياً من مسودة البوليصة.'
                          : 'All fields below are optional and accept blank values. Automatically extracted from draft B/L.',
                      style: TextStyle(fontSize: 12, color: AppTheme.textMutedOf(context)),
                    ),
                    const SizedBox(height: 16),
                    _buildFieldInput(
                      controller: _onBoardDateCtrl,
                      labelAr: 'تاريخ الشحن على المتن (Shipped On-Board Date)',
                      labelEn: 'Shipped On-Board Date',
                      hint: 'e.g. 2026-10-14, 14-OCT-2026, Oct.14,2026',
                      icon: Icons.event_available,
                    ),
                    const SizedBox(height: 12),
                    _buildFieldInput(
                      controller: _issueDateCtrl,
                      labelAr: 'تاريخ إصدار البوليصة (B/L Issue Date)',
                      labelEn: 'B/L Issue Date',
                      hint: 'e.g. 2026-10-14',
                      icon: Icons.calendar_today_outlined,
                    ),
                    const SizedBox(height: 12),
                    _buildFieldInput(
                      controller: _issuePlaceCtrl,
                      labelAr: 'مكان إصدار البوليصة (B/L Issue Place)',
                      labelEn: 'B/L Issue Place',
                      hint: 'e.g. Shanghai, Ningbo',
                      icon: Icons.location_city,
                    ),
                    const SizedBox(height: 12),
                    _buildFieldInput(
                      controller: _preCarriageCtrl,
                      labelAr: 'وسيلة النقل الداخلي المبدئي (Pre-Carriage By)',
                      labelEn: 'Pre-Carriage By',
                      hint: 'e.g. Truck, Inland Barge',
                      icon: Icons.local_shipping_outlined,
                    ),
                    const SizedBox(height: 12),
                    _buildFieldInput(
                      controller: _finalDestCtrl,
                      labelAr: 'الوجهة النهائية (Final Destination)',
                      labelEn: 'Final Destination',
                      hint: 'e.g. Cairo Dry Port, 6th of October',
                      icon: Icons.pin_drop_outlined,
                    ),
                  ],
                ),
              ),
            ),
            actions: [
              AppButton(
                label: isAr ? 'إغلاق' : 'Close',
                variant: AppButtonVariant.primary,
                onPressed: () => Navigator.pop(dCtx),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildFieldInput({
    required TextEditingController controller,
    required String labelAr,
    required String labelEn,
    required String hint,
    required IconData icon,
  }) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    return TextFormField(
      controller: controller,
      decoration: InputDecoration(
        labelText: isAr ? labelAr : labelEn,
        hintText: hint,
        prefixIcon: Icon(icon, size: 20, color: AppTheme.cobalt),
        border: const OutlineInputBorder(),
        helperText: isAr ? 'حقل اختياري (يقبل الفراغ)' : 'Optional field (blank accepted)',
        helperStyle: const TextStyle(fontSize: 10),
      ),
    );
  }

  Widget _buildMaritimeDetailsTopBanner(bool isAr) {
    return Container(
      margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.white,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.borderOf(context)),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.04),
            blurRadius: 4,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: [
                  const Icon(Icons.sailing, color: AppTheme.emerald, size: 18),
                  const SizedBox(width: 8),
                  Text(
                    isAr ? 'بيانات الشحن والتوثيق الإضافية (اختياري)' : 'Additional Maritime & Issuance Details (Optional)',
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.textPrimary),
                  ),
                ],
              ),
              IconButton(
                icon: const Icon(Icons.close, size: 16),
                tooltip: isAr ? 'إخفاء' : 'Dismiss',
                onPressed: () => setState(() => _showMaritimeDetailsPanel = false),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 16,
            runSpacing: 10,
            children: [
              _buildReadOnlyBadge(
                Icons.event_available,
                isAr ? 'شحن على المتن' : 'On-Board Date',
                _onBoardDateCtrl.text.isNotEmpty ? _onBoardDateCtrl.text : (isAr ? 'غير محدد' : 'Not specified'),
              ),
              _buildReadOnlyBadge(
                Icons.calendar_today_outlined,
                isAr ? 'تاريخ الإصدار' : 'Issue Date',
                _issueDateCtrl.text.isNotEmpty ? _issueDateCtrl.text : (isAr ? 'غير محدد' : 'Not specified'),
              ),
              _buildReadOnlyBadge(
                Icons.location_city,
                isAr ? 'مكان الإصدار' : 'Issue Place',
                _issuePlaceCtrl.text.isNotEmpty ? _issuePlaceCtrl.text : (isAr ? 'غير محدد' : 'Not specified'),
              ),
              _buildReadOnlyBadge(
                Icons.local_shipping_outlined,
                isAr ? 'النقل المبدئي' : 'Pre-Carriage',
                _preCarriageCtrl.text.isNotEmpty ? _preCarriageCtrl.text : (isAr ? 'غير محدد' : 'Not specified'),
              ),
              _buildReadOnlyBadge(
                Icons.pin_drop_outlined,
                isAr ? 'الوجهة النهائية' : 'Final Destination',
                _finalDestCtrl.text.isNotEmpty ? _finalDestCtrl.text : (isAr ? 'غير محدد' : 'Not specified'),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildReadOnlyBadge(IconData icon, String label, String value) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 14, color: AppTheme.cobalt),
        const SizedBox(width: 4),
        Text('$label: ', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppTheme.textSecondary)),
        Text(value, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.textPrimary)),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return CallbackShortcuts(
      bindings: <ShortcutActivator, VoidCallback>{
        const SingleActivator(LogicalKeyboardKey.keyD, control: true): _openSearchAndCloneDialog,
      },
      child: Focus(
        autofocus: true,
        child: DedicatedStageScaffold(
          stageCode: 'STEP_08_BL',
          titleAr: 'مراجعة وتدقيق مسودة بوليصة الشحن (B/L)',
          titleEn: 'Draft B/L Review & Approval',
          headerIcon: Icons.assignment_turned_in_outlined,
          headerColor: AppTheme.emerald,
          selectedImportFileId: _selectedImportFileId,
          onShipmentStatusChanged: _refreshData,
          topBanner: _showMaritimeDetailsPanel ? _buildMaritimeDetailsTopBanner(isAr) : null,
          headerActions: [
            IconButton(
              key: const Key('searchAndCloneDraftBlBtn'),
              icon: Icon(Icons.copy_all, color: AppTheme.white, size: density.headerIconSize),
              tooltip: l.searchAndCloneDraftBlBtn,
              onPressed: _openSearchAndCloneDialog,
            ),
            IdocUi.fit(AppButton(
              key: const Key('maritimeDetailsBtn'),
              label: isAr ? 'بيانات الشحن الإضافية' : 'Maritime Details',
              icon: Icons.sailing,
              variant: AppButtonVariant.secondary,
              onPressed: _openMaritimeDetailsDialog,
            )),
            const SizedBox(width: 6),
            IconButton(
              icon: Icon(
                _showMaritimeDetailsPanel ? Icons.info : Icons.info_outline,
                color: AppTheme.white,
                size: density.headerIconSize,
              ),
              tooltip: isAr ? 'عرض/إخفاء ملخص بيانات الشحن' : 'Toggle Maritime Summary Banner',
              onPressed: () => setState(() => _showMaritimeDetailsPanel = !_showMaritimeDetailsPanel),
            ),
            IdocUi.fit(AppButton(
              label: l.formalLetterDialogTitle,
              icon: Icons.description,
              variant: AppButtonVariant.secondary,
              onPressed: () => FormalLetterGeneratorDialog.show(context, importFileId: _selectedImportFileId),
            )),
            const SizedBox(width: 8),
            IconButton(
              icon: Icon(Icons.refresh, color: AppTheme.white, size: density.headerIconSize),
              tooltip: l.refresh,
              onPressed: _refreshData,
            ),
          ],
          body: SelectionArea(
            child: DraftBLReviewTab(
              initialImportFileId: _selectedImportFileId,
            ),
          ),
        ),
      ),
    );
  }
}
