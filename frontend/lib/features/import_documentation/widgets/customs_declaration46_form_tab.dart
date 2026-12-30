import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/stored_text.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/app_format.dart';
import '../../customs_tariff/models/customs_tariff_model.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/customs_declaration_assessment.dart';
import '../services/customs_declaration46_calculator.dart';
import 'customs_declaration46/declaration46_calculation_helper.dart';
import 'customs_declaration46/declaration46_form_controllers.dart';
import 'customs_declaration46/declaration46_form_service.dart';
import 'customs_declaration46/declaration46_save_delegate.dart';
import 'customs_declaration46_form_sections.dart';
import 'customs_declaration46_study_loader.dart';

class CustomsDeclaration46FormTab extends ConsumerStatefulWidget {
  final int? initialImportFileId;
  final CustomsDeclarationAssessment? clonedAssessment;
  final VoidCallback onSaved;
  final VoidCallback onSwitchToRegistry;
  final VoidCallback onOpenSearchAndClone;
  final VoidCallback onRefresh;
  final ValueChanged<bool>? onDirtyChanged;

  const CustomsDeclaration46FormTab({
    super.key, this.initialImportFileId, this.clonedAssessment,
    required this.onSaved, required this.onSwitchToRegistry,
    required this.onOpenSearchAndClone, required this.onRefresh,
    this.onDirtyChanged,
  });

  @override
  ConsumerState<CustomsDeclaration46FormTab> createState() => _CustomsDeclaration46FormTabState();
}

class _CustomsDeclaration46FormTabState extends ConsumerState<CustomsDeclaration46FormTab> {
  final _declarationFormKey = GlobalKey<FormState>();
  final _c = Declaration46FormControllers();
  bool _isDirty = false;

  int? _selectedImportFileId;
  DateTime _declarationDate = DateTime.now();
  String? _selectedOffice;
  String? _selectedChannel;

  List<CustomsTariffModel> _matchedTariffs = [];
  bool _hasExemption = false;
  double? _appliedDutyRate;
  List<String> _figuresMissing = const [];
  List<Map<String, dynamic>> _regulatoryApprovals = [];
  bool _isSavingDeclaration = false;
  Form46Figures? _studyFigures;
  int _revisedCalcSeq = 0;
  int _studyCalcSeq = 0;
  bool _revisedIsLocalEstimate = false;
  String? _revisedFxRateNote;
  String? _existingActualDutySource;

  String get _miss => context.l10n.idocBMissing;

  void _setDirty(bool dirty) {
    if (_isDirty != dirty && mounted) {
      setState(() => _isDirty = dirty);
      if (widget.onDirtyChanged != null) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) {
            widget.onDirtyChanged?.call(dirty);
          }
        });
      }
    }
  }

  @override
  void initState() {
    super.initState();
    _c.attachListeners(() {
      if (!_isDirty && mounted) _setDirty(true);
    });

    _selectedImportFileId = widget.initialImportFileId;
    if (widget.clonedAssessment != null) {
      _applyClonedAssessment(widget.clonedAssessment!);
    } else if (_selectedImportFileId != null) {
      Future.microtask(() => _onImportFileSelected(_selectedImportFileId));
    }
  }

  @override
  void didUpdateWidget(CustomsDeclaration46FormTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.clonedAssessment != oldWidget.clonedAssessment && widget.clonedAssessment != null) {
      _applyClonedAssessment(widget.clonedAssessment!);
    } else if (widget.initialImportFileId != oldWidget.initialImportFileId && widget.initialImportFileId != null) {
      _onImportFileSelected(widget.initialImportFileId);
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  void _applyClonedAssessment(CustomsDeclarationAssessment a) {
    final res = CustomsDeclaration46FormService.loadClonedAssessment(ref, a);
    setState(() {
      if (res.matchedFileId != null) _selectedImportFileId = res.matchedFileId;
      _applyFormData(res.data);
      _c.notesCtrl.text = storedText.idocBCloneDeclNote(a.declarationNo);
    });
  }

  void _applyFormData(Form46LoadedData data) {
    _studyFigures = data.figures;
    _declarationDate = data.declarationDate;
    if (data.selectedOffice != null) _selectedOffice = data.selectedOffice;
    if (data.selectedChannel != null) _selectedChannel = data.selectedChannel;
    _matchedTariffs = data.matchedTariffs;
    _appliedDutyRate = data.appliedDutyRate;
    _figuresMissing = data.figuresMissing;
    _hasExemption = data.hasExemption;
    _regulatoryApprovals = data.regulatoryApprovals;
    _revisedIsLocalEstimate = data.revisedIsLocalEstimate;
    _revisedFxRateNote = null;
    _existingActualDutySource = data.actualDutySource;
    _c.applyFormData(data);
  }

  void _onImportFileSelected(int? fileId) {
    setState(() => _selectedImportFileId = fileId);
    if (fileId == null) {
      ++_studyCalcSeq;
      _declarationDate = DateTime.now();
      _c.clearForEmptyFile(_declarationDate);
      setState(() {
        _studyFigures = null; _matchedTariffs = []; _regulatoryApprovals = [];
        _hasExemption = false; _appliedDutyRate = null; _figuresMissing = const [];
        _revisedIsLocalEstimate = false;
        _revisedFxRateNote = null;
        _existingActualDutySource = null;
      });
      return;
    }
    final data = CustomsDeclaration46FormService.loadForFile(ref, fileId);
    setState(() => _applyFormData(data));
    _resolveStudyFromEngine(fileId, data);
  }

  Future<void> _resolveStudyFromEngine(int fileId, Form46LoadedData baseData) async {
    final seq = ++_studyCalcSeq;
    // Resolve dated customs FX rate for the declaration date rather than latest rate.
    final datedRate = await fetchDatedCustomsRateForFile(
      ref,
      fileId,
      declarationDate: baseData.declarationDate,
    );
    if (!mounted || seq != _studyCalcSeq || _selectedImportFileId != fileId) return;

    Form46Figures? effectiveBaseline = baseData.figures;
    if (datedRate != null) {
      effectiveBaseline = copyForm46FiguresWithRate(baseData.figures, datedRate);
      setState(() {
        _studyFigures = effectiveBaseline;
        if (baseData.revisedExchangeRate == null) {
          _c.revisedFxRateCtrl.text = AppFormat.rateInput(datedRate);
        }
        _figuresMissing = _figuresMissing.where((m) => m != 'fx_rate').toList();
      });
    }

    if (baseData.figures?.totalDutiesEgp != null) return;

    final engineFigures = await CustomsDeclaration46FormService.resolveStudyFromEngine(
      ref,
      fileId,
      declarationDate: baseData.declarationDate,
      baseline: effectiveBaseline,
    );
    if (!mounted || seq != _studyCalcSeq || _selectedImportFileId != fileId) return;
    if (engineFigures == null || engineFigures.totalDutiesEgp == null) return;
    setState(() {
      _studyFigures = engineFigures;
      _figuresMissing = const [];
      _c.customsValueEgpCtrl.text = engineFigures.cifEgp?.toStringAsFixed(2) ?? '';
      _c.importDutyEgpCtrl.text = engineFigures.importDutyEgp?.toStringAsFixed(2) ?? '';
      _c.vatEgpCtrl.text = engineFigures.vatEgp?.toStringAsFixed(2) ?? '';
      _c.otherFeesEgpCtrl.text = engineFigures.otherFeesEgp?.toStringAsFixed(2) ?? '';
      _c.totalDutyAndTaxesCtrl.text = engineFigures.totalDutiesEgp?.toStringAsFixed(2) ?? '';
    });
  }

  Future<void> _recalculateRevisedEstimate() async {
    final parsedRevisedFx = double.tryParse(_c.revisedFxRateCtrl.text);
    final effectiveFallbackFx = (parsedRevisedFx != null && parsedRevisedFx > 0)
        ? parsedRevisedFx
        : _studyFigures?.exchangeRate;
    if (effectiveFallbackFx == null || effectiveFallbackFx <= 0) {
      ++_revisedCalcSeq;
      setState(() {
        _revisedIsLocalEstimate = false;
        _c.revisedCifCtrl.clear();
        _c.revisedDutyCtrl.clear();
        _c.revisedVatCtrl.clear();
        _c.revisedOtherFeesCtrl.clear();
        _c.revisedTotalDutiesCtrl.clear();
      });
      return;
    }

    final seq = ++_revisedCalcSeq;
    final res = await Declaration46CalculationHelper.resolveRevisedForForm(
      ref: ref,
      controllers: _c,
      matchedTariffs: _matchedTariffs,
      declarationDate: _declarationDate,
      fobForeign: _studyFigures?.fobForeign ?? 0.0,
      fallbackFxRate: effectiveFallbackFx,
      appliedDutyRate: _appliedDutyRate,
    );
    if (!mounted || seq != _revisedCalcSeq) return;

    setState(() {
      _revisedIsLocalEstimate = res.isLocalEstimate;
      _c.revisedCifCtrl.text = res.cif.toStringAsFixed(2);
      _c.revisedDutyCtrl.text = res.duty.toStringAsFixed(2);
      _c.revisedVatCtrl.text = res.vat.toStringAsFixed(2);
      _c.revisedOtherFeesCtrl.text = res.other.toStringAsFixed(2);
      _c.revisedTotalDutiesCtrl.text = res.total.toStringAsFixed(2);
    });
    _setDirty(true);
  }

  void _recalculateActualTotal() {
    final duty = double.tryParse(_c.actualDutyCtrl.text) ?? 0.0;
    final vat = double.tryParse(_c.actualVatCtrl.text) ?? 0.0;
    final other = double.tryParse(_c.actualOtherFeesCtrl.text) ?? 0.0;
    setState(() {
      _c.actualTotalDutiesCtrl.text = (duty + vat + other).toStringAsFixed(2);
    });
    _setDirty(true);
  }

  void _onNafezaDataExtracted(Map<String, dynamic> ext) {
    setState(() {
      Declaration46CalculationHelper.applyNafezaExtractedData(ext: ext, controllers: _c);
    });
    ScaffoldMessenger.of(context).showSnackBar(
      AppTheme.snackBar(context, context.l10n.customsClearanceExtractNafezaSuccess, severity: AppSeverity.success),
    );
  }

  bool _isVarianceOver10() {
    return Declaration46CalculationHelper.isVarianceOver10(
      studyTot: double.tryParse(_c.totalDutyAndTaxesCtrl.text),
      revisedTot: double.tryParse(_c.revisedTotalDutiesCtrl.text),
      actualTot: double.tryParse(_c.actualTotalDutiesCtrl.text),
    );
  }

  Future<void> _selectSubmissionDate() async {
    await Declaration46SaveDelegate.selectSubmissionDate(
      context: context,
      currentDate: _declarationDate,
      onDatePicked: (picked) async {
        final selectedFileId = _selectedImportFileId;
        final isAr = context.l10n.isArabic;
        setState(() {
          _declarationDate = picked;
          _c.submissionDateCtrl.text = picked.toIso8601String().substring(0, 10);
          _revisedFxRateNote = null;
        });
        final fx = await fetchRevisedFxForPickedDate(
          ref,
          selectedFileId: selectedFileId,
          picked: picked,
          isAr: isAr,
        );
        if (fx != null &&
            mounted &&
            _selectedImportFileId == selectedFileId &&
            _declarationDate == picked) {
          setState(() {
            _c.revisedFxRateCtrl.text = AppFormat.rateInput(fx.rate);
            _revisedFxRateNote = fx.note;
          });
          _recalculateRevisedEstimate();
        }
      },
    );
  }

  Future<void> _saveDeclaration46(AppLocalizations l) async {
    setState(() => _isSavingDeclaration = true);
    final ok = await Declaration46SaveDelegate.saveDeclaration46(
      context: context,
      ref: ref,
      l: l,
      formKey: _declarationFormKey,
      controllers: _c,
      selectedImportFileId: _selectedImportFileId,
      selectedOffice: _selectedOffice,
      selectedChannel: _selectedChannel,
      declarationDate: _declarationDate,
      matchedTariffs: _matchedTariffs,
      studyFigures: _studyFigures,
      revisedIsLocalEstimate: _revisedIsLocalEstimate,
      existingActualDutySource: _existingActualDutySource,
    );
    if (mounted) {
      setState(() => _isSavingDeclaration = false);
      if (ok) widget.onSaved();
    }
  }

  void _copyDeclarationAsTsv(AppLocalizations l) =>
      CustomsDeclaration46FormService.copyDeclarationAsTsv(
        context: context, ref: ref, l: l, importFileId: _selectedImportFileId,
        declaration46No: _c.declaration46NoCtrl.text, submissionDate: _c.submissionDateCtrl.text,
        acidNumber: _c.acidNumberCtrl.text, form4Number: _c.form4NumberCtrl.text,
        blNumber: _c.blNumberCtrl.text, selectedOffice: _selectedOffice,
        selectedChannel: _selectedChannel, cifTotal: _c.customsValueEgpCtrl.text,
        dutyRate: _c.importDutyEgpCtrl.text, vatRate: _c.vatEgpCtrl.text,
        totalDuties: _c.totalDutyAndTaxesCtrl.text, hasExemption: _hasExemption,
        appliedDutyRate: _appliedDutyRate, miss: _miss,
      );

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final importFiles = ref.watch(importFilesProvider).valueOrNull ?? [];
    final currentFile = importFiles.where((f) => f.importFileId == _selectedImportFileId).firstOrNull;
    final over10 = _isVarianceOver10();

    return SelectionArea(
      child: Form(
        key: _declarationFormKey,
        child: LayoutBuilder(
          builder: (context, constraints) {
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Declaration46HeaderAndAttributes(
                  controllers: _c,
                  selectedImportFileId: _selectedImportFileId,
                  importFiles: importFiles,
                  selectedOffice: _selectedOffice,
                  selectedChannel: _selectedChannel,
                  figuresMissing: _figuresMissing,
                  maxWidth: constraints.maxWidth,
                  onImportFileSelected: _onImportFileSelected,
                  onOpenSearchAndClone: widget.onOpenSearchAndClone,
                  onOfficeChanged: (val) {
                    if (val != null) setState(() => _selectedOffice = val);
                  },
                  onChannelChanged: (val) {
                    if (val != null) setState(() => _selectedChannel = val);
                  },
                  onSelectDate: _selectSubmissionDate,
                ),
                const SizedBox(height: 16),
                Declaration46ComparisonAndActions(
                  controllers: _c,
                  selectedImportFileId: _selectedImportFileId,
                  currentFile: currentFile,
                  studyFigures: _studyFigures,
                  matchedTariffs: _matchedTariffs,
                  selectedOffice: _selectedOffice,
                  selectedChannel: _selectedChannel,
                  hasExemption: _hasExemption,
                  appliedDutyRate: _appliedDutyRate,
                  regulatoryApprovals: _regulatoryApprovals,
                  over10: over10,
                  miss: _miss,
                  revisedIsLocalEstimate: _revisedIsLocalEstimate,
                  revisedFxRateNote: _revisedFxRateNote,
                  isSavingDeclaration: _isSavingDeclaration,
                  onRevisedVariableChanged: _recalculateRevisedEstimate,
                  onActualComponentChanged: _recalculateActualTotal,
                  onNafezaDataExtracted: _onNafezaDataExtracted,
                  onSave: () => _saveDeclaration46(l),
                  onCopyTsv: () => _copyDeclarationAsTsv(l),
                  onOpenSearchAndClone: widget.onOpenSearchAndClone,
                ),
              ],
            );
          },
        ),
      ),
    );
  }
}
