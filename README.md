# Antigravity IDE Multi-Account Profile Manager

[![CI](https://github.com/akbarnasuha/antigravity-ide-multi-account/actions/workflows/ci.yml/badge.svg)](https://github.com/akbarnasuha/antigravity-ide-multi-account/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A command-line profile switcher (`agy-ide-accounts`) for the **Antigravity IDE** on Linux.

It manages accounts by swapping session keys (`oauthToken`, `userStatus`, and `profileUrl`) directly inside the IDE's global state SQLite database (`~/.config/Antigravity IDE/User/globalStorage/state.vscdb`).

> [!IMPORTANT]
> **Warning**: Ensure you **close Antigravity IDE** before switching profiles, to prevent the active IDE process from locking or overwriting `state.vscdb` on closure.

## How It Works

When switching profiles:
1. It backs up the active profile's session keys to `~/.config/agy-ide-multi-account/profiles/<profile_name>/`.
2. It deletes these keys from the IDE's SQLite database.
3. It restores the target profile's keys back into the SQLite database.

---

## Installation

### Method 1: Using pip/pipx (Recommended)
You can install this tool directly as a standard Python package. Using `pipx` is recommended to keep it isolated:
```bash
pipx install .
```
Or with standard `pip`:
```bash
pip install .
```
This registers the executable `agy-ide-accounts` directly into your user path.

### Method 2: Nix / NixOS
If you are running NixOS, you can run the wrapper script directly, which loads dependencies inside `nix-shell`:
```bash
# Add to ~/.bashrc or ~/.zshrc
alias agy-ide-accounts='/path/to/antigravity-ide-multi-account/agy-ide-accounts'
```
Alternatively, build the package using Flakes:
```bash
nix build
./result/bin/agy-ide-accounts --help
```

### Method 3: Manual Symlink
Symlink the wrapper script to your path:
```bash
ln -s /path/to/antigravity-ide-multi-account/agy-ide-accounts ~/.local/bin/agy-ide-accounts
```

---

## Usage

```bash
agy-ide-accounts <command> [arguments]
```

### Commands

*   **`status`**: Shows active profile name, login email, and session keys status.
    ```bash
    agy-ide-accounts status
    ```
*   **`list`**: Lists all profiles (active profile marked with `*`).
    ```bash
    agy-ide-accounts list
    ```
*   **`create <name>`**: Backs up current session keys and clears the IDE database for a new login.
    ```bash
    agy-ide-accounts create work
    ```
    *After creating a profile, open Antigravity IDE and log in with your new account.*
*   **`switch <name>`**: Restores the target profile's session keys to the IDE database.
    ```bash
    agy-ide-accounts switch personal
    ```
*   **`rename <old> <new>`**: Renames an existing profile.
    ```bash
    agy-ide-accounts rename work client-a
    ```
*   **`delete <name>`**: Deletes a profile folder (cannot delete active profile).
    ```bash
    agy-ide-accounts delete old-profile
    ```

---

## Development

We use `ruff` for code styling and linting.

```bash
# Install development dependencies
pip install ruff

# Run linter
ruff check .

# Run formatter check
ruff format --check .
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
