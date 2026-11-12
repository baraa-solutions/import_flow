import 'dart:async';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../models/master_item_model.dart';
import '../repositories/master_items_repository.dart';
import 'master_item_suggestion_tile.dart';

/// Reusable Master Item Autocomplete Field (MD-ITEM-001 / Task 14).
///
/// Complies with:
/// 1. Zero-Weight Rule: No data is loaded on initialization; queries are only
///    dispatched when the user types, throttled by a 300ms debounce.
/// 2. Backward Compatibility: Fully supports free-text / manual input for legacy
///    records not yet linked to the master catalog.
/// 3. Central Styling & Theme: Uses AppTheme tokens exclusively.
/// 4. Modular Decomposition: Suggestion tiles and overlay logic are extracted to
///    [MasterItemSuggestionsOverlay] to keep file size strictly under 350 lines.
class MasterItemAutocompleteField extends ConsumerStatefulWidget {
  final TextEditingController? controller;
  final String? initialValue;
  final String? labelText;
  final String? hintText;
  final bool isRequired;
  final bool enabled;
  final ValueChanged<MasterItemModel>? onItemSelected;
  final ValueChanged<String>? onChanged;
  final FormFieldValidator<String>? validator;
  final MasterItemModel? selectedItem;
  final VoidCallback? onCleared;

  const MasterItemAutocompleteField({
    super.key,
    this.controller,
    this.initialValue,
    this.labelText,
    this.hintText,
    this.isRequired = false,
    this.enabled = true,
    this.onItemSelected,
    this.onChanged,
    this.validator,
    this.selectedItem,
    this.onCleared,
  });

  @override
  ConsumerState<MasterItemAutocompleteField> createState() =>
      _MasterItemAutocompleteFieldState();
}

class _MasterItemAutocompleteFieldState
    extends ConsumerState<MasterItemAutocompleteField> {
  late final TextEditingController _controller;
  bool _ownsController = false;

  final FocusNode _focusNode = FocusNode();
  final LayerLink _layerLink = LayerLink();
  OverlayEntry? _overlayEntry;

  Timer? _debounceTimer;
  CancelToken? _cancelToken;

  List<MasterItemModel> _suggestions = const [];
  bool _isLoading = false;
  bool _hasSearched = false;
  MasterItemModel? _currentSelectedItem;

  @override
  void initState() {
    super.initState();
    if (widget.controller != null) {
      _controller = widget.controller!;
    } else {
      _ownsController = true;
      _controller = TextEditingController(text: widget.initialValue ?? '');
    }

    _currentSelectedItem = widget.selectedItem;
    _focusNode.addListener(_onFocusChanged);
  }

  @override
  void didUpdateWidget(covariant MasterItemAutocompleteField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.selectedItem != oldWidget.selectedItem) {
      _currentSelectedItem = widget.selectedItem;
    }
  }

  @override
  void dispose() {
    _debounceTimer?.cancel();
    _cancelToken?.cancel('field_disposed');
    _focusNode.removeListener(_onFocusChanged);
    _focusNode.dispose();
    _removeOverlay();
    if (_ownsController) {
      _controller.dispose();
    }
    super.dispose();
  }

  void _onFocusChanged() {
    if (!_focusNode.hasFocus) {
      _removeOverlay();
    }
  }

  void _onTextChanged(String query) {
    widget.onChanged?.call(query);

    // If query no longer matches selected item's code or description, clear link
    if (_currentSelectedItem != null &&
        query.trim() != _currentSelectedItem!.itemCode &&
        query.trim() != _currentSelectedItem!.descriptionAr) {
      setState(() {
        _currentSelectedItem = null;
      });
    }

    _debounceTimer?.cancel();

    final trimmed = query.trim();
    if (trimmed.isEmpty) {
      _removeOverlay();
      setState(() {
        _suggestions = const [];
        _isLoading = false;
        _hasSearched = false;
      });
      return;
    }

    // Zero-weight: 300ms debounce before any network activity
    _debounceTimer = Timer(const Duration(milliseconds: 300), () {
      _fetchSuggestions(trimmed);
    });
  }

  Future<void> _fetchSuggestions(String query) async {
    if (!mounted) return;

    setState(() {
      _isLoading = true;
      _hasSearched = true;
    });

    _showOverlay();

    _cancelToken?.cancel('new_search_query');
    _cancelToken = CancelToken();

    try {
      final repo = ref.read(masterItemsRepositoryProvider);
      final result = await repo.fetchMasterItems(
        search: query,
        limit: 8,
        cancelToken: _cancelToken,
      );

      if (!mounted) return;

      setState(() {
        _suggestions = result.items;
        _isLoading = false;
      });

      _overlayEntry?.markNeedsBuild();
    } catch (e) {
      if (e is DioException && CancelToken.isCancel(e)) {
        return;
      }
      if (!mounted) return;
      setState(() {
        _suggestions = const [];
        _isLoading = false;
      });
      _overlayEntry?.markNeedsBuild();
    }
  }

  void _selectItem(MasterItemModel item) {
    setState(() {
      _currentSelectedItem = item;
      _controller.text = item.itemCode;
    });
    _removeOverlay();
    _focusNode.unfocus();

    widget.onItemSelected?.call(item);
    widget.onChanged?.call(item.itemCode);
  }

  void _clearField() {
    setState(() {
      _controller.clear();
      _currentSelectedItem = null;
      _suggestions = const [];
      _isLoading = false;
      _hasSearched = false;
    });
    _removeOverlay();
    widget.onCleared?.call();
    widget.onChanged?.call('');
  }

  void _showOverlay() {
    if (_overlayEntry != null) {
      _overlayEntry!.markNeedsBuild();
      return;
    }

    final overlay = Overlay.maybeOf(context);
    if (overlay == null) return;

    final entry = MasterItemSuggestionsOverlay.createEntry(
      context: context,
      layerLink: _layerLink,
      widthProvider: _getRenderBoxWidth,
      isLoadingProvider: () => _isLoading,
      hasSearchedProvider: () => _hasSearched,
      suggestionsProvider: () => _suggestions,
      selectedItemProvider: () => _currentSelectedItem,
      onItemSelected: _selectItem,
      onDismiss: _removeOverlay,
    );

    _overlayEntry = entry;
    overlay.insert(entry);
  }

  void _removeOverlay() {
    _overlayEntry?.remove();
    _overlayEntry = null;
  }

  double _getRenderBoxWidth() {
    final renderBox = context.findRenderObject() as RenderBox?;
    return renderBox?.size.width ?? 320.0;
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isLinked = _currentSelectedItem != null;

    return CompositedTransformTarget(
      link: _layerLink,
      child: TextFormField(
        controller: _controller,
        focusNode: _focusNode,
        enabled: widget.enabled,
        onChanged: _onTextChanged,
        validator: widget.validator,
        decoration: InputDecoration(
          labelText: widget.labelText ??
              (l.isArabic
                  ? 'كود أو اسم الصنف (إكمال تلقائي)'
                  : 'Item Code or Name (Autocomplete)'),
          hintText: widget.hintText ?? l.masterItemSearchHint,
          isDense: true,
          prefixIcon: Icon(
            isLinked ? Icons.inventory_2_rounded : Icons.search_rounded,
            size: 20,
            color: isLinked ? AppTheme.emerald : AppTheme.cobalt,
          ),
          suffixIcon: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (_isLoading)
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 8.0),
                  child: SizedBox(
                    width: 14,
                    height: 14,
                    child: CircularProgressIndicator(
                      strokeWidth: 1.8,
                      color: AppTheme.cobalt,
                    ),
                  ),
                ),
              if (_controller.text.isNotEmpty && widget.enabled)
                IconButton(
                  icon: const Icon(
                    Icons.clear_rounded,
                    size: 18,
                    color: AppTheme.textMuted,
                  ),
                  tooltip: l.isArabic ? 'مسح الحقل' : 'Clear',
                  onPressed: _clearField,
                ),
              if (isLinked)
                Tooltip(
                  message: l.masterItemLinked,
                  child: const Padding(
                    padding: EdgeInsetsDirectional.only(end: 8.0),
                    child: Icon(
                      Icons.link_rounded,
                      size: 18,
                      color: AppTheme.emerald,
                    ),
                  ),
                ),
            ],
          ),
          helperText: isLinked
              ? '${l.masterItemLinked}: ${_currentSelectedItem!.descriptionAr}'
              : null,
          helperStyle: const TextStyle(
            color: AppTheme.emerald,
            fontSize: 11,
            fontWeight: FontWeight.w600,
          ),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(6),
            borderSide: BorderSide(
              color: isLinked ? AppTheme.emeraldBorder : AppTheme.cloudWhite,
            ),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(6),
            borderSide: BorderSide(
              color: isLinked ? AppTheme.emerald : AppTheme.cobalt,
              width: 1.6,
            ),
          ),
        ),
      ),
    );
  }
}
