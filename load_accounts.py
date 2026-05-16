"""
Utility script — converts your account JSON files into the accounts.json
format expected by token_manager.py.

Usage:
  python load_accounts.py success-MULTI.json accounts-pk-activated.json

Pass any number of account JSON files as arguments.
The merged output is written to accounts.json in the same directory.
"""

import json
import sys
import os


def normalise(raw: dict) -> dict | None:
    uid = str(raw.get("uid", "")).strip()
    password = str(raw.get("password", "")).strip()
    region = str(raw.get("region", "PK")).strip().upper()

    if not uid or not password:
        return None

    status = raw.get("status", "")
    activated_at = raw.get("activated_at", "")

    is_active = status == "activated" or bool(activated_at)

    return {
        "uid": uid,
        "password": password,
        "region": region,
        "account_id": raw.get("account_id", ""),
        "name": raw.get("name", ""),
        "status": "activated" if is_active else "pending",
    }


def load_file(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"{path} does not contain a JSON array")
    return data


def main():
    files = sys.argv[1:]
    if not files:
        print("Usage: python load_accounts.py file1.json file2.json ...")
        print("\nThis will merge all account files and write accounts.json")
        sys.exit(1)

    merged: list[dict] = []
    seen_uids: set[str] = set()

    for path in files:
        if not os.path.exists(path):
            print(f"WARNING: {path} not found, skipping")
            continue

        raw_list = load_file(path)
        before = len(merged)

        for raw in raw_list:
            account = normalise(raw)
            if account is None:
                continue
            if account["uid"] in seen_uids:
                continue
            seen_uids.add(account["uid"])
            merged.append(account)

        added = len(merged) - before
        print(f"  {path}: loaded {added} accounts")

    active = [a for a in merged if a["status"] == "activated"]
    print(f"\nTotal unique accounts : {len(merged)}")
    print(f"Active (will get token): {len(active)}")

    out_path = "accounts.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    print(f"\nSaved to {out_path}")
    print("Now start the API — it will auto-login each account to get tokens.")


if __name__ == "__main__":
    main()
