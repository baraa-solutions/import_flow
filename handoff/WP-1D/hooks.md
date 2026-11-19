# WP-1D Hooks

## Hook 1: Hook into `modules/smart_document_upload/cross_checker.py`
- **File:** `modules/smart_document_upload/cross_checker.py`
- **Insertion Point:** Line ~303, Section 7: Incoterms vs Freight Terms
- **Exact Code:**
```python
    from modules.smart_document_upload.exw_freight_rules import check_blank_freight

    # ... after checking PREPAID on FOB/EXW:
    if incoterm in ["FOB", "EXW", "FCA", "FAS"]:
        if "PREPAID" in freight_term:
            incoterm_conflict = True
            critical_errors.append(f"تعارض شروط الشحن: الفاتورة شرطها {incoterm} بينما البوليصة مدفوعة مسبقاً (Freight Prepaid)!")
            issue("XCHK_INCOTERM_PREPAID_CONFLICT", "critical", incoterm=incoterm)
            incoterm_details = f"❌ تعارض حرج: شرط الفاتورة {incoterm} يلزم أن يكون النولون Freight Collect (سداد في ميناء الوصول) لتفادي احتساب نولون مزدوج."
        else:
            # Check for blank freight section on buyer-pays incoterm
            blank_finding = check_blank_freight(incoterm, freight_term, has_freight_invoice=bool(sys_d.get("has_freight_invoice", False)))
            if blank_finding:
                warnings.append(blank_finding["message_ar"])
                issue(blank_finding["code"], blank_finding["severity"], **blank_finding["params"])
                incoterm_details = f"⚠️ تنبيه: شرط التعاقد {incoterm} يستوجب سداد المشتري للنولون ولكن خانة النولون بالبوليصة غير محددة."
            else:
                incoterm_details = f"شرط التعاقد {incoterm} متوافق مع سداد النولون في الوصول ({freight_term})."
```

## Hook 2: Message Template in `cross_checker.py`
- **File:** `modules/smart_document_upload/cross_checker.py`
- **Insertion Point:** Inside `XCHK_TEMPLATES_EN` dictionary
- **Exact Code:**
```python
    "XCHK_EXW_FREIGHT_BLANK": "Incoterm is {incoterm} (buyer pays freight) but B/L freight section is blank and no freight invoice is registered",
```
