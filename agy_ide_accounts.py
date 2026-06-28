#!/usr/bin/env python3
"""Antigravity IDE Multi-Account Profile Manager.

This module provides a command-line interface to manage and switch between
multiple active accounts for the Antigravity IDE.
"""

import argparse
import base64
import json
import logging
import os
import re
import shutil
import sqlite3
import sys
from typing import Any, Dict, Optional

# Configure logging for production quality
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("agy_ide_accounts")


# ANSI color codes for premium terminal UI
class Color:
    """Terminal colors for UI styling."""

    HEADER = "\033[95m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    END = "\033[0m"
    BOLD = "\033[1m"
    UNDERLINE = "\033[4m"


def print_color(text: str, color: str) -> None:
    """Print text in a specified color."""
    print(f"{color}{text}{Color.END}")


def print_error(text: str) -> None:
    """Print an error message to stderr."""
    print(
        f"{Color.RED}{Color.BOLD}Error:{Color.END} {Color.RED}{text}{Color.END}",
        file=sys.stderr,
    )


def print_success(text: str) -> None:
    """Print a success message."""
    print(
        f"{Color.GREEN}{Color.BOLD}Success:{Color.END} {Color.GREEN}{text}{Color.END}"
    )


def print_info(text: str) -> None:
    """Print an informational message."""
    print(f"{Color.CYAN}{text}{Color.END}")


# Configure paths
CONFIG_ROOT = os.path.expanduser("~/.config/agy-ide-multi-account")
PROFILES_DIR = os.path.join(CONFIG_ROOT, "profiles")
ACTIVE_FILE = os.path.join(CONFIG_ROOT, "active")
DB_PATH = os.path.expanduser("~/.antigravity-ide/User/globalStorage/state.vscdb")

# Keys in the SQLite DB to switch
SWAP_KEYS = {
    "token": "antigravityUnifiedStateSync.oauthToken",
    "status": "antigravityUnifiedStateSync.userStatus",
    "profile_url": "antigravity.profileUrl",
}


def get_active_profile() -> str:
    """Read the currently active profile name from the active config file.

    Returns:
        str: The active profile name, defaulting to 'default'.
    """
    if os.path.exists(ACTIVE_FILE):
        try:
            with open(ACTIVE_FILE, "r", encoding="utf-8") as f:
                name = f.read().strip()
                if name:
                    return name
        except Exception as e:
            logger.debug("Failed to read active file: %s", e)
    return "default"


def read_key_from_db(key: str) -> Optional[str]:
    """Read a specific key value from the IDE's SQLite state database.

    Args:
        key: The configuration key to retrieve.

    Returns:
        Optional[str]: The raw string value if found, else None.
    """
    if not os.path.exists(DB_PATH):
        return None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM ItemTable WHERE key=?", (key,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return str(row[0])
    except Exception as e:
        print_color(
            f"Warning: Failed to read key '{key}' from database: {e}", Color.YELLOW
        )
    return None


def write_key_to_db(key: str, value: str) -> None:
    """Write or update a key-value pair in the IDE's SQLite state database.

    Args:
        key: The configuration key to insert or update.
        value: The string/blob value to save.
    """
    if not os.path.exists(DB_PATH):
        return
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)"
        )
        cursor.execute(
            "INSERT OR REPLACE INTO ItemTable (key, value) VALUES (?, ?)", (key, value)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        print_color(
            f"Warning: Failed to write key '{key}' to database: {e}", Color.YELLOW
        )


def delete_key_from_db(key: str) -> None:
    """Delete a key-value pair from the IDE's SQLite state database.

    Args:
        key: The configuration key to delete.
    """
    if not os.path.exists(DB_PATH):
        return
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM ItemTable WHERE key=?", (key,))
        conn.commit()
        conn.close()
    except Exception as e:
        print_color(
            f"Warning: Failed to delete key '{key}' from database: {e}", Color.YELLOW
        )


def find_email_in_word(w: str) -> Optional[str]:
    """Helper to extract an email address using sliding window base64 decoding on a string.

    Args:
        w: Candidate base64-like string block.

    Returns:
        Optional[str]: The extracted email address if found, else None.
    """
    n = len(w)
    for length_val in range(n, 11, -1):
        for i in range(0, n - length_val + 1):
            sub = w[i : i + length_val]
            missing = len(sub) % 4
            if missing:
                sub += "=" * (4 - missing)
            try:
                dec = base64.b64decode(sub).decode("utf-8", errors="ignore")
                emails = re.findall(
                    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", dec
                )
                if emails:
                    return emails[0]
            except Exception:
                pass
    return None


def extract_email_from_blob(blob_base64: str) -> Optional[str]:
    """Parse and decode the email address nested within the userStatus binary blob.

    Args:
        blob_base64: The base64-encoded representation of the SQLite state value.

    Returns:
        Optional[str]: The parsed email if found, else None.
    """
    if not blob_base64:
        return None
    try:
        raw_bytes = base64.b64decode(blob_base64)
        b64_chars = b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+/="
        cleaned_chars = []
        for b in raw_bytes:
            if b in b64_chars:
                cleaned_chars.append(chr(b))
            else:
                cleaned_chars.append(" ")
        cleaned_text = "".join(cleaned_chars)
        words = cleaned_text.split()
        for w in words:
            if len(w) < 12:
                continue
            email = find_email_in_word(w)
            if email:
                return email
    except Exception as e:
        logger.debug("Failed to extract email from blob: %s", e)
    return None


def backup_profile(name: str) -> None:
    """Backup active IDE session keys to the specified profile folder.

    Args:
        name: Profile name to save active keys to.
    """
    if not name:
        return

    if not os.path.exists(DB_PATH):
        # Database does not exist yet; nothing to backup
        return

    print_info(f"Saving active session keys for profile '{name}'...")
    profile_path = os.path.join(PROFILES_DIR, name)
    os.makedirs(profile_path, exist_ok=True)

    # Backup SQLite keys to text files
    email = None
    for key_name, db_key in SWAP_KEYS.items():
        val = read_key_from_db(db_key)
        val_file = os.path.join(profile_path, f"{key_name}.txt")
        if val is not None:
            with open(val_file, "w", encoding="utf-8") as f:
                f.write(val)
            if key_name == "status":
                email = extract_email_from_blob(val)
        else:
            if os.path.exists(val_file):
                os.remove(val_file)

    # Save email metadata
    metadata_file = os.path.join(profile_path, "metadata.json")
    metadata: Dict[str, Any] = {}
    if os.path.exists(metadata_file):
        try:
            with open(metadata_file, "r", encoding="utf-8") as f:
                metadata = json.load(f)
        except Exception as e:
            logger.debug("Failed to read metadata: %s", e)
    if email:
        metadata["email"] = email

    try:
        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)
    except Exception as e:
        logger.debug("Failed to write metadata: %s", e)


def clear_current_state() -> None:
    """Clear active session keys from the IDE state database."""
    print_info("Clearing active session keys from IDE database...")
    for db_key in SWAP_KEYS.values():
        delete_key_from_db(db_key)


def restore_profile(name: str) -> bool:
    """Restore saved session keys from profile and update active status.

    Args:
        name: Profile name to restore.

    Returns:
        bool: True if restored successfully, False otherwise.
    """
    profile_path = os.path.join(PROFILES_DIR, name)
    if not os.path.exists(profile_path) and name != "default":
        print_error(f"Profile '{name}' does not exist.")
        return False

    print_info(f"Restoring session keys for profile '{name}'...")

    if os.path.exists(profile_path):
        for key_name, db_key in SWAP_KEYS.items():
            val_file = os.path.join(profile_path, f"{key_name}.txt")
            if os.path.exists(val_file):
                try:
                    with open(val_file, "r", encoding="utf-8") as f:
                        val = f.read().strip()
                    if val:
                        write_key_to_db(db_key, val)
                except Exception as e:
                    print_color(
                        f"Warning: Failed to restore key '{key_name}': {e}",
                        Color.YELLOW,
                    )

    # Update active profile file
    os.makedirs(CONFIG_ROOT, exist_ok=True)
    try:
        with open(ACTIVE_FILE, "w", encoding="utf-8") as f:
            f.write(name)
    except Exception as e:
        print_error(f"Failed to write active file: {e}")
        return False

    return True


def cmd_list() -> None:
    """List all available profiles indicating active status and emails."""
    active = get_active_profile()
    profiles = ["default"]
    if os.path.exists(PROFILES_DIR):
        for name in os.listdir(PROFILES_DIR):
            if os.path.isdir(os.path.join(PROFILES_DIR, name)) and name != "default":
                profiles.append(name)

    profiles.sort()

    print_color("\n=== Antigravity IDE Profiles ===", Color.HEADER)
    for p in profiles:
        email = None
        has_token = False
        profile_path = os.path.join(PROFILES_DIR, p)

        if p == active:
            status_blob = read_key_from_db(SWAP_KEYS["status"])
            if status_blob:
                email = extract_email_from_blob(status_blob)
            has_token = read_key_from_db(SWAP_KEYS["token"]) is not None
        else:
            metadata_file = os.path.join(profile_path, "metadata.json")
            if os.path.exists(metadata_file):
                try:
                    with open(metadata_file, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                        email = meta.get("email")
                except Exception:
                    pass
            token_file = os.path.join(profile_path, "token.txt")
            has_token = os.path.exists(token_file)

        status = []
        if p == active:
            status.append(f"{Color.GREEN}{Color.BOLD}Active{Color.END}")
        if has_token:
            status.append(f"{Color.BLUE}Authenticated{Color.END}")
        else:
            status.append(f"{Color.YELLOW}Not Authenticated{Color.END}")

        email_str = f"({email})" if email else ""
        status_str = f" [{', '.join(status)}]"

        prefix = f"{Color.GREEN}{Color.BOLD}* {Color.END}" if p == active else "  "
        print(f"{prefix}{Color.BOLD}{p}{Color.END} {email_str}{status_str}")
    print()


def cmd_create(name: str) -> None:
    """Create a new profile, backing up active session keys first.

    Args:
        name: Name of the profile to create.
    """
    if not re.match(r"^[a-zA-Z0-9_-]+$", name):
        print_error(
            "Profile name contains invalid characters. Use alphanumeric, dashes, and underscores only."
        )
        return

    if name == "default":
        print_error(
            "Cannot manually create 'default' profile. It is the built-in fallback profile."
        )
        return

    profile_path = os.path.join(PROFILES_DIR, name)
    if os.path.exists(profile_path):
        print_error(f"Profile '{name}' already exists.")
        return

    if not os.path.exists(DB_PATH):
        print_error(
            "Antigravity IDE global state database not found. Please open Antigravity IDE at least once first."
        )
        return

    active = get_active_profile()

    # 1. Backup current active
    backup_profile(active)

    # 2. Clear current state keys
    clear_current_state()

    # 3. Create profile directory structure
    os.makedirs(profile_path, exist_ok=True)

    # 4. Set as active
    try:
        with open(ACTIVE_FILE, "w", encoding="utf-8") as f:
            f.write(name)
    except Exception as e:
        print_error(f"Failed to set active profile: {e}")
        return

    print_success(f"Profile '{name}' created and set as active!")
    print_info("Please restart Antigravity IDE and log in for this profile.")


def cmd_switch(name: str) -> None:
    """Switch to a different profile, saving active keys first.

    Args:
        name: Name of the profile to switch to.
    """
    active = get_active_profile()
    if name == active:
        print_info(f"Profile '{name}' is already active.")
        return

    profile_path = os.path.join(PROFILES_DIR, name)
    if name != "default" and not os.path.exists(profile_path):
        print_error(f"Profile '{name}' does not exist.")
        return

    if not os.path.exists(DB_PATH):
        print_error("Antigravity IDE global state database not found.")
        return

    # 1. Backup current active
    backup_profile(active)

    # 2. Clear current state keys
    clear_current_state()

    # 3. Restore target
    if restore_profile(name):
        print_success(f"Successfully switched to profile '{name}'!")

        # Check auth state of restored profile
        token = read_key_from_db(SWAP_KEYS["token"])
        if token:
            print_info(
                "Profile is authenticated. Restart/reload Antigravity IDE to apply."
            )
        else:
            print_info(
                "Profile is not authenticated yet. Open Antigravity IDE and log in."
            )


def cmd_delete(name: str) -> None:
    """Delete a saved profile folder.

    Args:
        name: Name of the profile to delete.
    """
    if name == "default":
        print_error("Cannot delete the default profile.")
        return

    active = get_active_profile()
    if name == active:
        print_error(
            f"Profile '{name}' is currently active. Switch to another profile before deleting it."
        )
        return

    profile_path = os.path.join(PROFILES_DIR, name)
    if not os.path.exists(profile_path):
        print_error(f"Profile '{name}' does not exist.")
        return

    try:
        confirm = (
            input(f"Are you sure you want to delete profile '{name}'? (y/N): ")
            .strip()
            .lower()
        )
        if confirm in ["y", "yes"]:
            shutil.rmtree(profile_path)
            print_success(f"Profile '{name}' deleted.")
        else:
            print_info("Deletion cancelled.")
    except (KeyboardInterrupt, EOFError):
        print()
        print_info("Deletion cancelled.")


def cmd_rename(old_name: str, new_name: str) -> None:
    """Rename a saved profile.

    Args:
        old_name: Current profile name.
        new_name: Target profile name.
    """
    if old_name == "default" or new_name == "default":
        print_error("Cannot rename or overwrite 'default' profile.")
        return

    if not re.match(r"^[a-zA-Z0-9_-]+$", new_name):
        print_error("New profile name contains invalid characters.")
        return

    old_path = os.path.join(PROFILES_DIR, old_name)
    new_path = os.path.join(PROFILES_DIR, new_name)

    if not os.path.exists(old_path):
        print_error(f"Profile '{old_name}' does not exist.")
        return

    if os.path.exists(new_path):
        print_error(f"Profile '{new_name}' already exists.")
        return

    active = get_active_profile()

    if old_name == active:
        backup_profile(old_name)

    try:
        shutil.move(old_path, new_path)
    except Exception as e:
        print_error(f"Failed to rename directory: {e}")
        return

    if old_name == active:
        try:
            with open(ACTIVE_FILE, "w", encoding="utf-8") as f:
                f.write(new_name)
        except Exception as e:
            print_error(f"Failed to update active file: {e}")
            return

    print_success(f"Profile '{old_name}' renamed to '{new_name}'.")


def cmd_status() -> None:
    """Print active profile status details."""
    active = get_active_profile()
    status_blob = read_key_from_db(SWAP_KEYS["status"])
    email = extract_email_from_blob(status_blob) if status_blob else None
    has_token = read_key_from_db(SWAP_KEYS["token"]) is not None

    print_color("\n=== Current IDE Profile Status ===", Color.HEADER)
    print(f"Active Profile : {Color.BOLD}{active}{Color.END}")
    print(
        f"Logged in as   : {Color.BOLD}{email if email else 'Not Authenticated'}{Color.END}"
    )
    print(
        f"Token Saved    : {Color.GREEN if has_token else Color.RED}{'Yes' if has_token else 'No'}{Color.END}"
    )
    print()


def main() -> None:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Antigravity IDE Multi-Account Profile Manager",
        epilog="Easily swap IDE session keys to manage multiple active accounts.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Subcommand to run")

    subparsers.add_parser("list", help="List all available profiles")
    subparsers.add_parser("status", help="Show current profile status")

    parser_create = subparsers.add_parser("create", help="Create a new profile")
    parser_create.add_argument("name", help="Name of the new profile")

    parser_switch = subparsers.add_parser("switch", help="Switch to another profile")
    parser_switch.add_argument("name", help="Name of the profile to switch to")

    parser_delete = subparsers.add_parser("delete", help="Delete a profile")
    parser_delete.add_argument("name", help="Name of the profile to delete")

    parser_rename = subparsers.add_parser("rename", help="Rename a profile")
    parser_rename.add_argument("old_name", help="Old name of the profile")
    parser_rename.add_argument("new_name", help="New name of the profile")

    args = parser.parse_args()

    if args.command == "list":
        cmd_list()
    elif args.command == "create":
        cmd_create(args.name)
    elif args.command == "switch":
        cmd_switch(args.name)
    elif args.command == "delete":
        cmd_delete(args.name)
    elif args.command == "rename":
        cmd_rename(args.old_name, args.new_name)
    elif args.command == "status":
        cmd_status()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
