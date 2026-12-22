# FileSling: Changelog

> **Reviewed:** December 2026. Current package version: 3.8.0.
>
> For planned work, see [the roadmap](roadmap.md).
> For audit candidates that need current triage, see [known issues](known-issues.md).

---

## Unreleased

### Settings

- [x] Combined global preferences and per-server connection, Jellyfin, and qBittorrent options in the same Settings window
- [x] Added destination profile management as a Settings tab using the same editor as the toolbar destination picker
- [x] Made the top-right gear open Server settings and the torrent window's Settings button open qBittorrent settings directly
- [x] Replaced the top tab strip with a left-side Settings navigation
- [x] Added top tabs within Server to separate connection, transfer, and optional Jellyfin and qBittorrent settings
- [x] Moved connection test feedback into the footer beside the Test Connection button
- [x] Added an explicit per-server option to inherit the global transfer cleanup default
- [x] Changed the qBittorrent Web UI port from a scrollable spinner to a validated text field

### Reliability

- [x] Queue explorer folder loads and searches so active worker objects are not discarded while their QThreads are still running
- [x] Retain PySide worker and QThread wrappers until Qt emits `QObject.destroyed`, so native signal teardown can still access valid Shiboken wrappers
- [x] Name background QThreads so future native crash reports can identify the responsible operation
- [x] Record five December macOS Qt/Shiboken segmentation fault reports; the latest two identify the torrent operation thread and method-override lookup
- [x] Raise the production PySide6 minimum to 6.10.2 to match the development lock and include Shiboken's method-override fix; this is not a standalone fix for the reported crash

### Remote Torrent Downloads

- [x] Use the current remote explorer folder when opening torrent downloads
- [x] Add an opt-in setting to remove FileSling-added torrent jobs at 100% while keeping downloaded files
- [x] Continue automatic-removal monitoring while FileSling is running and connected, including with the torrent window hidden
- [x] Show torrent file lists and allow files to be skipped through qBittorrent file priorities
- [x] Document qBittorrent upload speed and share-ratio controls

## 3.8.0 (November 2026)

### Remote Torrent Downloads

- [x] Added qBittorrent Web UI settings for each SSH server, with the password stored in the OS credential store
- [x] Added a Settings button to the remote downloads window to open server options and reload qBittorrent credentials
- [x] Keep torrent submission available during status polling, queue submitted actions, and coalesce redundant refreshes
- [x] Set a predictable 10-second auto-refresh interval for torrent status
- [x] Added a remote download window for magnet links, `.torrent` files, job status, pause, resume, move, and removal
- [x] Move a torrent through qBittorrent and optionally delete its downloaded data
- [x] Routed qBittorrent API traffic through the verified SSH connection to the server's local Web UI
- [x] Use the active destination profile as the initial torrent download folder
- [x] Removing a job keeps downloaded files so qBittorrent can continue seeding
- [x] Request a Jellyfin scan when FileSling observes a torrent complete while the window is open

### Destination Profiles

- [x] Added saved upload targets that reference existing server or device connections
- [x] Profiles remember a remote folder, duplicate handling, and Jellyfin scan behavior
- [x] The toolbar destination picker switches connections and opens the saved folder
- [x] Profiles reuse server credentials and can inherit or override the Jellyfin scan setting
- [x] Connection switching is blocked while uploads are queued or active

### Batch NFO Cache

- [x] Sidecar names are collected during remote directory listing, including hidden NFO files
- [x] NFO files are read and parsed in a background worker on the dedicated metadata channel
- [x] Detail panel uses cached sidecar values and refreshes the cache after NFO edits
- [x] Cache state resets on folder refresh and remote connection changes

### rclone SFTP Fast Path

- [x] Use local rclone for SSH key-authenticated uploads when it is installed
- [x] Require the existing OpenSSH `known_hosts` file for host-key verification
- [x] Run four concurrent file transfers within rclone folder uploads
- [x] Verify rclone output with FileSling's SHA-256 check before completing
- [x] Fall back to rsync and then SFTP when an optimized transfer fails
- [x] Include hidden files in reported upload sizes and progress totals

### Jellyfin Media Workflow

- [x] Rename matching `.nfo` sidecars with videos in single and batch rename flows, with rollback if the sidecar move fails
- [x] Infer show, season, episode, and title hints from common TV folder and filename patterns when editing metadata
- [x] Apply Quick Fix container and timestamp operations to multiple selected videos in sequence
- [x] Choose which audio and subtitle streams to keep during a single-file Quick Fix
- [x] Keep the original video recoverable while installing a Quick Fix output with a new extension
- [x] Hide SSH-only NFO editing actions for ADB and iOS connections

### Connection Reliability: Bounded Async Reconnect

- [x] Fixed an endless "socket connection lost" loop that could occur after a
      transfer when the server dropped the socket (no attempt cap or guard before)
- [x] Fixed a shutdown crash (`QThread: Destroyed while thread is still running`,
      SIGABRT) caused by a reconnect worker left blocked in `socket.connect()`
- [x] Auto-reconnect is now bounded: capped at `MAX_AUTO_RECONNECT_ATTEMPTS` (3)
      with a shared in-progress guard, then gives up until a manual reconnect
- [x] SSH reconnect now runs off the UI thread (shared `_start_async_connect` +
      `ConnectionWorker`), so a failing reconnect no longer freezes the window;
      ADB/iOS reconnect stays synchronous but is now equally bounded
- [x] `connect()`/`reconnect()` accept a `should_cancel` hook (interruptible
      sliced sleep between retries); `shutdown()` requests interruption, waits,
      and force-terminates a stuck thread as a last resort
- [x] Re-entrancy hardening: a failing post-reconnect refresh can no longer
      restart the reconnect loop from within the success handler
- [x] Bookmark pills gain a right-click menu: Set/Clear Default, Edit Path, Remove
- [x] Tests: reconnect guard, give-up, async success/failure, ADB/iOS bounds,
      shutdown interruption/terminate, and connect cancellation

### Transfer Integrity, Credentials, and Jellyfin

- [x] SFTP uploads are staged remotely and SHA-256 verified before replacing a destination
- [x] Existing remote files are skipped only when their content matches; rsync uses checksum matching
- [x] Folder uploads include hidden files so a successful transfer does not silently omit local data
- [x] SSH host keys are verified against `known_hosts`, and configured SSH ports apply to Paramiko connections
- [x] Legacy SSH credentials and API keys migrate to the platform credential store; config writes are private and atomic
- [x] Remote video conversion installs its output before removing the original and refuses a conflicting target
- [x] Optional per-server Jellyfin settings request one library scan after queued uploads complete
- [x] Reconnect attempts reset only after a remote directory listing succeeds

### IMDb Metadata Lookup (OMDb + TMDB)

- [x] "Fetch from IMDb" in the Media Info dialog: enter an IMDb ID (or paste an IMDb URL) to auto-fill metadata fields
- [x] `src/services/imdb_service.py`: normalizes IMDb IDs, fetches via OMDb, maps to internal NFO field keys
- [x] OMDb is the primary provider; TMDB is an automatic fallback when OMDb has no record (common for brand-new episodes)
- [x] Episode lookups resolve the parent series name (and genres, on TMDB) via a follow-up call
- [x] `src/workers/imdb_worker.py`: runs the lookup on a background QThread (UI stays responsive)
- [x] New settings: `omdb_api_key` and `tmdb_api_key`, entered in Settings → Files → Metadata Lookup (password-masked)
- [x] Uses standard-library `urllib`: no scraping of imdb.com, no new HTTP dependency
- [x] 40 unit tests covering ID normalization, OMDb/TMDB field mapping, and the fallback orchestration

### Bug Fixes (pre-release audit)

The audit fixes listed below are implemented. See [known issues](known-issues.md) for the remaining historical audit notes.

- [x] Host validator now accepts hostnames (e.g. `nas.local`), not only IP addresses
- [x] `test_connection()` supports password auth (previously always required an SSH key)
- [x] SSH `connect()` uses the `TIMEOUT_SSH_CONNECT` constant instead of a hardcoded value
- [x] `is_connection_lost_error()` operator-precedence fix (parenthesized `and`/`or` groups)
- [x] iOS `get()` no longer risks a `NameError` when the fallback path is hit
- [x] Download progress guards against a stale/out-of-range queue index after retries
- [x] `_save_global_settings` no longer drops `max_parallel_transfers` (and now persists the new API keys)

### Menu Bar Status Item

- [x] macOS menu bar icon (template icon with document + swoosh/plane cutout)
- [x] Dropdown menu: live activity status, Open FileSling, Quit FileSling
- [x] Activity status updates live (uploads, downloads, conversions in progress)
- [x] Left-click shows dropdown only (no auto-open behavior)
- [x] Dock icon click (macOS) and taskbar click (Windows) re-shows hidden window

### Close-to-Hide Behavior

- [x] Close button (red ✕) always hides the window: app stays alive in menu bar
- [x] No exit confirmation dialog on close (just hides instantly)
- [x] ⌘Q / File → Quit fully exits the application
- [x] Active transfer confirmation shown only on Quit (not on close)
- [x] Removed `skip_exit_confirm` setting (no longer needed)

### Splash Screen Removed

- [x] Splash screen removed entirely: main window shows immediately on launch
- [x] Deleted `src/views/splash_screen.py`
- [x] Removed `SPLASH_DURATION_MS` constant

### Icon Pipeline

- [x] New app icon with anti-aliased rounded corners (baked into PNG)
- [x] `scripts/generate_icons.py`: generates all sizes (16–1024px) + `.icns` + `.ico` from source
- [x] `scripts/generate_menu_bar_icon.py`: generates monochrome template icon for menu bar
- [x] PyInstaller build uses `.icns` (macOS) or `.ico` (Windows) for app bundle icon

### Windows Compatibility (Platform Abstraction)

- [x] Created `src/platform/` package (macOS, Windows, base stubs)
- [x] Credential storage: macOS Keychain / Windows Credential Manager via `keyring`
- [x] Notifications: osascript (macOS) / QSystemTrayIcon toast (Windows)
- [x] Sleep inhibition: caffeinate (macOS) / SetThreadExecutionState (Windows)
- [x] File reveal: `open -R` (macOS) / `explorer /select,` (Windows)
- [x] Dock/taskbar badge: Qt's `setBadgeNumber` (cross-platform)
- [x] ADB path detection searches Windows SDK locations
- [x] Config stored at `%APPDATA%\FileSling` (Windows) / `~/.FileSling` (macOS)
- [x] QSS themes include `Segoe UI` font fallback
- [x] Windows PyInstaller build job added to CI

---

## 3.4.0 (June 2026)

### Quick Fix: Background Execution + Subtitle Picker

- [x] Quick Fix now runs on a background thread (no more UI freeze)
- [x] Shows "🔧 Fixing" status in the activity panel with progress
- [x] Logged to activity history on completion
- [x] Subtitle track picker: probes streams via ffprobe, shows collapsible track list
- [x] English tracks pre-checked, user selects which to keep
- [x] Selective subtitle removal: keeps chosen tracks, strips the rest (`-map 0:s:N`)
- [x] Fixed cross-thread violations: uses `worker.done → thread.quit → thread.finished` pattern

### Batch Metadata Editor

- [x] Multi-select videos → right-click → "✏️ Edit Metadata (N videos)"
- [x] Shared fields: Artist, Director, Album/Series, Show Name, Season, Episode #, Sort Title, Date, Genre, Description
- [x] Episode # and Sort Title auto-increment per file (toggle checkbox)
- [x] Merges with existing NFOs: per-file titles preserved
- [x] Auto-populates title from filename (strips SxxExx pattern) if not set
- [x] Reports success/failure count on completion

### Sleep Inhibitor

- [x] Prevents macOS idle sleep during active uploads/downloads (`caffeinate -i`)
- [x] Acquires on transfer start, releases when all jobs complete
- [x] Setting: "Prevent sleep during transfers" (default: on, toggle in Settings → Files)
- [x] Released on app shutdown; auto-cleans on crash (child process)

### Settings UI Redesign

- [x] macOS-style toggle switches (`ToggleSwitch` widget) replace all checkboxes
- [x] Animated pill + sliding white knob (150ms ease-in-out)
- [x] Label on left, toggle aligned right (matches macOS System Settings)
- [x] Theme dropdown applies immediately (live preview, no save required)
- [x] Connection tab wrapped in scroll area (no overlap on smaller monitors)
- [x] "Test Connection" button moved to footer (left of Cancel/Save, same size)
- [x] Minimum window size adjusted to 550×600

### Activity Panel Improvements

- [x] Quick Fix shows "🔧 Fixing" + "Processing..." (not "Uploading")
- [x] Conversions show "🔄 Converting" + percentage only (no bogus speed/ETA)
- [x] Done items ordered: most recently finished on top
- [x] Queue order: active → queued → done (latest first)

### Conversion Queue Bug Fix

- [x] VideoConvertManager now syncs queue index on `clear_completed` (stale index bug)
- [x] Activity no longer stuck as "Uploading" after conversion completes

### macOS Tahoe Compatibility

- [x] Removed "SF Pro Text" font family (dropped in Tahoe), fallback to Helvetica Neue
- [x] Suppressed `qt.accessibility.table` warnings via `QT_LOGGING_RULES`
- [x] Added tooltip border for rounded corner rendering attempt

### Code Organization

- [x] Created `src/clients/` package: extracted DeviceClient, ADBClient, IOSClient
- [x] Moved `server_selection_dialog.py` to `src/views/dialogs/`
- [x] Removed dead code: `src/widgets/ui_components.py`
- [x] New files: `sleep_inhibitor_service.py`, `toggle_switch.py`, `batch_metadata_dialog.py`
- [x] Cleared stale `__pycache__` directories

### Testing

- [x] 448 unit tests (up from 149), organized by module
- [x] Test directory mirrors `src/` structure: clients/, controllers/, models/, services/, utils/, views/, widgets/, workers/
- [x] CI: `QT_QPA_PLATFORM=offscreen` for headless Qt test execution
- [x] Fixed `test_keychain_service` to mock `subprocess.Popen` (code refactored to use stdin)

---

## Earlier development notes (before 3.1.0)

### Code Organization Refactor

- [x] Created `src/clients/` package: extracted `DeviceClient`, `ADBClient`, `IOSClient` from models/services
- [x] Moved `server_selection_dialog.py` to `src/views/dialogs/` (all dialogs now in one place)
- [x] Removed dead code: `src/widgets/ui_components.py` (was never imported)
- [x] Services reduced from 11 → 8 (client code extracted to own package)

### Testing Expansion

- [x] Test directory restructured to mirror src/ layout (flat → organized subdirectories)
- [x] 437 unit tests (up from 149) covering:
  - All 3 device clients (ADB, iOS, DeviceClient protocol)
  - All 5 controllers (connection, download, file_operations, transfer, main_window)
  - All 8 services
  - All 6 utility modules (constants, crash_handler, helper, icons, theme, logging)
  - Both models (errors, server_config)
  - Quick Fix dialog, transfer queue widget, download worker

### Architecture Refactor

- [x] Multi-channel SFTP: 3 dedicated channels (explorer UI, metadata, background workers): eliminates thread contention and UI lag
- [x] Async SSH connect via `ConnectionWorker` (eliminates 30s UI freeze)
- [x] Parallel downloads (up to 3 concurrent, each with own SFTP session)
- [x] Batched SFTP stat calls (duplicate detection: 2s → 40ms)
- [x] Size-limited drag-to-Finder (files >10MB skipped, no freeze)
- [x] Async disk usage worker (tree interactive immediately)
- [x] `MainWindowController` decomposed: 1550 → 345 lines
- [x] Extracted: `ConnectionController`, `DownloadController`, `FileOperationsController`
- [x] Extracted: `FolderPickerDialog`, `BatchRenameDialog`, `VideoConvertManager`, `BookmarksBar`, `InlineRenameEditor`, `SearchWorker`, `DiskUsageWorker`
- [x] `DeviceClient` protocol + `ServerConfig` dataclass
- [x] `RemoteFileService` for centralized connection-lost detection
- [x] Unified type annotations (`Optional[X]` everywhere)
- [x] Keychain: password passed via stdin pipe (not visible in `ps`)
- [x] "No space left on device" detection in uploads
- [x] Connection health check skips ADB/iOS (stateless USB)

### Media Management

- [x] Video conversion: H.264, H.265, VP9 with full settings dialog (codec, preset, CRF, audio, container)
- [x] Convert settings: tooltips, "Restore Defaults" button, all fields documented
- [x] Media Info dialog with two tabs: Info (streams) and Tags (editable metadata)
- [x] Edit Metadata via .nfo sidecar files (instant, Jellyfin-compatible)
- [x] NFO auto-detect: movie vs episodedetails vs musicvideo based on filled fields
- [x] NFO People generation: Director/Artist/Performer auto-create `<actor>` entries
- [x] Quick Fix dialog: container change, timestamp fix, subtitle removal (all no-re-encode)
- [x] Detail panel: side panel showing metadata + stream info on file select
- [x] Detail panel hidden by default, toggle with ⌘I, setting to show at startup
- [x] Activity history shows server display name instead of ID
- [x] "Show All Tags" expandable section with every ffmpeg tag + examples
- [x] "+ Add Tag" for custom metadata fields
- [x] Sort Title tag for Jellyfin sort ordering
- [x] Hide .nfo files option in Settings

### UI

- [x] Pill-style buttons (grey default, blue hover) matching Aethra website design
- [x] Pill-shaped search bar, dropdown, bookmarks
- [x] Toolbar: transparent background, no visible container
- [x] Standard Edit menu (Undo, Cut, Copy, Paste, Select All): enables Emojis & Symbols
- [x] "Toggle Detail Panel" in View menu (⌘I)
- [x] Back button disabled during directory load (prevents rapid-fire navigation)
- [x] Exit confirmation with "Quit After Jobs Finish" option during active transfers

### Bug Fixes (Production Audit: 18 bugs)

- [x] BUG-1: SFTP session leak in `_retry_download`
- [x] BUG-2: Batch delete doesn't record activity history
- [x] BUG-3: compress_folders silently ignored with rsync
- [x] BUG-4: cancel_active_transfer deadlock
- [x] BUG-5: iOS fallback loads entire file into memory
- [x] BUG-6: SSH connect blocks main thread
- [x] BUG-7: create_folder path validation broken
- [x] BUG-8: ADB streaming items jump around
- [x] BUG-9: Batch rename doesn't record history
- [x] BUG-10: Settings singleton reset stale refs
- [x] BUG-11: Search cancellation race
- [x] BUG-12: measure_latency inaccurate
- [x] BUG-13: ADB shell injection
- [x] BUG-14: \_reveal_in_finder instantiates Settings
- [x] BUG-16: Binary/decimal unit mismatch
- [x] BUG-17: Breadcrumb HTML-escape
- [x] BUG-18: ADB/iOS retry counter
- [x] Detail panel QThread crash: removed background thread, runs synchronously on dedicated channel
- [x] VideoConvertManager QThread crash: added wait() before deleteLater()
- [x] DiskUsageWorker overflow: Signal(int) → Signal(object)
- [x] ffmpeg busy-wait loop: added time.sleep(0.1)
- [x] QSS parse error (duplicate brace broke all styling)
- [x] Font family: removed unsupported -apple-system

### rsync Fast Transfers

- [x] rsync backend for SSH servers: delta sync, only transfers changed bytes
- [x] Auto-pick fastest method: rsync if available, falls back to SFTP
- [x] Per-file progress via `--progress` flag (compatible with openrsync + GNU rsync)
- [x] Transfer method indicator dot in queue (green=rsync, blue=SFTP, orange=ADB)
- [x] Dot updates in real-time on fallback (green → blue when rsync fails)
- [x] Help → Transfer Indicators legend
- [x] Fixed: remote paths with special characters (parentheses, spaces, brackets) properly quoted
- [x] Fixed: folder uploads preserve the folder (strip trailing slash from local paths)

### iPhone / iOS Support

- [x] iOS backend via `pymobiledevice3` (pure Python, AFC protocol over USB)
- [x] Browse iPhone camera roll (DCIM) in the same explorer UI
- [x] Download photos/videos to any attached server
- [x] Device picker with auto-detect in Add Server dialog
- [x] Handles trust prompt (guides user to unlock + tap "Trust This Computer")
- [x] Bundled in .dmg builds (PyInstaller + CI updated)

### ADB over WiFi: Wireless Android Transfers

- [x] "Connect via WiFi" option in the ADB device setup (enter phone's IP address)
- [x] Runs `adb connect <ip>:5555` to establish wireless session
- [x] WiFi-paired devices appear in the device picker automatically
- [x] `pair_wireless()` and `enable_tcpip()` functions for Android 11+ pairing
- [x] Shows "(WiFi)" in connection status when connected wirelessly
- [x] WiFi IP saved per-server so it auto-connects next time

### Multi-Server Quick-Switch

- [x] Server dropdown in the toolbar: switch with one click, no dialog
- [x] Instant disconnect → reconnect on selection change
- [x] "Manage Servers…" at bottom of dropdown

### Remote Video Convert (ffmpeg)

- [x] Right-click video file → "Convert to H.264" (runs ffmpeg on the server via SSH)
- [x] Queued conversions: queue multiple videos, processed one at a time
- [x] Progress shown in Activity panel with ETA
- [x] Replaces original file with H.264 version when done
- [x] Settings: `-preset fast -crf 18` (visually lossless, fast encode)
- [x] Detects if ffmpeg is installed; prompts to install if missing
- [x] Logged in activity history (action: "convert")
- [x] Runs independently from uploads (both can happen simultaneously)

### UI / Theme

- [x] Modern iOS-inspired dark theme (deeper blacks, softer borders, rounder corners)
- [x] Combo box dropdown with proper padding and rounded items
- [x] Slimmer progress bars (6px), thinner scroll bars (8px)
- [x] Tree items with breathing room (margin between rows)
- [x] Move To dialog auto-expands to current directory
- [x] External drag-and-drop always uploads to current directory (no accidental sub-folder targeting)
- [x] Internal drag (rearrange) still highlights folders as drop targets
- [x] Error logs moved from project-root to `~/.FileSling/logs/errors.json`
- [x] Removed status bar: connection shown by green power button instead
- [x] Server dropdown shows just names (no type icons), auto-sizes to fit
- [x] "Manage Servers…" option at bottom of server dropdown (separator + link to dialog)
- [x] Search bar left padding fixed (magnifying glass no longer clipped)
- [x] Transfer queue: each file gets its own row (no more combining into "file1, file2 (+3 more)")
- [x] Transfer queue ordering: active on top → queued → completed at bottom

### Bug Fixes

- [x] Drop target wrong folder: uses highlighted item only, not pixel position
- [x] Internal drag also used wrong target: same fix
- [x] rsync path quoting for parentheses/spaces/brackets in remote paths
- [x] rsync folder uploads extracted contents: fixed trailing slash stripping
- [x] `dragMoveEvent` network call on every pixel: now skips when hovering same item
- [x] Method dot didn't update on fallback: added `method_changed` signal
- [x] Ghost "Uploading" stuck in queue after transfer completes: fallback scan for in-progress items
- [x] rsync compression flag removed (`-z` slowed local network transfers)
- [x] `cancel_active_transfer` double-fires `_cleanup_and_next`: disconnects signal before explicit call

### Deep Audit Fixes (24 bugs found, all resolved)

- [x] DA-01: TransferWorker emits both `error` and `finished`: potential data loss (file deletion after failed transfer). Fixed: only success emits `finished`.
- [x] DA-02: SFTP sessions leaked after every transfer: eventual SSH channel exhaustion. Fixed: sessions stored and explicitly closed.
- [x] DA-03: iOS async device detection broken. Fixed: simplified to `asyncio.run()`.
- [x] DA-06: Fragile `startswith(remote_base_dir)` for remote/local detection. Fixed: uses `sftp is not None`.
- [x] DA-07: Health check reconnect TOCTOU race with download workers. Fixed: also checks `_download_thread`.
- [x] DA-08: Search results navigation confusion. Fixed: clears `_is_searching` on navigate.
- [x] DA-09: Batch rename silent failure on disconnection. Fixed: shows "Connection lost" warning.
- [x] DA-10/DA-14: `os.sep` used for remote POSIX paths. Fixed: hardcoded `"/"`.
- [x] DA-12: `clear_completed` invalidates progress index. Fixed: `indices_changed` signal re-syncs.
- [x] DA-13: `compress_folders_before_transfer` mutates `_total_bytes`. Fixed: local variable, restores original.
- [x] DA-15: `dragMoveEvent` redundant network calls. Fixed: `_dir_cache` dict, cleared on refresh.
- [x] DA-17: rsync transfers cannot be cancelled. Fixed: `cancel_active_transfer()` terminates process.
- [x] DA-18/DA-19: iOS client OOM on large files. Fixed: chunked 1MB streaming.
- [x] DA-20: Partial download files left as truncated data. Fixed: size verification + cleanup.
- [x] DA-21: Health check reconnect conflicts with DirectoryLoader. Fixed: returns early if loader running.
- [x] Batch rename name collisions: appends `_2`, `_3` suffix to resolve.
- [x] Multi-move self-move check: filters out self-moves with batch warning.

---

## v3.1.0: May 2026

### Bug Fixes

- [x] Download retry doesn't reset `_download_attempts`: fixed: reset to 0
- [x] Drag-to-Finder leaks temp files: fixed: `atexit.register` cleanup
- [x] Health check runs during active transfer: fixed: skips when busy
- [x] `_upload_file` overwrites `remote_dir` variable: fixed: renamed to `target_dir`
- [x] Drop target lands in wrong folder: fixed: coordinate mapping with `mapFrom`
- [x] Rename timer conflicts with drag: fixed: moved to `mouseReleaseEvent`
- [x] "Opened file" log misleading: removed `file_opened` signal entirely

### Code Quality

- [x] Full type annotations across all functions (0 remaining)
- [x] 147 unit tests (services, models, controllers, icons, rsync)
- [x] CI/CD quality workflow (lint + test on every push to dev)
- [x] Removed dead code: `styles.qss`, `DIALOG_RENAME_FAILED`, `shuttle.egg-info/`
- [x] Makefile `format` fixed: removed `autoflake`, uses `black` + `isort` via venv

### UI

- [x] Transfer queue shows destination path (→ /mnt/external/Movies)
- [x] Cancel button styled as "x" (subtle_btn), visible during pending + in-progress
- [x] Extracted icon logic to `src/utils/icons.py`

---

## v3.0.0: May 2026

### New Features

- [x] Auto-reconnect when connection drops (15s health check)
- [x] Latency indicator in status bar (color-coded green/orange/red)
- [x] File type icons (play for video, volume for audio, etc.)
- [x] File info tooltip on hover (full path, size)
- [x] Batch rename: select multiple files, find/replace in filenames
- [x] Drag remote files to Finder to download
- [x] Resume interrupted uploads (skip fully-uploaded files by size)
- [x] Download retry (up to 3 attempts)
- [x] Notification sound toggle in settings
- [x] Dock badge with pending transfer count
- [x] Drop onto a folder to upload directly into it
- [x] Visual drop target highlight on specific folders
- [x] Export/import settings (JSON)
- [x] Per-server download directory and file extension filters
- [x] Compress folders before transfer (zip → upload)
- [x] Skip unchanged files (size comparison)
- [x] SSH key passphrase support
- [x] Password-based SSH auth as fallback
- [x] macOS Keychain integration for credentials
- [x] Multi-select → Download All, Move All, Delete All
- [x] macOS notifications on transfer complete/fail

### Breaking

- [x] Renamed app from Shuttle to FileSling (config path: `~/.FileSling/`)

---

## v2.4.0: May 2026

- [x] Transfer history: persistent log of uploads/downloads, searchable
- [x] Activity history service with "already uploaded?" lookup
- [x] Open in Finder after download (reveal option)
- [x] Confirm before deleting files (single and multi-select)
- [x] Clickable breadcrumb path bar
- [x] Transfer history panel (View → Transfer History)
- [x] Remember window size/position between sessions
- [x] Crash handler with one-click GitHub issue reporting
- [x] Bug fixes: right-click rename, ADB path, ADB disk usage

---

## v2.3.0: May 2026

- [x] Download from server (right-click → Download)
- [x] Download progress in transfer queue
- [x] Duplicate detection for downloads (warns if file exists locally)
- [x] Created `src/workers/` directory (TransferWorker, DownloadWorker)
- [x] Renamed `components/` → `views/`
- [x] Fixed light mode issues (tab bar, icons, status labels)
- [x] Bug fixes: ADB download, ADB delete

---

## v2.2.1: May 2026

- [x] Fixed auto-connect to device (removed: was unreliable)
- [x] ADB path resolved from Homebrew for .app bundles

---

## v2.2.0: May 2026

- [x] Dark and light theme support (Follow System option)
- [x] Diagnostics log moved out of main UI → View menu
- [x] Transfer resilience: auto-retry uploads (3 attempts)
- [x] Queue persistence: don't lose uploads on crash
- [x] Per-server bookmarks with default start folder
- [x] Disk space bar updates per browsed directory

---

## v2.1.0: May 2026

- [x] macOS menu bar (File, Edit, View, Help)
- [x] MainWindow converted to QMainWindow

---

## v2.0.0: May 2026

- [x] Download files and folders from server
- [x] Transfer history logic
- [x] Server selection UI improvements
- [x] ADB: progress bar, refresh explorer, auto-detect device
- [x] Removed file extension restrictions (transfer any file type)
- [x] CI/CD: `.app` and `.dmg` builds via GitHub Actions
- [x] PyInstaller build script

---

## v1.2.0: May 2026

- [x] Duplicate file detection (warn before overwriting on remote)

---

## v1.1.0: May 2026

- [x] Android device support (USB via ADB)
- [x] ADB client that mimics SFTPClient interface
- [x] Device picker with auto-detect
- [x] Keyboard shortcuts (⌘+R, ⌘+N, ⌘+F, ⌘+Delete, etc.)
- [x] Search bar with recursive search
- [x] Connection form widget extracted from settings
- [x] Removed all auto-sync/monitoring code
- [x] Transfer queue with visual panel
- [x] Sortable columns (name, size)

---

## v1.0.0: May 2026 (Initial)

- [x] SSH/SFTP connection to remote servers
- [x] Remote file explorer with drag-and-drop upload
- [x] Settings with multi-server support
- [x] Splash screen, logging, progress bar
- [x] Disk space indicator
