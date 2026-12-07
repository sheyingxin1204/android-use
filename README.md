# Android Use for Codex

在 Codex 中通过 ADB 和 UI Automator 操作 Android 手机，保留原项目的 MCP Apps 屏幕侧栏和操作反馈。本分支优先补齐 Windows 安装与运行支持；Android 点击、滑动和输入通过 MCP 工具执行。

源码来自 [Xiangyu-CAS/iPhone-use 的 Android 分支](https://github.com/Xiangyu-CAS/iPhone-use/tree/codex/android-use)，对应 [zhongerxin/iPhone-use PR #18](https://github.com/zhongerxin/iPhone-use/pull/18)。保留上游 Git 历史、MIT 许可证、作者归属和共享组件，iPhone 代码继续用于兼容性回归。本仓库未实现三端统一插件或鸿蒙驱动。

Android Use 0.1.8 同步了 [iPhone Use 0.3.16](https://github.com/zhongerxin/iPhone-use/commit/3ce9c080534e89fab91a237bf1c53a4a7e9d80a7) 的共享预览界面。Android 继续按真机屏幕比例显示，锁屏或认证接管时清除预览画面。

## Windows 安装

需要 Python 3.10+、Node.js/npm、Google Android Platform Tools 和 Codex 桌面应用。手机开启 USB 调试并授权这台电脑；不需要 root。

```powershell
git clone https://github.com/sheyingxin1204/android-use.git
cd android-use
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_android.ps1
```

安装器在独立的 `~/.local/share/android-use/venv` 安装固定版本依赖，构建屏幕资源、生成 Windows 插件包并通过 Codex CLI 安装。它会检查 Codex 应用内置 CLI，避免调用失效的 npm 旧入口。非默认安装位置可通过 `-CodexPath` 指定可执行文件。

安装后重连或新开 Codex 聊天，确认加载 `android_use` 工具和 `android-use-setup` 技能，再执行连接检查。安装成功不代表当前聊天已经加载新工具，也不代表侧栏已经显示。

## 手机连接与 App 验证

1. `pua_setup(action="status")` 查看设备和当前配置。
2. 多台设备时用真实序列号 `configure`；USB 验收先用 `adb -d get-serialno` 确认目标，不能将 MuMu 等模拟器算作真机。
3. `start` 一次，有任务 ID 就轮询同一任务；`pua_ready(screenshot=false)` 返回 `ready=true` 后操作。
4. 使用 `pua_apps` 核实目标包名，再启动 App，读取实际控件树或截图，按页面证据进行点击、滑动、输入和结果验证。
5. `pua_screen` 打开现有屏幕组件。密码和认证界面由用户接管；失败或结果不确定时先观察，不自动重放操作。

Android 17 某些设备的 UI Automator `deviceInfo` 会返回 `ApplicationSharedMemory not initialized`。本分支仅对这一明确错误，用设备布局、ADB 显示尺寸和前台 Activity 交叉验证元数据；不能核实时停止，不伪造 READY 或执行结果。

可选的 scrcpy 和 FFmpeg 提供连续采集；缺少时使用 UI Automator JPEG / ADB PNG。截图预览可以工作不代表已达到连续视频帧率；实际刷新速度取决于设备和宿主。

详细工具、限制和 macOS 使用说明见 [Android README](android/README.md)。实测范围见 [Android validation](android/VALIDATION.md)。

## 本地检查

```powershell
npm ci --prefix ui
npm run build --prefix ui
npm test --prefix ui
python -X utf8 -m unittest discover -s tests -p "test_android*.py" -v
python -X utf8 scripts/package_android.py --platform windows --validate-only
python -X utf8 scripts/check_screen_ui.py
```

`assets/phone-screen.html` 是构建输出，由 `ui/` 源码生成，不纳入版本管理。安装包、虚拟环境、手机截图、设备序列号和个人运行配置均留在被忽略的本机目录；不得加入提交。

## 上游与许可

- [原始 iPhone Use](https://github.com/zhongerxin/iPhone-use)
- [Android 适配分支](https://github.com/Xiangyu-CAS/iPhone-use/tree/codex/android-use)，本地拉取基线 `da8b64f`
- [MIT License](LICENSE)
- [Android third-party notices](android/THIRD_PARTY_NOTICES.md)
- [Shared third-party notices](THIRD_PARTY_NOTICES.md)

原 iPhone 的英文说明保留在 [README.en.md](README.en.md)，仍需 macOS、Xcode 和可用的 WDA；本次 Windows 支持仅针对 Android。
