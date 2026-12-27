import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.db_script_guard import (  # noqa: E402
    PRE_RESTORE_BACKUP_PREFIX,
    UnsafeTargetError,
    add_target_arguments,
    guard_target,
    run_cli_action,
)
from utils.db_safety import sqlite_online_backup  # noqa: E402


def restore_requested_tables(
    db_path=None,
    *,
    backup_db_1=None,
    backup_db_2=None,
    standalone_db=None,
    confirm: bool = False,
    backups_dir=None,
):
    forbid = [p for p in (backup_db_1, backup_db_2) if p is not None]
    backup = guard_target(
        db_path,
        confirm=confirm,
        tag="execute_restore",
        backup_prefix=PRE_RESTORE_BACKUP_PREFIX,
        backups_dir=backups_dir,
        forbid=forbid,
    )
    target_db = Path(db_path)

    if not backup_db_1 or not backup_db_2:
        raise UnsafeTargetError("Explicit --backup-1 and --backup-2 paths are required for restore.")
    b1_path = Path(backup_db_1)
    b2_path = Path(backup_db_2)
    if not b1_path.is_file():
        raise UnsafeTargetError(f"Backup source 1 does not exist: {b1_path}")
    if not b2_path.is_file():
        raise UnsafeTargetError(f"Backup source 2 does not exist: {b2_path}")

    if backup is not None:
        print(f"Safety backup verified: {backup.path}")

    with closing(sqlite3.connect(str(target_db))) as conn, \
         closing(sqlite3.connect(f"{b1_path.resolve().as_uri()}?mode=ro", uri=True)) as b1, \
         closing(sqlite3.connect(f"{b2_path.resolve().as_uri()}?mode=ro", uri=True)) as b2:
        
        conn.row_factory = sqlite3.Row
        b1.row_factory = sqlite3.Row
        b2.row_factory = sqlite3.Row
        
        cur = conn.cursor()
        b1_cur = b1.cursor()
        b2_cur = b2.cursor()
        
        # -------------------------------------------------------------
        # 1. CURRENCIES: Restore missing CHF (Swiss Franc)
        # -------------------------------------------------------------
        print("\n--- 1. Restoring Currencies ---")
        curr_codes = {r["currency_code"]: r["currency_id"] for r in cur.execute("SELECT currency_id, currency_code FROM currencies").fetchall()}
        
        b1_cur.execute("SELECT * FROM currencies WHERE currency_code = 'CHF'")
        chf_row = b1_cur.fetchone()
        
        added_currencies = []
        if chf_row and "CHF" not in curr_codes:
            max_id = cur.execute("SELECT COALESCE(MAX(currency_id), 0) FROM currencies").fetchone()[0]
            new_curr_id = max_id + 1
            cur.execute("""
                INSERT INTO currencies (
                    currency_id, currency_code, currency_name, currency_symbol,
                    is_base_currency, decimal_places, is_active, created_by, updated_by,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                new_curr_id, chf_row["currency_code"], chf_row["currency_name"], chf_row["currency_symbol"],
                chf_row["is_base_currency"], chf_row["decimal_places"], chf_row["is_active"],
                chf_row["created_by"], chf_row["updated_by"], chf_row["created_at"], chf_row["updated_at"]
            ))
            added_currencies.append((new_curr_id, chf_row["currency_code"], chf_row["currency_name"], chf_row["currency_symbol"]))
            print(f"Restored currency: {chf_row['currency_code']} - {chf_row['currency_name']} (ID: {new_curr_id})")
        else:
            print("CHF already exists or not found in backup.")

        # Re-fetch updated currency map
        curr_code_to_id = {r["currency_code"]: r["currency_id"] for r in cur.execute("SELECT currency_id, currency_code FROM currencies").fetchall()}
        b1_id_to_code = {r["currency_id"]: r["currency_code"] for r in b1_cur.execute("SELECT currency_id, currency_code FROM currencies").fetchall()}
        b2_id_to_code = {r["currency_id"]: r["currency_code"] for r in b2_cur.execute("SELECT currency_id, currency_code FROM currencies").fetchall()}

        # -------------------------------------------------------------
        # 2. EXCHANGE RATES: Restore historical exchange rates
        # -------------------------------------------------------------
        print("\n--- 2. Restoring Exchange Rates ---")
        existing_rates = {(r["currency_id"], r["effective_date"]) for r in cur.execute("SELECT currency_id, effective_date FROM exchange_rates").fetchall()}
        initial_rate_count = len(existing_rates)
        
        rates_to_insert = {} # (currency_id, effective_date) -> tuple of values
        
        # From backup 1 (20261105)
        for r in b1_cur.execute("SELECT * FROM exchange_rates").fetchall():
            code = b1_id_to_code.get(r["currency_id"])
            if not code or code not in curr_code_to_id:
                continue
            c_curr_id = curr_code_to_id[code]
            key = (c_curr_id, r["effective_date"])
            if key not in existing_rates and key not in rates_to_insert:
                rates_to_insert[key] = (
                    c_curr_id, r["commercial_rate"], r["customs_rate"],
                    r["effective_date"], r["is_active"], r["created_by"], r["created_at"]
                )
                
        # From backup 2 (OLD.db)
        for r in b2_cur.execute("SELECT * FROM exchange_rates").fetchall():
            code = b2_id_to_code.get(r["currency_id"])
            if not code or code not in curr_code_to_id:
                continue
            c_curr_id = curr_code_to_id[code]
            key = (c_curr_id, r["effective_date"])
            if key not in existing_rates and key not in rates_to_insert:
                rates_to_insert[key] = (
                    c_curr_id, r["commercial_rate"], r["customs_rate"],
                    r["effective_date"], r["is_active"], r["created_by"], r["created_at"]
                )
                
        for row_vals in rates_to_insert.values():
            cur.execute("""
                INSERT INTO exchange_rates (
                    currency_id, commercial_rate, customs_rate,
                    effective_date, is_active, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, row_vals)
            
        final_rate_count = cur.execute("SELECT COUNT(*) FROM exchange_rates").fetchone()[0]
        added_rates_count = len(rates_to_insert)
        print(f"Exchange rates: initial={initial_rate_count}, restored={added_rates_count}, final total={final_rate_count}")

        # -------------------------------------------------------------
        # 3. PARTNERS & BANKS (external_service_providers)
        # -------------------------------------------------------------
        print("\n--- 3. Restoring External Service Providers (Partners & Banks) ---")
        existing_partner_codes = set(r["partner_code"] for r in cur.execute("SELECT partner_code FROM external_service_providers").fetchall())
        b1_partners = b1_cur.execute("SELECT * FROM external_service_providers").fetchall()
        
        # Inspect columns in target table
        target_cols = [c[1] for c in cur.execute("PRAGMA table_info(external_service_providers)").fetchall()]
        
        added_partners = []
        for p in b1_partners:
            if p["partner_code"] not in existing_partner_codes:
                p_dict = dict(p)
                # Keep original provider_id or let sqlite assign
                cols = [k for k in target_cols if k in p_dict]
                placeholders = ", ".join(["?"] * len(cols))
                col_names = ", ".join(cols)
                values = [p_dict[k] for k in cols]
                
                cur.execute(f"INSERT INTO external_service_providers ({col_names}) VALUES ({placeholders})", values)
                added_partners.append({
                    "partner_code": p_dict.get("partner_code"),
                    "partner_name": p_dict.get("partner_name"),
                    "partner_type": p_dict.get("partner_type"),
                    "country": p_dict.get("country"),
                    "address": p_dict.get("address"),
                    "phone": p_dict.get("phone") or p_dict.get("mobile"),
                    "email": p_dict.get("email"),
                    "website": p_dict.get("website"),
                })
                print(f"Restored partner: [{p_dict.get('partner_code')}] {p_dict.get('partner_name')} ({p_dict.get('partner_type')})")
                
        final_partner_count = cur.execute("SELECT COUNT(*) FROM external_service_providers").fetchone()[0]
        print(f"Partners: initial={len(existing_partner_codes)}, restored={len(added_partners)}, final total={final_partner_count}")

        # -------------------------------------------------------------
        # 4. PORTS & CARRIERS & TERMINALS (transport_locations, carriers, tariffs)
        # -------------------------------------------------------------
        print("\n--- 4. Verifying Ports & Restoring Carriers / Port Tariffs ---")
        port_count = cur.execute("SELECT COUNT(*) FROM transport_locations").fetchone()[0]
        print(f"Transport Locations (Ports): {port_count} ports present and verified.")
        
        # Restore carriers if missing
        existing_carrier_ids = set(r["carrier_id"] for r in cur.execute("SELECT carrier_id FROM carriers").fetchall())
        carrier_cols = [c[1] for c in cur.execute("PRAGMA table_info(carriers)").fetchall()]
        b1_carriers = b1_cur.execute("SELECT * FROM carriers").fetchall()
        added_carriers = []
        for c in b1_carriers:
            if c["carrier_id"] not in existing_carrier_ids:
                c_dict = dict(c)
                cols = [k for k in carrier_cols if k in c_dict]
                placeholders = ", ".join(["?"] * len(cols))
                col_names = ", ".join(cols)
                values = [c_dict[k] for k in cols]
                cur.execute(f"INSERT INTO carriers ({col_names}) VALUES ({placeholders})", values)
                added_carriers.append((c_dict.get("carrier_id"), c_dict.get("carrier_code"), c_dict.get("carrier_name_ar") or c_dict.get("carrier_name")))
                print(f"Restored Carrier: [{c_dict.get('carrier_code')}] {c_dict.get('carrier_name_ar') or c_dict.get('carrier_name')}")

        # Restore carrier_demurrage_rates if missing
        cur_dem_count = cur.execute("SELECT COUNT(*) FROM carrier_demurrage_rates").fetchone()[0]
        added_dem_rates = 0
        if cur_dem_count == 0:
            dem_cols = [c[1] for c in cur.execute("PRAGMA table_info(carrier_demurrage_rates)").fetchall()]
            for r in b1_cur.execute("SELECT * FROM carrier_demurrage_rates").fetchall():
                r_dict = dict(r)
                cols = [k for k in dem_cols if k in r_dict]
                placeholders = ", ".join(["?"] * len(cols))
                col_names = ", ".join(cols)
                values = [r_dict[k] for k in cols]
                cur.execute(f"INSERT INTO carrier_demurrage_rates ({col_names}) VALUES ({placeholders})", values)
                added_dem_rates += 1
            print(f"Restored {added_dem_rates} carrier demurrage rates (tariffs).")

        # Restore terminal_storage_rates if missing
        cur_term_count = cur.execute("SELECT COUNT(*) FROM terminal_storage_rates").fetchone()[0]
        added_term_rates = 0
        if cur_term_count == 0:
            term_cols = [c[1] for c in cur.execute("PRAGMA table_info(terminal_storage_rates)").fetchall()]
            for r in b1_cur.execute("SELECT * FROM terminal_storage_rates").fetchall():
                r_dict = dict(r)
                cols = [k for k in term_cols if k in r_dict]
                placeholders = ", ".join(["?"] * len(cols))
                col_names = ", ".join(cols)
                values = [r_dict[k] for k in cols]
                cur.execute(f"INSERT INTO terminal_storage_rates ({col_names}) VALUES ({placeholders})", values)
                added_term_rates += 1
            print(f"Restored {added_term_rates} terminal storage rates (tariffs).")

        # -------------------------------------------------------------
        # 5. INTEGRITY VERIFICATION
        # -------------------------------------------------------------
        print("\n--- 5. Integrity Verification ---")
        cur.execute("PRAGMA foreign_key_check")
        fk_errors = cur.fetchall()
        if fk_errors:
            print(f"WARNING: FK errors detected: {fk_errors}")
            raise RuntimeError(f"Foreign key constraint violation: {fk_errors}")
        else:
            print("Foreign Key Check: 100% OK (No violations).")
            
        proj_count = cur.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        print(f"Projects row count: {proj_count} (MUST BE 0)")
        assert proj_count == 0, f"Error: projects count is {proj_count}, must be 0!"
        
        # Commit transaction
        conn.commit()
        print("\nDatabase transaction successfully committed!")
        
    # Optionally sync updated DB to an explicitly specified standalone release DB
    if standalone_db:
        sync_dest = Path(standalone_db)
        guard_target(
            sync_dest,
            confirm=confirm,
            tag="execute_restore_sync",
            backup_prefix=PRE_RESTORE_BACKUP_PREFIX,
            backups_dir=backups_dir,
            forbid=(target_db, b1_path, b2_path),
        )
        sqlite_online_backup(target_db, sync_dest, overwrite=True)
        print(f"Updated database synchronized to {sync_dest}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Restore currencies, exchange rates, partners, and carrier tariffs into an explicit target DB."
    )
    add_target_arguments(parser, target_help="Target SQLite database path")
    parser.add_argument(
        "--confirm-live", dest="confirm", action="store_true",
        help="Alias for --confirm: confirm modifying the target database (a verified backup is taken first)",
    )
    parser.add_argument("--backup-1", dest="backup_db_1", default=None, metavar="PATH", help="Primary backup DB source (read-only)")
    parser.add_argument("--backup-2", dest="backup_db_2", default=None, metavar="PATH", help="Secondary backup DB source (read-only)")
    parser.add_argument(
        "--sync-standalone", dest="standalone_db", default=None, metavar="PATH",
        help="Optional explicit standalone DB copy to update after restore",
    )
    args = parser.parse_args(argv)
    return run_cli_action(
        args,
        lambda target, backups_dir: restore_requested_tables(
            target,
            backup_db_1=args.backup_db_1,
            backup_db_2=args.backup_db_2,
            standalone_db=args.standalone_db,
            confirm=True,
            backups_dir=backups_dir,
        ),
    )


if __name__ == "__main__":
    sys.exit(main())
