# Android validation

## Windows fork

Verified on 2026-10-15 with Windows x64, Python 3.13, Node.js 26.11.1, Google ADB 36.0.2 and an OPPO PLB110 running Android 17. The phone was connected through USB, authorized, and explicitly selected while a MuMu emulator was also online. Native display: 1256 x 2760. Device serials and local paths remain in ignored local state.

### Installation and MCP

- The Windows installer selected a working Codex desktop executable, created/reused the isolated Python virtualenv, built/staged the Android plugin, registered its local marketplace and installed `android-use@android-use-local`.
- Critical installed runtime, launcher, manifest and widget files were compared by SHA256 with the staged package.
- An official TypeScript MCP client connected through the installed PowerShell launcher, initialized MCP, listed all 19 tools, and read the Android MCP Apps resource.
- Startup and READY succeeded on the selected USB device. Android 17's specific `ApplicationSharedMemory not initialized` metadata error was reproduced first, then resolved by the guarded read-only fallback. UI hierarchy, display dimensions and resumed package were checked; metadata failures are not treated as successful actions.

### Project App acceptance

The local Flutter project's current debug APK was rebuilt with its existing local environment configuration and installed with `adb install -r`, preserving app data. Its installed package was verified and launched through Android Use.

The installed MCP runtime passed these checks with UI postconditions:

- Return from the city chooser to the App home.
- Launch the project App and confirm its foreground package.
- Open local merchants from the home entry.
- Open the nearby-merchant map and verify the destination label.
- Use Android system Back to return to the merchant list.
- Scroll the list once; a uniquely selected Flutter semantic heading moved to a different rectangle, proving actual UI movement rather than only command acceptance.
- Return to the App home and capture the resulting screen.

Screenshots and the structured run report are stored only in ignored local `outputs/`. No credentials, device serials, merchant content or screenshots were added to Git.

### Preview evidence

A 10-second read-only check through the installed MCP runtime made 75 frame requests, received 69 responses carrying actual JPEG pixels and observed zero unavailable responses after the first frame. This is a transport observation, not rendered FPS or end-to-end display latency. Pause removed cached pixels; resume was accepted.

No scrcpy or FFmpeg installation was used in this run. The exercised preview transport was the JPEG/PNG screenshot fallback, not continuous H.264 video.

The native Codex MCP Apps host has not been reloaded in this active chat. Plugin registration, resource loading and real-device frame delivery passed; native in-app panel display must be checked after reconnecting the chat. The browser preview harness, if used, is not equivalent to native-host acceptance.

### Continuous video follow-up

The browser initially used screenshot fallback because neither scrcpy nor FFmpeg was present. Official scrcpy 5.0.1 and the FFmpeg-linked Gyan FFmpeg 9.0.2 Windows release were subsequently downloaded into isolated local tooling; their published SHA256 digests matched. The runtime now discovers optional video tool paths from local `runtime.json`, avoiding reliance on the environment inherited by an already-running Codex process. The Windows installer preserves that local configuration when updating ADB settings.

The live MCP frame response then reported `transport=scrcpy`, actual pixels and the real phone viewport. The device log confirmed its H.264 encoder started. During the follow-up the phone disappeared from both `adb devices` and Windows' present Android/USB device inventory. Video capture consequently stopped and preview became unavailable. Stable rendered FPS and end-to-end latency have not yet been accepted; dependency detection and initial encoded-video delivery are the verified scope.

The installed/enabled local plugin was absent from this chat's MCP startup list, which predated installation. No Android MCP startup failure was recorded. Local plugin changes require restarting the desktop application and checking the loaded tools again, following [OpenAI's local-plugin instructions](https://developers.openai.com/plugins/build/plugins). Merely mentioning a plugin in an existing chat does not verify that its tools or native panel are loaded.

### Automated checks

- Android Python suite: 62 tests passed, including real Windows cross-process locks, pipe readiness/EOF, interactive PowerShell MCP, UTF-8/quoted arguments, package isolation and narrow Android 17 fallback behavior.
- Shared ScreenHub suite: 18 tests passed on Windows.
- Widget suite: 58 tests passed; TypeScript and widget build passed.
- Windows package validation and `git diff --check` passed.

### Limits

This is initial driver and App-navigation acceptance. App text entry, login, payments, permission grant/deny flows, physical rotation/folding, Windows clipboard integration, scrcpy video, wireless pairing and long-duration stability were not accepted in this run. macOS/iOS execution was not available on this host.

## Inherited upstream macOS evidence

The upstream Android branch reports Samsung SM-G9500 / Android 9 / USB validation, including Chinese input, selector actions, list collection and native Codex panel preview. Those reports belong to the upstream authors and were not independently repeated here. See the [upstream Android PR](https://github.com/zhongerxin/iPhone-use/pull/18).
