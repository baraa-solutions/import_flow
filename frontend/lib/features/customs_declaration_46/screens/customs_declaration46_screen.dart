import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/widgets.dart';
import '../../customs_clearance/providers/customs_clearance_provider.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../l10n/valuation_uplift_l10n.dart';
import '../widgets/valuation_uplift_card.dart';

/// 🏛️ Customs Declaration 46 Screen — ImportFlow ERP (EPIC-CUST-VAL)
///
/// Features registration of Form 46 K.M, integration with Nafeza MTS,
/// and live Valuation Uplift comparison (Commercial CIF vs Accepted Customs CIF).
class CustomsDeclaration46Screen extends ConsumerStatefulWidget {
  final int? initialImportFileId;
  final int initialSubTab;

  const CustomsDeclaration46Screen({
    super.key,
    this.initialImportFileId,
    this.initialSubTab = 0,
  });

  @override
  ConsumerState<CustomsDeclaration46Screen> createState() =>
      _CustomsDeclaration46ScreenState();
}

class _CustomsDeclaration46ScreenState
    extends ConsumerState<CustomsDeclaration46Screen> {
  final _formKey = GlobalKey<FormState>();

  late TextEditingController _declaration46NoController;
  late TextEditingController _mtsCertController;
  late TextEditingController _customsOfficeController;
  late TextEditingController _commercialCifController;
  late TextEditingController _assessedCifController;
  late TextEditingController _upliftReasonController;
  late TextEditingController _exchangeRateController;

  bool _isValuationUplifted = false;
  double _commercialCifEgp = 0.0;
  double _assessedCifEgp = 0.0;
  double _customsExchangeRate = 50.0;
  final bool _isSaving = false;

  @override
  void initState() {
    super.initState();
    _declaration46NoController = TextEditingController();
    _mtsCertController = TextEditingController();
    _customsOfficeController = TextEditingController(text: 'Alexandria Port Customs');
    _commercialCifController = TextEditingController(text: '0.00');
    _assessedCifController = TextEditingController(text: '0.00');
    _upliftReasonController = TextEditingController();
    _exchangeRateController = TextEditingController(text: '50.00');

    Future.microtask(() {
      _loadInitialData();
    });
  }

  @override
  void dispose() {
    _declaration46NoController.dispose();
    _mtsCertController.dispose();
    _customsOfficeController.dispose();
    _commercialCifController.dispose();
    _assessedCifController.dispose();
    _upliftReasonController.dispose();
    _exchangeRateController.dispose();
    super.dispose();
  }

  void _loadInitialData() {
    ref.read(importFilesProvider.notifier).fetchImportFiles();
    ref.read(customsClearanceProvider.notifier).fetchRecords();
  }

  void _onValuesChanged() {
    final comm = double.tryParse(_commercialCifController.text.replaceAll(',', '')) ?? 0.0;
    final assess = double.tryParse(_assessedCifController.text.replaceAll(',', '')) ?? 0.0;
    final rate = double.tryParse(_exchangeRateController.text.replaceAll(',', '')) ?? 50.0;

    setState(() {
      _commercialCifEgp = comm;
      _assessedCifEgp = assess;
      _customsExchangeRate = rate > 0 ? rate : 50.0;
      if (_assessedCifEgp > _commercialCifEgp && _commercialCifEgp > 0) {
        _isValuationUplifted = true;
      }
    });
  }

  Future<void> _saveDeclaration() async {
    if (!mounted) return;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    ScaffoldMessenger.of(context).showSnackBar(
      AppTheme.snackBar(
        context,
        isArabic
            ? 'هذه نسخة أرشيفية للمعاينة فقط ولا تحفظ بيانات — استخدم شاشة إقرار 46 الرسمية بالمرحلة 8'
            : 'Archived preview screen only — no data is persisted. Use Phase 8 Customs Declaration 46 screen.',
        severity: AppSeverity.warning,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final density = ref.watch(displayDensityProvider);

    final commUsd = _customsExchangeRate > 0 ? _commercialCifEgp / _customsExchangeRate : 0.0;
    final assessUsd = _customsExchangeRate > 0 ? _assessedCifEgp / _customsExchangeRate : 0.0;
    final upliftAmount = (_assessedCifEgp > _commercialCifEgp)
        ? (_assessedCifEgp - _commercialCifEgp)
        : 0.0;

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAlt,
        appBar: AppBar(
          title: Text(
            l.customsDeclaration46Title,
            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 18),
          ),
          backgroundColor: AppTheme.sorourNavy,
          foregroundColor: Colors.white,
          elevation: 0,
          actions: [
            IconButton(
              icon: const Icon(Icons.refresh),
              onPressed: _loadInitialData,
            ),
          ],
        ),
        body: Column(
          children: [
            const IntegrationPendingBanner(
              messageAr:
                  'نسخة أرشيفية للمعاينة فقط — هذا النموذج لا يحفظ بيانات في قاعدة البيانات. استخدم شاشة إقرار 46 الرسمية في المرحلة 8.',
              messageEn:
                  'Archived preview only — this form does not persist to the database. Use the official Phase 8 Declaration 46 screen.',
            ),
            Expanded(
              child: SingleChildScrollView(
                padding: density.contentPadding,
                child: Form(
                  key: _formKey,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                // Integrated Valuation Uplift Comparison Card
                ValuationUpliftCard(
                  commercialCifEgp: _commercialCifEgp,
                  customsAssessedCifEgp: _assessedCifEgp,
                  commercialCifUsd: commUsd,
                  customsAssessedCifUsd: assessUsd,
                  customsExchangeRate: _customsExchangeRate,
                  isValuationUplifted: _isValuationUplifted,
                  valuationUpliftAmountEgp: upliftAmount,
                  valuationUpliftReason: _upliftReasonController.text,
                  onRecompute: _onValuesChanged,
                ),
                SizedBox(height: density.byDensity(24.0, 16.0, 10.0)),

                // Form Details Card
                Container(
                  decoration: AppTheme.cardDecorationOf(context),
                  padding: density.contentPadding,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        l.customsDeclaration46Title,
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.bold,
                              color: AppTheme.sorourNavy,
                            ),
                      ),
                      const SizedBox(height: 16),

                      // Row 1: Declaration No & Date
                      LayoutBuilder(
                        builder: (context, constraints) {
                          final fields = [
                            CustomTextField(
                              controller: _declaration46NoController,
                              label: l.declarationNumberLabel,
                              isRequired: true,
                              icon: Icons.numbers,
                              textDirection: TextDirection.ltr,
                            ),
                            CustomTextField(
                              controller: _mtsCertController,
                              label: l.mtsCertificateNumberLabel,
                              icon: Icons.assignment_turned_in_outlined,
                              textDirection: TextDirection.ltr,
                            ),
                            CustomTextField(
                              controller: _customsOfficeController,
                              label: l.customsOfficeLabel,
                              isRequired: true,
                              icon: Icons.location_on_outlined,
                            ),
                          ];
                          if (constraints.maxWidth < 760) {
                            return Column(
                              children: [
                                fields[0],
                                const SizedBox(height: 12),
                                fields[1],
                                const SizedBox(height: 12),
                                fields[2],
                              ],
                            );
                          }
                          return Row(
                            children: [
                              Expanded(child: fields[0]),
                              const SizedBox(width: 16),
                              Expanded(child: fields[1]),
                              const SizedBox(width: 16),
                              Expanded(child: fields[2]),
                            ],
                          );
                        },
                      ),
                      const SizedBox(height: 16),

                      // Row 2: Valuation CIF Inputs (Commercial vs Assessed) & Exchange Rate
                      LayoutBuilder(
                        builder: (context, constraints) {
                          final fields = [
                            CustomTextField(
                              controller: _commercialCifController,
                              label: l.commercialInvoiceCifLabel,
                              isRequired: true,
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              icon: Icons.shopping_bag_outlined,
                              textDirection: TextDirection.ltr,
                              validator: (val) {
                                if (val == null || val.isEmpty) return context.l10n.requiredField;
                                final d = double.tryParse(val.replaceAll(',', ''));
                                if (d == null || d <= 0) return context.l10n.requiredField;
                                return null;
                              },
                            ),
                            CustomTextField(
                              controller: _assessedCifController,
                              label: l.customsAssessedCifLabel,
                              isRequired: true,
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              icon: Icons.account_balance_outlined,
                              textDirection: TextDirection.ltr,
                              validator: (val) {
                                if (val == null || val.isEmpty) return context.l10n.requiredField;
                                final d = double.tryParse(val.replaceAll(',', ''));
                                if (d == null || d <= 0) return context.l10n.requiredField;
                                return null;
                              },
                            ),
                            CustomTextField(
                              controller: _exchangeRateController,
                              label: l.customsExchangeRate,
                              isRequired: true,
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              icon: Icons.currency_exchange,
                              textDirection: TextDirection.ltr,
                            ),
                          ];
                          if (constraints.maxWidth < 760) {
                            return Column(
                              children: [
                                fields[0],
                                const SizedBox(height: 12),
                                fields[1],
                                const SizedBox(height: 12),
                                fields[2],
                              ],
                            );
                          }
                          return Row(
                            children: [
                              Expanded(child: fields[0]),
                              const SizedBox(width: 16),
                              Expanded(child: fields[1]),
                              const SizedBox(width: 16),
                              Expanded(child: fields[2]),
                            ],
                          );
                        },
                      ),
                      const SizedBox(height: 16),

                      // Row 3: Uplift Reason & Toggle
                      LayoutBuilder(
                        builder: (context, constraints) {
                          final reasonField = CustomTextField(
                            controller: _upliftReasonController,
                            label: l.valuationReasonLabel,
                            icon: Icons.edit_note,
                            maxLines: 2,
                          );
                          final switchCard = Container(
                            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                            decoration: BoxDecoration(
                              color: AppTheme.surface,
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: AppTheme.border),
                            ),
                            child: Material(
                              type: MaterialType.transparency,
                              child: SwitchListTile(
                                contentPadding: EdgeInsets.zero,
                                title: Text(
                                  l.isValuationUpliftedSwitch,
                                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                                ),
                                value: _isValuationUplifted,
                                activeThumbColor: AppTheme.orange,
                                onChanged: (val) {
                                  setState(() => _isValuationUplifted = val);
                                },
                              ),
                            ),
                          );
                          if (constraints.maxWidth < 760) {
                            return Column(
                              children: [reasonField, const SizedBox(height: 12), switchCard],
                            );
                          }
                          return Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Expanded(flex: 2, child: reasonField),
                              const SizedBox(width: 16),
                              Expanded(flex: 1, child: switchCard),
                            ],
                          );
                        },
                      ),
                      const SizedBox(height: 24),

                      // Action Bar
                      Wrap(
                        alignment: WrapAlignment.end,
                        spacing: 12,
                        runSpacing: 8,
                        children: [
                          AppButton(
                            label: l.recalculateUpliftBtn,
                            variant: AppButtonVariant.secondary,
                            icon: Icons.refresh,
                            onPressed: _onValuesChanged,
                          ),
                          AppButton(
                            label: l.saveDeclarationBtn,
                            variant: AppButtonVariant.success,
                            icon: Icons.save,
                            isLoading: _isSaving,
                            onPressed: _saveDeclaration,
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                ],
              ),
            ),
          ),
        ),
          ],
        ),
      ),
    );
  }
}
