# Desktop Stats for Windows

## 0.26.0-preview.46

When Windows temporarily rejects a top bar after wake or an Explorer restart, Desktop Stats retries up to six times over about two minutes. Unlocking the desktop or leaving memory protection gives missing bars another chance to reconnect. Manually paused or disabled bars stay off.

## 0.26.0-preview.45

Preview.45 includes the changes from preview.43 and preview.44.

### AI experiments

Open **Experiments** (实验监控) on the left of Settings, press **Ctrl+7**, use the tray menu or search for `experiments` with **Ctrl+K**. **Monitor** shows available and total VRAM, GPU utilization, temperature and power for each reporting GPU. It lists detected training, inference and evaluation tasks with their progress, elapsed time, estimated time remaining and status. A dash means a reading is unavailable.

**Monitoring**, **Reduce overhead** and **Task notifications** start enabled. While a task is running, **Reduce overhead** sets a minimum background hardware sampling interval of two seconds, even when adaptive sampling is off. Desktop Stats leaves the experiment and its resource settings alone. Memory protection pauses monitoring. Turn off **Monitoring** to pause all sources and snapshot updates without removing their settings.

Local detection checks known launchers, framework names and arguments, including PyTorch, vLLM and lm-eval. If a job specifies `--output_dir` or `--output-dir`, Desktop Stats can read a recent `trainer_state.json` in that directory. A custom script may go undetected. Use **Sources** to add a progress file, device snapshot or SSH host. The eight-source limit applies across all three types.

#### Adjust the refresh interval

In **Experiments → Monitor → Refresh interval**, choose **1 s** for a check every second. Other choices are 2, 5, 10, 30 and 60 seconds. **Auto** keeps the original intervals.

| Source | Auto |
| --- | --- |
| Local tasks and progress files | 6 s |
| Device snapshots and outgoing updates when sharing is on | 10 s |
| SSH hosts | 30 s |

Each source updates as soon as it responds. If the previous check is still running, Desktop Stats skips that check. After a failure it waits longer before retrying. At 1, 2 or 5 seconds it tries to reuse a trusted SSH connection.

The interval controls how often Desktop Stats checks sources and writes shared snapshots. Hardware sampling and updates on other devices have their own schedules. For example, checking every second still shows the same snapshot until the sender publishes a new one.

#### Rename a source

In **Sources**, choose **Rename** beside this PC, an SSH host, a device snapshot or a progress file. Enter up to 32 characters and select **Save**. To restore the default, clear the name and save. The display name stays in the local profile. The SSH alias remains visible below a renamed host. Connection settings, file paths and reported GPU models stay the same.

#### Read a progress file

Choose **Progress file → Choose file** and select a regular file on a fixed local drive. Supported formats include JSON, JSONL, NDJSON and text logs. A small JSON file can contain a single record like this.

```json
{"kind":"train","state":"running","global_step":250,"max_steps":1000,"elapsed_seconds":600}
```

This example shows 25% progress and an estimated 30 minutes remaining at the same pace. Supply `eta_seconds` when the training tool has a better estimate. A log can also report a counter such as `step 250/1000`. Use `state` values of `running`, `completed` or `failed` to report the outcome explicitly.

Local JSON files must fit in 128 KiB. For larger line-oriented logs the reader checks the last 128 KiB and up to 128 recent lines. It skips links and cloud placeholders. An unfinished file source with no update for over 15 minutes appears stale.

#### View another PC’s snapshot

1. On the PC running the tasks, open **Sources → Share this PC’s snapshot → Choose location**. Pick a new, dedicated `.json` file in a folder the other PC can read. Use a different file for each PC.
2. On the viewing PC, open **Sources → Device snapshot → Choose file** and select that same file. In **Auto**, each PC checks or writes the file about every ten seconds. If a snapshot is over 90 seconds old, check the source PC, shared folder and both clocks.
3. Select **Stop sharing** on the source PC to stop updates. The last file stays in place.

Sharing is off by default. A snapshot contains the timestamp, local GPU readings and local task summaries. It excludes process IDs, accounts, paths, command lines, manually added logs and other machines’ data. Source choices are stored separately in `experiments.json` in the local profile.

#### Connect through OpenSSH

Use a trusted alias listed explicitly in a `Host` entry in your OpenSSH config. The Windows OpenSSH client must already recognize the host key and connect without prompting. GPU readings need `nvidia-smi` on the remote machine. Use a trusted direct configuration without Include, Match, ProxyCommand, LocalCommand or KnownHostsCommand. Enter the alias in **SSH host** and choose **Add host** to use the default OpenSSH configuration, or **Pick config** to select a different trusted configuration file.

The two fields together represent `alias [absolute-path]`. An alias alone queries NVIDIA GPUs and recognizable compute processes. To include progress, put a small remote JSON file’s absolute path in the second field. Path components may contain letters, digits, spaces, dots, underscores and hyphens. Use a direct path without `..` segments. Leave credentials and commands out of both fields.

A generic Python process on a remote GPU does not identify the type of job. Use the optional progress file to provide task details.

#### Understand task notifications

Desktop Stats can notify you when a previously running task reports completion or failure. When a job disappears from two consecutive successful checks, **Ended** means its outcome is unknown. A lost connection, stale snapshot or read error never counts as a completed task.

### Top bar and workspace scenes

Drag a reading on the top bar to reorder it. To resize a reading, grab its edge nearest the center of the screen. Use the right edge on the left side and the left edge on the right side. Double-click that edge to restore automatic width. **Top bar → Width** also lets you set the width of the selected item. Readings and units keep enough space as labels shrink.

Hover over a reading to see up to the last 60 seconds of data. The detail chart shows the actual span of the samples if less than a minute is available. Amber indicates high load or a reading near its threshold. Red marks a confirmed alert or memory pressure. The bar keeps these urgent readings visible first when space is tight. Open **+N** for the remaining readings.

Open **Workspace scenes**, preview **Everyday**, **Office**, **Gaming**, **AI experiments**, **Performance** or **Battery focus**, then choose **Use scene**. The AI scene puts GPU readings on one widget and memory and commit headroom on another. Applying a scene preserves your monitoring sources and preferences.

### App health

Open **Protection & replay → App health** (保护与回放 → 运行健康) to check Desktop Stats’ CPU and memory usage, supervisor status, recent recovery and low memory protection. The **Alerts** and **Incidents** tabs remain available in the same window.

## 0.26.0-preview.42

### Alerts and incident replay

Press **Ctrl+1** and choose **Overview → Protection & replay**. You can also open it from Preferences, press **Ctrl+K** and search for `alerts`, or use the tray menu. In Chinese, choose **运行概览 → 保护与回放** or **偏好 → 保护与回放**.

On **Alerts** (预警设置), use **− / +** to adjust a threshold or turn an individual rule off. Changes save immediately. Resource alerts, all five rules and notifications start enabled. Commit headroom is the difference between the Windows commit limit and the current system commit charge.

| Reading | Default trigger | Clears at the default setting |
| --- | --- | --- |
| Available RAM | ≤ 3 GiB | ≥ 3.5 GiB |
| Commit headroom | ≤ 4 GiB | ≥ 4.5 GiB |
| VRAM in use | ≥ 95% | ≤ 92% |
| CPU temperature | ≥ 95 °C | ≤ 92 °C |
| GPU temperature | ≥ 87 °C | ≤ 84 °C |

A rule must hold for at least five seconds. A missing reading interrupts the count. Temperature and VRAM alerts request their sensors even when hidden from widgets and the top bar. They need a fresh sample to confirm the condition. RAM and commit alerts clear 0.5 GiB above the chosen threshold. VRAM and temperature alerts clear three percentage points and 3 °C below their thresholds, respectively. Each rule has a five-minute cooldown. Turning off **Notifications** silences desktop alerts while recording continues.

On **Incidents** (事件回放), select an alert, memory protection event, unresponsive window, exit or restart. Time is relative to the event. Choose **Refresh** to include more recent samples. The table can show up to 30 seconds before and 30 seconds after the event. Missing readings appear as a dash. A crash, suspension or delayed restart can leave part of the interval empty.

The active profile keeps up to 64 local records in `incidents`, separately from History. It uses `health-tail.json` for recent context and `protection.json` for these preferences. **Log top processes** (记录进程) starts enabled. The recorder checks at most once every ten seconds outside low memory protection. It can attach a snapshot up to 30 seconds old with at most three process names and their private memory usage, ranked by private bytes. Paths and command lines are excluded. Turn the option off to stop new process snapshots. Existing incidents retain the details already saved.

### Adaptive sampling

**Adaptive sampling** (自适应采样) starts enabled. The panel shows the current interval and mode. When the control panel and top bar details are closed and no edit or inspection is active, Desktop Stats uses available readings to adjust the interval.

| Background mode | Entry condition | Minimum interval |
| --- | --- | --- |
| Idle | CPU and GPU load below 20% with RAM and VRAM usage below 85% for 30 seconds | 3 seconds |
| Busy | CPU or GPU load at least 85%, or RAM or VRAM usage at least 90%, for 4 seconds | 2 seconds |

Idle ends when load reaches 30% or memory usage reaches 85%. Busy normally ends after ten seconds below 70% load and 85% memory usage. Both modes keep a longer user interval, pause decorative motion and space diagnostic exports at least six seconds apart. Short peaks between samples can be missed. Opening the control panel or top bar details restores the saved interval outside low memory protection. The **Reduce overhead** switch for experiments works independently of adaptive sampling.

### Memory protection and recovery

The desktop checks available RAM and commit headroom once a second regardless of alert and sampling preferences. Below 1.5 GiB of available RAM or 2 GiB of commit headroom, startup waits. A running desktop pauses hardware readers, process snapshots, regular history writes and motion. Only RAM and commit readings refresh on the desktop every five seconds. Protection events can still be recorded.

If RAM stays below 512 MiB or commit headroom below 1 GiB for three seconds, the desktop can close to release memory when no edits or drags are pending. Resuming requires at least 2 GiB of available RAM and 3 GiB of commit headroom for 30 consecutive seconds.

The supervisor checks its own background desktop worker every five seconds. It allows 60 seconds for startup and waits for at least 45 seconds without a UI heartbeat before checking the window. A **Not responding** entry can appear even if the window recovers on its own. Replacement requires a window owned by that worker, a Windows hang indication, repeated probe timeouts over at least 30 more seconds and an unchanged heartbeat that permits recovery.

The supervisor skips forced recovery during settings edits, a visible settings window, a drag, modal UI, debugging, a locked or disconnected desktop, or insufficient memory. A long gap in checks restarts observation. If heartbeat monitoring is unavailable, the supervisor can still recover from a crash. It never targets other applications.

Crashes and confirmed hangs share three background retries in ten minutes, with minimum delays of 30, 60 and 120 seconds and the same stable memory requirement. After the limit, open Desktop Stats manually. A normal exit, sign-out, upgrade or uninstall cancels recovery. Use `DesktopStats.exe --quit` to cancel a wait. Use `--status` to check `health`, `watchdog_ready` and `watchdog_armed` on a running desktop, or inspect `recovery.log` in the profile.

## 0.26.0-preview.40

### Low memory and recovery

During a desktop session a small supervisor waits for the worker process to exit. It does not load Qt or collect hardware data. The worker checks physical memory and system commit headroom once a second.

| Condition | What happens |
| --- | --- |
| Available RAM below 1,536 MiB or commit headroom below 2,048 MiB | Startup waits. An open desktop pauses hardware, history writes, process monitoring and motion. Only RAM readings refresh every five seconds. |
| Available RAM below 512 MiB or commit headroom below 1,024 MiB for three seconds | The desktop closes to release memory when no settings edits or widget drags are pending. |
| Available RAM at least 2,048 MiB and commit headroom at least 3,072 MiB for 30 consecutive seconds | Sampling or the desktop resumes. A long gap in readings resets the timer. |

An unexpected worker exit triggers a background restart after the safe interval. The supervisor allows three retries within ten minutes, waiting at least 30, 60 and 120 seconds respectively. A normal quit, sign-out, upgrade or uninstall stops recovery. After the retry limit, open Desktop Stats manually. Recovery requires the supervisor to remain running. A crash can lose unsaved edits.

Use `--status` to inspect `supervised`, `memory_protection` and `memory_level` on a running desktop. While startup or recovery is pending, the response reports `running=false` and `recovery_waiting=true`. Use `--quit` to cancel the wait. Recent restart decisions are in `recovery.log` in the selected profile. The standalone `--headless` sampler, storage reader and self-check run without a supervisor. To upgrade without opening the new desktop, run `DesktopStats.exe --install-no-launch` from the extracted release.

## 0.26.0-preview.39

In **Widgets → Contents**, choose **Row** for a slim horizontal strip. The preset starts at 24 px high and keeps the widget on its current display with the same docking preference. Drag the bottom edge up or enter **16** in the height field for the thinnest strip. The same gesture works in **Automatic**. Use the right edge for width, or the corner for both dimensions.

The text scales with the widget. The strip keeps values and units visible, shortening or hiding labels as needed. Hover over a reading for its full name. The title and chart settings return when the widget is tall enough. Preview zoom affects only the editor.

If the row would be too narrow, the editor widens the strip just enough to fit all readings. On a display that cannot fit a single row, the widget wraps its readings to keep them visible.

## 0.26.0-preview.38

In **Widgets → Contents**, choose **Automatic**. Drag the right edge, bottom edge or blue corner of the widget in the preview. The size and row count update as you drag. Four readings can form a two-by-two grid, a single wide row or a narrow column. Press Esc to cancel. Release to update the draft and apply it to the desktop when ready. The zoom controls change the preview scale only. A fixed row, column or manual layout keeps its arrangement until you select Automatic.

On the unlocked desktop, drag the lower right corner of the widget to resize and save directly. The existing arrangement setting still controls whether the other widgets move after resizing.

In **Position & devices**, click a monitor to keep the widget there. Choose **Primary display** to follow the system setting, **Automatic** to follow a drag, or **All displays** for one copy per screen. Copies share content and size. You can move them separately. If a specific display disconnects, the widget stays on the primary display until it reconnects. A widget with a display assignment appears outside a combined panel. For different content on each display, duplicate a widget and assign the two widgets separately.

## 0.26.0-preview.37

Under **Widgets → Contents**, the preview starts at 100% and scales down if needed. Use the minus and plus buttons to zoom. Click the percentage to reset. Only the width and height fields or resizing in **Edit layout** change the actual size.

In wide windows, select a row to see its recent values. The chart uses up to 40 samples for the selected device, in the widget’s display units. Gaps mark missing data. Hover over a name for the original sensor name, or search for either name in **Add items**. Quick add offers available readings when the list has room. Select, hover or use the keyboard to reach the reorder and remove buttons.

In **Top bar → More settings**, choose the displays and size, change icon motion or import a layout. The display selector lists hardware model names below familiar display names. The preview shows how the readings fit. Drag them to reorder.

## 0.26.0-preview.36

Open Preferences with Ctrl+6 and choose Frosted. New profiles start with 22% grain and 55% light transmission. Previously saved styles are preserved. Drag either slider for a live preview or use the arrow keys, Home and End. Apply preferences saves both values. Revert discards your pending preferences. Grain at 0% removes the texture. Light transmission at 0% makes the panel opaque. At 100% a thin tint remains for legibility. If Windows transparency is unavailable, the window keeps a solid background. Desktop and top bar skins have independent controls.

In Desktop widgets, open Sources & position to check a reading, select devices or choose a location. Expand missing readings for diagnostics. In Top bar, select a group to edit it on the right. Scroll within either column to reach additional items in wide windows. Small windows stack the panels.

## 0.26.0-preview.35

Open Preferences with Ctrl+6. Select Minimal, Studio dark or Glass and visit another page to see the result. Apply preferences saves the choice. Revert discards pending preferences, keeping desktop and top bar edits intact.

Minimal and Glass follow the selected light or dark mode. Studio dark keeps the panel dark, so the light and dark controls affect desktop widgets and the top bar. Glass uses a gradient background when Windows transparency is unavailable. Disabling animations in Windows also disables button rebound.

## 0.26.0-preview.34

Press Ctrl+K to find a page, widget or history metric. Try `cpu temp`, select a result with the arrow keys and press Enter. Ctrl+1 through Ctrl+6 open the original pages and Ctrl+7 opens Experiments. A dot beside an editor means changes are waiting to be applied. Opening a different page keeps the draft intact.

On Overview, hover over a chart to see all six readings at the same instant. With a card focused, use Left, Right, Home or End. Move the pointer away or press Esc to return to live readings. Compare usage opens CPU, GPU and memory history together.

In History, choose a label in the legend to make that reading the primary series. The summary follows the primary series. Click its peak or minimum to inspect the corresponding time bucket, then press Esc to dismiss the readout. Use × to remove a comparison.

In Sensors and sources, press Ctrl+F and separate search terms with spaces. A clock identifies readings with a matching history series. Click the row or use Down and Enter. Esc clears the search first. With the search clear, Esc or Alt+Left returns to the page that opened the browser.

## 0.26.0-preview.33

Open Overview to see load trends and cooling together. Codex shows account cards, task details and quota history. Both pages use the preview.31 layout. In short windows, find their shortcuts in the sidebar. Hover over Codex in the top bar or click to pin it. The details keep the solid background introduced in preview.32.

In Desktop widgets, the preview sits beside the controls in wide windows. Narrow the window to stack them. Open the layout editor for precise placement. In Top bar, select a reading below the preview to edit it. The illustrated background is part of the editor only.

Use the controls above the history chart to choose a reading, comparison and time range. Choose a light or dark preview in Preferences to change the theme. In Sensors and sources, filter by availability and hover over a row to see its source and diagnostic details.

## 0.26.0-preview.32

Hover over Codex in the top bar for details or click it to pin the panel. Its solid background follows the app theme, including when the top bar is fully transparent. Switch accounts in the panel. The main Codex page also has expandable session and quota details.

Open Desktop widgets to adjust readings, dimensions and layout beside the preview. Choose Appearance for material and display options. Sources & position includes units, placement and desktop defaults. The top bar editor opens on Bar readings. Choose Appearance to compare styles, or Bar settings for display selection, motion and integrations.

History shows the latest sample, plot, averages, extremes and coverage together. Open Sensors and sources to check a reading. Hover or use keyboard focus on a row for the full source and diagnostic details. The back arrow returns to the previous page.

## 0.26.0-preview.31

While a Codex task runs, the top bar, hover panel and main Codex page share one clock. Running time and retry countdowns update every second independently of hardware sampling. A completed task retains its final duration. After sleep the clock returns to the elapsed time since the task started. Local task status is checked once per second. Automatic quota queries retain their separate 30-minute interval.

## 0.26.0-preview.30

Press Ctrl+1 to see current CPU, GPU and memory readings with averages and peaks for the available samples. Select a reading for its history. Use Compare in history to plot fan speed with CPU and GPU temperatures. Blank segments indicate missing readings. Small fluctuations have a minimum display range.

Press Ctrl+2 to compare Codex accounts. A check mark identifies the selected account. The task panel shows its most recent activity, elapsed time and tool calls. Dashes in the usage chart mean there is no observation for that day.

In Widgets, expand a row to change display options, sources, units or placement. Preferences groups appearance, startup and sampling with links to sensors, saved layouts and previous versions.

## 0.26.0-preview.29

Use Ctrl+1 for Overview or Ctrl+2 for Codex in Desktop Stats. From the command line use --overview or --codex. Select an account and use the task picker to inspect concurrent sessions. Weekly and five-hour limits are shown when available. The weekly forecast uses observations collected during this run. Account and session identifiers are included in the optional clipboard summary.

The page and the bar share one source. When Codex status is off, choose Read on this page for temporary access. Leaving the page ends the temporary reader and keeps the previous bar configuration intact.

## 0.26.0-preview.27

Open Overview with Ctrl+1 in the main window. Each graph uses its own scale for up to 40 existing samples. Select a card to view ten minutes of history. Compare opens the displayed fan, CPU temperature and GPU temperature together. The overview updates only while shown. CPU share for Desktop Stats is normalized across logical processors.

Bar settings include three motion modes. Fan only respects existing fan settings. Individual switches preserve the effect and speed of grouped and paired icons. Game mode pauses motion on all bars while a foreground full-screen application occupies a display with a bar. Numeric readings continue. Use Apply to save. Layout JSON includes display and sensor bindings. Review these before sharing. Imports stage only the bar draft and preserve bar activation, Codex and power visibility.

Codex shows observed decreases in weekly quota in percentage points over the last seven local dates of this session. Estimates require at least three current observations, an hour of coverage and two percentage points of change. Gaps longer than 90 minutes, resets and credit increases interrupt the calculation. Days with insufficient data stay blank. Estimates depend on recent usage and are not guarantees. The app sends no additional queries and discards these observations when Codex monitoring stops.

## 0.26.0-preview.26

On supported Windows desktops, [DirectComposition](https://learn.microsoft.com/en-us/windows/win32/api/dcompanimation/nf-dcompanimation-idcompositionanimation-addrepeat) rotates cached fan artwork independently of the other top bar icons. The numeric RPM still follows the sensor interval. Blade speed is illustrative. Dragging, previews and unsupported devices use the existing Qt animation. Hiding the bar, disabling motion or a zero or missing reading stops rotation.

Run `DesktopStats.exe --status` to check `fan_compositor` for each bar. The counters show active rotors, application updates and texture uploads since the bar was created. They do not count displayed frames. A nonempty `fallback` indicates an unavailable graphics path.

## 0.26.0-preview.25

The History page can display a local day from the configured retention window. The oldest available day may be partial. Choose up to three additional metrics. Lines with different units use separate scales mapped to 0–100%. A constant line sits at the midpoint. Hover to see the original values. Summary statistics use the primary metric. Missing observations remain blank.

In top bar options, select a display and enable its independent layout. Choose visible metrics from the common list and customize order, side, sizing and transparency. Apply to save. Turning this off restores the shared layout. Windows display names and physical disk numbers can change after reconnection or hardware replacement.

NVMe lifetime data comes from the [Windows health log](https://learn.microsoft.com/en-us/windows/win32/api/nvme/ns-nvme-nvme_health_info_log). Transfer latency uses Windows Performance Data Helper. Idle or unavailable intervals stay blank. [Interface link rates](https://learn.microsoft.com/en-us/windows-hardware/drivers/network/mib-if-row2) describe the reported connection. Discards are local interface counters. No network probes are sent.

## Installation

Use the Windows x64 package for this version, verify it against the accompanying SHA256SUMS file and extract the entire archive. Save pending edits, exit the previous instance from the tray and run DesktopStats/Install.cmd.

- Open the top bar options to enable **Codex status**. Hover over the icon or a profile to inspect activity. Click to pin the panel and switch between profiles or concurrent tasks. Press Escape to close it.
- The optional view reads local task metadata and asks the installed Codex CLI for account details and available limits. Quota refresh runs about every 30 minutes or on demand. A quiet task may still be running. The panel only reports an overload retry when the local log records it.
- Copying a diagnostic summary places the account email and conversation and turn identifiers on the clipboard. Review these details before sharing. The app does not send the summary automatically.
- The independent power overview uses the sensors available on the device. Battery flow and adapter readings have separate labels. Missing adapter readings stay unavailable.
- The desktop app batches history writes every five seconds and flushes pending samples on normal exit. Review older program backups in preferences. The three most recent recoverable versions are protected.

## Desktop widgets and appearance

Small, configurable **native Windows desktop widgets**, with configurable materials and real hardware readings. Original application source under PolyForm Noncommercial 1.0.0; see ../LICENSING.md for scope and exceptions. Development candidate **0.25.0-preview.2** adds colored, smoothly state-driven local icon feedback while retaining detail inspection, device-scoped histories and saved-layout checks across fresh processes. Local history, previewable workspace scenes and guided source diagnostics remain available. The skin chooser retains complete miniature desktop scenes; menu-bar details are organized by hardware module. Network transfer, disk I/O and battery-side input/output offer paired inline or stacked readouts. Detail charts show real amplitude scales, peaks and available sample timing; paired channels share their scale. Quantity-specific vector icons distinguish fans, temperature, power, frequency and transfer direction. Desktop widgets, menu bar and preferences save independently; existing styles and precision layout remain available. The vector icon preserves the approved Niangao face. This is a preview, not a stable public release; successful native requests are not visual proof of blur.

Windows settings and menu-bar details share an alpha-zero native raster host and transparent Qt Quick foreground. They now use the WUJI Workbench material sequence: DWM transient-window backdrop (type 3), full client-frame extension, verified type readback, black native background and transparent foreground. No accent-blur fallback is substituted for these two hosts. Their foreground remains Qt Quick rather than WUJI's WebView2. Windows 11 detail corners request the system's smooth rounded clipping; unsupported or failed requests retain the rounded-mask fallback. UI symbols use one pinned Lucide set, while the original Niangao brand artwork remains unchanged. Failed native setup or background painting selects a readable solid fallback.

No browser, WebView, web server, Rainmeter, Python installation or cloud account is required by the packaged app. Qt Quick renders native windows with DPI-scaled typography and vectors.

Menu-bar detail windows prepare their retained native material while hidden, then publish the matching foreground coating before showing. First-frame and hover activation adopt this setup without a delayed material switch. A failed initial request stays readable for that opening; explicit policy/compositor recovery keeps finite retries. Fullscreen mode blocks late hover or click events from reopening a detail panel. Closing hides a panel before attempting native cleanup, including cleanup failures.

## 安装与使用

0.26.0-preview.12 保留所选检测频率，每轮用原生批量查询更新网卡清单、连接状态和
上下行计数。接口变动、断线、计数器回退会重新建立速率基线，不将断测补成零。
关闭图表时，桌面组件和编辑预览不再传递无用的历史采样；当前读数继续刷新，重新
开启图表会立即读取最新历史，编辑窗口缩放时仍保留原有预览冻结行为。

0.26.0-preview.11 的软件排行改为 Windows 批量进程快照。CPU、内存、GPU 和专用显存
分别显示占用前五的软件，同名进程合并，CPU 百分比按整机容量计算。仅在详情打开时
约每秒采集，关闭即停止；首次 CPU 读数通过短间隔建立基线，GPU 则保留完整速率窗口。
排行不写入历史、设置或导出。无法识别名称与权限不足分别说明，不填造占用。
顶部栏详情在后台提前加载，首次打开无需重复编译；既有图标、动效及配置保持不变。

1. 解压发布包，保留 DesktopStats.exe 与 _internal 在同一目录。双击运行，或用 Install.cmd 安装。升级前先应用或撤销待保存设置；旧版本如不能安全自动退出，请从托盘退出后重试。安装先准备新目录，再换入并保留原版备份；准备、替换或注册失败会尝试回滚并明确记录未完成的步骤，配置文件保持独立。
2. 在左侧打开**桌面组件**，在组件列表旁按 **＋** 添加模板。选中组件后，在同一页查看预览和指标，并调整皮肤、透明度、标题及大小。窄窗口可上下滚动。
3. 点击 **卡片 / 横条 / 竖条** 一键选择布局。**＋添加指标** 支持连续选择，点击“添加所选”才一次加入；取消或 Esc 不更改组件。每组件最多六项，同一模板可重复添加。
4. 默认使用自适应排列，拖动指标调整顺序。需要手工编辑时展开 **调整布局**；开启 **自由摆放** 后，拖动有边缘/中心吸附和参考线，按住 Alt 临时关闭吸附。拖到另一项中央可交换位置，拖动选中项的小角可调整其区域。
5. 按住 Ctrl 点击多选，再使用 **对齐与均分**。重叠或空间不足的操作不会部分提交；新增指标会保留手动摆放的旧位置，没有空位时向下扩展。移除指标不重铺剩余项。
6. 在组件页直接修改精确宽高，或在 **调整布局** 画布拖动右下角调整真实宽高，内部自动布局随尺寸重排。**适合 / 100% / Ctrl＋滚轮** 只调整编辑显示比例；普通滚轮滚动内容。移动主窗口边缘时暂缓昂贵预览重绘，停下后恢复到最终尺寸，编辑输入和草稿保留。
7. 使用画布底部 **撤销 / 重做** 或 Ctrl+Z / Ctrl+Shift+Z 回退草稿操作。连续标题输入或滑条调整合并为一步；拖动只在松手提交，Esc 可取消当前拖动。**应用到桌面 / 应用顶部栏 / 应用偏好** 只保存当前区域；**恢复** 也只撤销当前区域。其他区域的草稿和撤销记录保留。导入或恢复默认会明确进入“将替换全部设置”预览，点击 **应用全部设置** 才整体保存；取消可回到之前的草稿。
8. 指标清单保留完整名称和实时值，可点选、排序或移除；数据来源与单位、位置等较少使用的选项按需展开。调整皮肤、透明度或圆角时，现有桌面组件即时预览；点击固定底部的 **应用到桌面** 或 Ctrl+S 才保存。关闭整个设置窗口会恢复已保存外观，未保存草稿仍可重新打开继续修改。布局、设备、采样等其它设置在应用后生效。
9. 在 **桌面组件 → 桌面默认设置** 调整组件的全局材质、大小、布局和磁吸；**偏好** 首屏设置语言、深浅外观、登录启动及检测间隔，**传感器与来源** 查看真实通道和来源。托盘“退出”完全关闭软件。

### 实验进度与跨设备监控

从设置左侧或托盘菜单打开**实验监控**，也可按 **Ctrl+7** 或用 **Ctrl+K** 查找。年糕会根据常见启动器、框架与参数识别任务。自定义脚本未被识别，或监控概览只显示耗时时，可在**来源管理**中添加进度文件。所有文件与远程主机合计最多 8 个来源。

在**实验监控 → 监控概览 → 刷新间隔**中选择 **1 秒**，即可每秒尝试查询一次。也可选 2、5、10、30 或 60 秒。选**自动**可恢复原有间隔。

| 来源 | 自动刷新间隔 |
| --- | --- |
| 本机任务、进度文件 | 6 秒 |
| 设备快照、已开启的本机快照共享 | 10 秒 |
| SSH 主机 | 30 秒 |

每个来源返回数据后立即更新。上次查询还没结束时，会跳过该来源本轮查询。读取失败后会延长重试间隔。选择 1、2 或 5 秒时，年糕会尝试复用可信的 SSH 连接。

刷新间隔控制来源查询和已启用的快照写入。硬件采样和其他设备的数据更新各有自己的频率。即使每秒查询一次，共享端写入新快照后才能看到新数据。

在**来源管理**中，点本机、SSH 主机、设备快照或进度文件旁的**重命名**。输入最多 32 个字符，点**保存**。清空并保存即可恢复默认名称。显示名称只保存在本机。SSH 主机的新名称下方仍会显示原别名，连接设置、文件路径和 GPU 型号保持不变。

**进度文件**支持本机固定磁盘上的 JSON、JSONL、NDJSON 和文本日志。JSON 文件上限为 128 KiB。较长的日志只检查末尾 128 KiB 中最近的 128 行。下面的记录表示已用 600 秒完成 250 步，共 1000 步，按当前平均速度预计还需 30 分钟。

```json
{"kind":"train","state":"running","global_step":250,"max_steps":1000,"elapsed_seconds":600}
```

如果任务自行估算剩余时间，可以用 `eta_seconds` 提供秒数。任务结束时可将 `state` 更新为 `completed` 或 `failed`。连续两次成功读取都找不到之前运行的任务时，年糕会标为“已结束”，此时无法判断成败。设备离线、文件读取失败和数据过期都不会触发结束通知。

**共享本机快照**默认关闭。在运行任务的电脑选择双方都能访问的文件夹，为每台电脑新建一个专用 JSON 文件。在查看端点**设备快照 → 选择文件**，选择相同文件。快照超过 90 秒未更新会标记为过期。快照包含时间、本机 GPU 读数和本机任务摘要，排除进程号、账号、路径、命令行、外部日志和其他设备的数据。**停止共享**会停止写入，保留最后一份文件。

**SSH 主机**需要 Windows OpenSSH 已信任主机密钥、可免交互登录。GPU 读数需要远端可运行 `nvidia-smi`。请使用可信的本地直连配置，配置中不能包含 Include、Match、ProxyCommand、LocalCommand 或 KnownHostsCommand。在主机别名栏填入配置文件明确列出的 `Host` 别名。点**添加主机**使用默认 OpenSSH 配置，点**选配置**可指定其他可信配置文件。不要输入密码、命令或 IP 地址。

两个输入框对应 `别名 [绝对路径]`。只填别名时，会读取 NVIDIA GPU 和可识别的计算进程。仅凭通用 Python 进程名无法确定任务类型。要补充进度，可在第二栏填写远程 JSON 绝对路径。文件名与目录名可含中文、字母、数字、空格、点、下划线和短横线，勿用 `..` 跳转目录。

### 顶部栏与运行健康

拖动顶部栏指标主体调整顺序。左侧指标拖右边缘、右侧指标拖左边缘可调整宽度，双击同一边缘恢复自动宽度。悬停查看详情时，趋势图按实际时间显示最近 60 秒内的读数。橙色提示高负载或接近预警值，红色提示已确认预警或内存压力。空间不足时，顶部栏会优先保留红色预警项，点 **+N** 可查看其余读数。

从**运行概览**或托盘打开**保护与回放 → 运行健康**，可查看程序自身的 CPU 和内存占用、守护状态、最近恢复记录与低内存保护状态。

### 顶部栏组合读数

选中 CPU 或 GPU 指标后，打开 **放在一起显示**。可一键加入使用率、温度与功耗，也可从同一硬件的读数中选择最多四项。主指标保留在首位，其余项可调整顺序或移除；清除附加项即可回到原来的单项显示。每组沿用同一个显卡选择、单位和显示样式，拖动、溢出收纳与悬停都以整组为单位。缺测项显示“—”，不会从另一块显卡借数。混合温度、功率的组合使用数字、图标或趋势等样式，不将不同单位当成同一个百分比仪表。

列表每项右侧的调整按钮打开该项设置，垃圾桶移除当前项，误删可撤销。组合窗口内的修改先暂存，点击 **确认** 才提交到顶部栏草稿，再点击 **应用顶部栏** 保存；**取消**、Esc 或点窗口外部不提交。保存失败保留输入，组合在别处被更改时会提示重新打开，避免互相覆盖。

### CPU 详情与可选动效

悬停 CPU 组或 CPU 指标可查看逐 **逻辑处理器使用率**，编号从 CPU 0 开始。逻辑处理器可能包括同时多线程，不能当作独立物理核心；物理核心数另列。较多通道可在网格内滚动，最多展示 1024 项并明确显示截断数量。温度、频率、封装功率与 CPU 风扇按实际来源关联，不编造每核心温度或功耗。首轮采样或故障恢复时先建立基线，过期或失败读数显示原因，不以 0 代替。逐逻辑读数仅实时展示，不增加硬件轮询或持久历史。

顶部栏指标设置中的 **图标动效** 默认关闭，可选择“按数据变化”、热感、流动、旋转或呼吸（按指标提供适用选项）。硬件联动按各硬件的真实通道分别呈现，组合成员及网络上下行也各自判断。动效仅为视觉反馈，不代表告警或额外传感器；缺测、零活动、窗口隐藏和系统减少动画时停止，切换温度或网速单位不会改变其强度。原有静态图标与显示样式保留。

硬件联动对 CPU/GPU 分别使用负载、温度和功耗，黄红热感与蓝色功耗电弧可同时出现。短电弧会在不同位置和方向出现、分叉、熄灭，十个视觉阶段逐步增加幅度、放电次数和重叠细丝，并在阶段之间平滑过渡；真实读数不分成十档。内存使用实际占用量，网络和磁盘分别使用两个方向，电池分别使用电量、充电和放电，风扇使用实际转速或设备报告的风扇百分比，NVMe 使用真实温度。只叠加有来源的通道；缺测不借另一块设备的值，不从内存占用推测温度，也不把 SSD 损耗作为当前负载。主使用率为零或缺失时，有真实温度或功耗的层仍可独立呈现。

开启动效后可连续调节 **强度**（0–100%）及 **速度**（0.5–2 倍）。强度为零时静止。动效只用于带图标的显示方式；选择没有图标的格式时保留动效设置，不自动改格式。选择“图标与数值”或双向读数即可看到效果。风扇旋转和功率流动是装饰反馈，不是经过标定的转速或电流动画。

### 顶部栏整体设计

预览下方直接选择 **经典菜单栏 / 分组胶囊 / 精密仪表**。经典保留紧凑菜单栏轮廓；胶囊用轻底板区分每组；仪表以细分隔和量程刻线组织信息。三套设计共用当前真实指标和原有十种显示方式，不重置单位、设备或排序，也不关闭“跟随全局”材质。旧设置默认沿用经典设计，切换后点 **应用顶部栏** 保存，未应用的改动可撤销。

实时顶部栏拖动时会显示与原项同宽的随行预览及落位线，读数更新不会移动原来的命中区域。松手到栏外，或按住左键时点击右键，可取消本次拖动；实时栏不抢走下方应用的键盘焦点。设置页中的拖动仍可按 Esc 取消。

详情先展示当前读数和最近趋势，再展示逻辑处理器负载与相关数据。组合采用主项加双列排布；小屏可继续滚动查看来源和缺测原因。图表可用鼠标或方向键逐点查看实际样本，空缺不补成零。自动网卡及系统卷的历史按当前设备身份投影，设备尚未出现的时段保留缺口；“所有物理磁盘”仍表示总吞吐。

动效保留可辨认的硬件结构与固定轴心。CPU/GPU 的过载热感使用黄、橙、红色电弧，功耗使用独立的蓝白色电弧；独立温度计使用随实际温度变化的温柱和局部黄红热晕，不显示任何电流。接收与发送分别使用青蓝及紫色，风扇为青绿，负载内核为蓝紫。颜色、活动范围和节奏根据当前原始读数平滑变化，再受所选强度与速度调节；数字仍直接显示真实读数，不被动画插值。电弧是装饰性的状态表现，不代表测到了物理放电，不是校准转速或温度告警。旧配置仍默认静止；停用动画、缺测、零活动或隐藏时停止。

### 历史记录、场景与诊断

**历史记录** 选择指标及设备后，可以切换最近 10 分钟、1 小时或 24 小时，也可选择保留期内的本地日期。添加最多三个对比指标，所有曲线共用时间轴。右上角可独立暂停记录，不影响实时读数；暂停保留已有记录。清空需要再次确认，作用于本机全部历史，不能撤销。顶部栏详情中的时钟按钮可直达对应指标与设备的历史；未纳入记录的通道不显示该入口。

目前记录 CPU、内存、电池、已支持的功率与风扇指标，以及按设备区分的显卡、网卡、磁盘读写与 NVMe 健康数据。仅在对应来源采样时记录。磁盘编号可能在更换设备后被系统重新使用。扩展采集器和卷容量尚未纳入持久历史。设备断开后仍保留已经选择的历史，不自动混入另一设备。数据库位于独立用户数据目录的 `sensor-history.sqlite3`，不上传；磁盘上的设备标识采用哈希，不写设备名称或地址。

折线连接实际区间均值，不使用平滑曲线；每段细线保留真实最低值到峰值，悬停可查看具体时间、均值及范围。刷新时保持固定时间分组，避免旧样本仅因时间窗移动就重新混成不同均值；首尾分组仍裁剪到查询范围。空白代表缺测，零仍是有效读数。数据按来源时间戳去重，缓存重复读取不算新样本。一秒桶保留一小时，分钟汇总保留七天；正常写盘最多每秒一个批次。页面最多约每两秒查询一次，不随每个快速采样事件反复绘制。存储失败会保留错误和有界内存缓冲，实时采样继续运行；退出时尝试保存剩余记录。

**场景方案**提供日常、办公、游戏、AI 实验、性能观察和电池续航六种布局。点击卡片，用当前读数预览组件，点**使用方案**后保存。场景只替换桌面组件与顶部栏设置，保留语言、采样、登录启动等通用偏好。内置方案沿用当前屏幕和材质，自存方案恢复保存时的组件与栏设置。尚有布局草稿时会在面板内提示确认。**保存布局**可保留最多八个自定义方案，名称最多二十个字，场景文件共用 8 MiB 的 UTF-8 大小上限。点击垃圾桶图标并再次确认可移除自定义卡片。**上次布局**恢复场景切换前的已保存布局。方案保存在独立的 `scenes.json`，不随公开源码导出。

在 **偏好 → 传感器与来源 → 来源诊断**，每张卡先说明状态、明确原因和可执行的下一步，接口名和数值错误码按需展开。**重新检查** 请求新一轮读数，保留各来源的重试间隔，不安装驱动或改变权限；没有收到新样本时会明确提示。**导出诊断** 只包含软件版本及白名单内的接口状态、原因和错误码，不包含原始读数、设备标识或本地路径。

在侧栏 **顶部栏** 设置系统屏幕边缘栏：可选择主屏、所有屏幕或指定屏幕，高度 28/32/40 个逻辑像素，最多 64 项指标。顶部固定开关直接启停；预览明确标出未启用状态。先选“紧凑数字 / 均衡 / 迷你图表”模板，再点单项编辑。检查器保留一个实际比例预览，点击 **显示方式** 在原页展开完整样式预览，选中即收起；位置、精度、单位和设备可直接调整，来源按需展开，错误原因直接显示。原有八种显示方式保留：标签、纯数值、图标、趋势、柱状、圆环、迷你图表、上下两行。网络速度、磁盘读写和电池侧充放电另外支持 **双向读数 / 单行双向**；两方向共用同一个所选设备和单位，缺读数显示“—”，真实零值保留。已知 0–100% 量程才推荐柱状和圆环，NVMe 已用寿命不冒充占用率。拖动列表或预览可放到左侧、右侧并排序，实时顶部栏也可直接拖排；存在未应用的顶部栏修改时，需先应用后再拖实时栏。趋势复用最近最多 40 次已有读数，不额外采集；无效读数留断点。此页应用只保存顶部栏，保留其他组件的草稿和撤销记录。

**顶栏外观** 可跟随全局，或独立选择材质和 0–100% 连续底色透明度；改变底色不反复调用原生材质。详情与设置页按 WUJI 工作台的 DWM 磨砂流程准备，普通顶部横栏保留其现有 Windows 模糊路径。原生请求成功后才允许透明涂层，失败保留可读实色；API 成功仍不等于已确认系统模糊。Windows 透明效果关闭或高对比度启用时也恢复可读实色。

它通过 Windows AppBar 为普通应用预留空间；全屏时让位，关闭后注销预留。停留约 350 毫秒显示来源和相关读数，点击可固定详情；放不下的完整指标统一收入 **+N**，不截单位、不缩字体。此模式默认关闭，不迁移已有桌面条。原来的 **＋ → 顶部状态条** 与“横条”仍是普通桌面组件，不预留系统工作区域。真实 Shell、多屏和第三方窗口兼容性仍需要候选版实机验收。

可读性限制与实际布局共用：自动布局变窄时换行，不丢弃已选指标；手动区域保留最低可读尺寸，空间不足时明确提示。每组件最多六项，宽高上限 4096×2160，实际尺寸还受屏幕可用区域限制。画布放大使用更高分辨率绘制；效果示意不能证明原生系统模糊已经启用。

在 **偏好 → 检测频率** 输入 0.01–5 秒，支持两位小数，默认 2 秒。增减按钮每次调整 0.01 秒，输入遵循当前语言的小数点或小数逗号。修改后点击 **应用偏好**，从下一轮采样生效；未应用或撤销不会改变实际采集设置。更短的请求间隔会增加系统开销，不保证每种硬件传感器都能提供 100 Hz 的新读数。

记录频率与绘制频率分开：每个收到的样本继续进入既有历史，快速采样的界面通知合并至约 30 Hz，保证最后一个读数也会刷新。顶部栏只在几何变化时重新排版，悬停后才生成相关详情，减少操作时的重复工作。

详情按处理器、显卡、内存、网络、磁盘读写、卷容量、NVMe 健康、电池、散热等实际模块组织，不再从同一采集来源随便取前六项。支持配对的模块显示两个方向；内存、显存和卷容量只有取得完整真实数据时才显示已用/总量条。已有趋势标明实际采样数，不假定固定时间跨度。没有读数的通道可展开查看明确原因，不补造数值。完整设备名与数据来源也可展开。主设置窗口的隐藏页面不持续重画实时卡片；缩放时保留页面实例和未提交输入，停下后统一更新布局。

在 **外观与布局 → 磁吸避让** 开启组件间的吸附与避让，间距可设为 0–64 个逻辑像素，默认 12。松手后仅调整所拖动的组件，保持其它组件原位；支持组合面板和负坐标副屏。回弹使用轻微的两段弹动，可单独关闭，也尊重 Windows 的动画效果设置。空间不足时明确提示，不能通过重叠或偷偷缩小间距来冒充成功。默认关闭磁吸以保留已有手动布局。

每个组件可独立开关 **显示标题**；隐藏标题保留原文字并回收顶部空间。六种皮肤提供清透玻璃、柔雾玻璃、柔彩玻璃、经典卡片、石墨黑和无底色的极简数字。单组件选择“跟随全局”才会随全局皮肤变化；明确设置的局部皮肤保持独立。

右击组件可直接切换标题、皮肤、尺寸、卡片比例、信息样式、图表或隐藏该组件。这些快捷操作只保存所选属性，保留设置页中其他尚未保存的更改。组合面板内右击卡片会编辑命中的那一个组件。托盘、顶部栏及组件菜单使用统一的紧凑圆角面板、矢量图标和深浅主题，皮肤与尺寸等子菜单旁直接显示当前值。设置页的“更多”和“对齐与均分”菜单也采用同样的视觉，靠近触发按钮展开。菜单保留键盘、勾选、单选及滚动操作；“锁定桌面位置”和“显示桌面组件”明确作用于全部桌面组件。菜单采用可读的实色涂层，不额外延迟切换背景材质。

**透明背景与系统模糊：** 小组件和顶部栏复用已认可主窗口的透光底色及轻边框。0–100% 连续透明度只调整底板；50% 对应主窗口的浅/深色配方，文字保持清晰。继承全局时拖动滑条会只覆盖当前组件，也可恢复全局。圆角连续调节，非玻璃皮肤隐藏无效参数。现有 Alpha 路径保留不抢焦点和桌面层级；不新增复杂折射后端，不把透明底色说成已验证的系统模糊。Windows 关闭透明效果或启用高对比度时恢复可读实色；主设置窗口保留既有独立系统材质。

“极简数字”不绘制底板，也不请求系统背景模糊。同一组合中成员皮肤相同时共享该材质；混合皮肤时分别绘制，避免全局底板透到无底色组件下。无底色与玻璃可以在同一个组合内保留各自的 Alpha 涂层，不再因为混合使用而强制玻璃变成实色。

玻璃组件中可直接拖动“玻璃透明度”和“圆角曲率”。继承全局时第一次拖动只为当前组件、当前参数建立独立值；勾回“跟随全局”恢复继承，不改变其它组件。极简、经典卡片和石墨黑不使用玻璃参数，检查器不显示无效滑条。外观页的玻璃默认参数始终可编辑，只影响仍继承该参数的玻璃组件。应用或 Ctrl+S 后保存到桌面。

0.7 重做了卡片数字、单位与留白：三项使用主值与两项辅助信息，四项使用两列，五至六项使用紧凑布局。大数字、圆环、进度条和每核负载也保留其它已选指标。趋势线只描边，不意外填充；多核网格计入真实行间距。实时组件预览使用拟合后的布局尺寸和实际材质请求结果；皮肤样例标为示意，不能用于证明系统模糊已启用。

设置界面使用组件侧栏、紧凑编辑区和尺寸预览，浅色采用中性灰白，深色采用石墨色。切换主栏目时，共享的玻璃选中底板用 200 毫秒平滑移动；Windows 关闭动画时直接到位。正文与控件字号、文字对比度和间距统一调整；预设布局收进选择器，样式与设备选项分组显示。窄窗口保留滚动编辑与实际大小预览入口。

Per-user installation: %LOCALAPPDATA%\Programs\DesktopStats. No drivers or administrator rights are installed. Desktop and Start menu shortcuts are included. Start at login is optional and off by default. Uninstall via Windows Settings or Uninstall.cmd; preferences are retained for a reinstall.

## Available readings

The gallery offers editable templates, fixed readings and device-specific channels discovered by the bundled sensor engine. These are choices in the picker, not permanently visible settings.

| Area | Choices | Source / scope |
| --- | --- | --- |
| CPU | Usage, per-logical-processor load, frequency, cores and threads | Windows / psutil. Frequency is the value reported by Windows, not a claim of per-core effective clock. |
| Thermals | CPU and GPU temperature | Existing ASUS read-only temperature interface; NVIDIA NVML; optional fresh HWiNFO VSB |
| GPU | Usage, board power, core/memory clock, fan percentage, VRAM used/total/percentage | NVIDIA NVML. Select a reported GPU. Unsupported queries stay unavailable. |
| Memory | Used, available, total, utilization, page file usage | Windows / psutil |
| Battery | Charge percentage, remaining energy, Windows-estimated time, charge/discharge watts, optional voltage | Native Windows battery information; voltage needs fresh HWiNFO VSB |
| Power | CPU package, GPU, battery charging input and discharge output; optional charger input / total system | Native read-only Windows Energy Meter for supported package-0 channels; NVIDIA NVML; fresh HWiNFO VSB fallback. Domains remain separate. |
| Network | Download/upload rates, cumulative received/sent bytes | Select an active adapter or automatic active-adapter selection. Automatic mode chooses one adapter rather than summing VPN/bridge traffic. |
| Disk | Read/write rates, partition used/free/total/percentage | Select a physical disk for I/O and a fixed local volume for capacity. |
| Cooling | CPU/GPU chassis fan RPM where supported | Read-only ASUS status endpoints on tested compatible machines. Unsupported third fans stay unavailable. Fan duty percentage is a different measurement. |
| Extra sensors | Discovered temperatures, voltage, current, power, clocks, load, capacity, throughput and energy | Bundled LibreHardwareMonitorLib 0.9.6, in a separate owned background collector. Sensor names include their hardware. Availability depends on the device, driver and access rights. |

**扩展传感器：** 在“传感器”页搜索或分类查看实际发现的通道，点击“重新扫描”重新识别。组件内的“＋添加指标”也会列出这些通道，可以和原有指标混合，仍以每组件六项为上限。绑定保留准确的来源、传感器标识及类型；断开、超时或类型改变后显示不可用，不自动切换到另一个同名设备。复制、导出和导入保留绑定。设备重排或更换采集器版本可能改变上游标识，届时需重新选择。

The restricted collector enables GPU, storage and network groups. CPU/motherboard/PSU/controller/low-level memory groups remain disabled; native CPU, ASUS fan, battery and NVML providers remain separate. The library's battery group is disabled because version 0.9.6 can retain old values after a failed query. No third-party GUI settings, fan/power controls, drivers or services are installed. The current GA402XV probe exposed 115 GPU/network channels, 114 with values. That is a timestamped observation, not a hardware guarantee.

The library did not expose storage on this machine. Its exact physical-disk read/write open was reproduced with Win32 error 5, while a metadata-only open succeeded. A separate Windows NVMe health query now reads composite temperature, available spare percentage and percentage of endurance used on a zero-access metadata handle. It uses only the fixed `IOCTL_STORAGE_QUERY_PROPERTY` health page, with no pass-through or setters. An owned child limits each request to three seconds, polls at most once per five seconds, clears stale/failed values, and runs before Qt/IPC. The source candidate was measured successfully on this host without elevation; SATA, USB bridges and other controllers may return a concrete query error. Choose the physical disk explicitly; no replacement disk is silently substituted. Spare percentage and wear are not free-space or disk-usage percentages.

Source diagnostics retain actual per-channel API codes, invalid raw values, absent/stale HWiNFO exports and provider recovery state. NVML error 3 means that particular query returned Not Supported; it does not mean every sensor or chassis fan is unsupported. A missing VSB key is reported separately from access denied. Missing adapter/whole-system power and acoustic dBA are not fabricated from CPU/GPU sums, battery flow or fan RPM.

Collector refresh is 1 second, independent of the UI sampling preference. It runs only while a selected extra channel or the sensor browser needs it. A stalled process is stopped and retried with backoff; stale values disappear while their channel labels remain available. Battery Energy is normalized from upstream mWh to Wh. Upstream Data/SmallData use binary scaling with their GB/MB labels. Observed minima/maxima are session extrema, not safe operating limits.

Fan noise needs a real acoustic sensor, and adapter input / whole-PC watts need dedicated measurements. They cannot be recovered by converting RPM to dBA or adding CPU and GPU watts. This laptop has no verified acoustic or whole-input measurement. See the pinned [LibreHardwareMonitor release](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/tag/v0.9.6).

**Power meanings:** battery charging input is energy entering the battery; discharge output is energy leaving it. Neither is the charger's input nor the whole machine's consumption. Plugged in with an idle battery can correctly mean **0.0 W**. Charger input and total system power require their own sensors and are never calculated by summing CPU/GPU/battery readings. Missing or unknown values show **—**, separately from zero.

The power template now puts CPU package, GPU, battery charging and discharging together. The native package counter is sampled twice, converted from milliwatts to watts, and resets its baseline after sleep; unavailable channels remain unavailable. It runs in the sensor thread without helper processes or a new driver. HWiNFO VSB accepts explicit watts in its standard `ValueN` field as well as optional `UnitN`; mW/kW are not mislabelled as W. See [Windows PDH](https://learn.microsoft.com/windows/win32/api/pdh/nf-pdh-pdhaddenglishcounterw), the [Energy Meter usage in G-Helper](https://github.com/seerge/g-helper/blob/main/app/HardwareControl.cs), and the [VSB field documentation](https://docs.rainmeter.net/tips/hwinfo/).

The power-flow template includes separate battery input/output, charger input and total-system fields. A device that does not expose charger/system sensors shows unavailable values. You can remove these fields or add other power readings.

Rates require two samples. Reconnection, reset counters and long sleep gaps reset the rate baseline, preventing false spikes. Network speed supports MB/s or Mbps (decimal bytes/bits); cumulative network totals are adapter counters, not a persistent monthly meter. Memory and disk capacity follow Windows binary capacity conventions, labeled GB.

Explicitly selected disconnected devices do not silently switch to another device. On first use, unavailable CPU temperature falls back to usage, and unsupported GPU/battery desktop items are hidden. Unavailable fan or voltage readings are not invented. No fan, power limit, clock, voltage or thermal controls are issued.

Sampling request intervals accept 0.01–5 seconds in Sensors, with up to two decimal places and two seconds as the default. Input follows the current language's decimal separator. Applied changes take effect from the next sampling cycle; uncommitted edits do not affect sampling. Shorter intervals increase overhead and cannot make hardware sensors deliver new data at 100 Hz. CPU package power can reuse a successful value within its 50 ms query window; failures, resume and reset still discard it. Native windows receive readings directly; diagnostic file exports are limited to five writes per second. GPU/activity providers run when requested by visible widget contents; opening the gallery or Sensors briefly enables discovery. Data older than 35 seconds is cleared. Monitoring remains local; the app does not check public IP or contact network services.

## Glass, layout and languages

- Settings request Desktop Acrylic on their separate native background host after the transparent Quick child submits a current frame. Host and child lifetimes are guarded independently. Windows may adapt Acrylic when inactive, as in WUJI. First-show, activation and restore appearance remain visual acceptance gates. Desktop/screen capture is not used to fake glass.
- Windows transparency/high contrast, Remote Desktop and drivers may affect the material. When Acrylic is unavailable, glass skins use a legible solid fallback; minimal digits keep their transparent background.
- Light/dark modes; six shared skins with global or per-widget choices; optional titles and global or per-widget sizing.
- Independent width/height and five internal layout modes; responsive strips flow actual-sized readings instead of stretching a fixed square canvas. Manual positions are normalized and validated against overlap and bounds.
- Desktop widgets default to above wallpaper and below ordinary windows. Each standalone strip/widget can optionally remain on top and target a specific monitor. The settings host has accessible minimize, maximize and close controls, native drag/resize requests and close-to-tray behavior; native snapping and mixed-DPI resize still require Windows acceptance.
- Optional magnetic spacing keeps released widget windows apart, with a configurable 0–64 logical-pixel gap and a short spring animation. Only the dragged window is moved. System or user motion preferences disable the animation. The feature is off by default, preserving existing manual positions.
- A native-frame candidate avoids Qt 6.10's layered frameless path for eligible Windows 11 glass widgets. It processes only registered, current-process window messages, preserves nonactivation, and restores the old flags on failure. Minimal and mixed no-background panels retain the original alpha path. API success remains an unverified material request, not visual proof of desktop blur.
- Automatic layout fits each monitor and retains readable minimum sizes. Unrepresentable arrangements are rejected with a capacity message instead of hiding readings. Combined members retain independent sizes.
- Up to 24 added instances; import/export, undo before applying, atomic preferences and last-valid backup.
- Eight offline languages: 简体中文、繁體中文、English、日本語、한국어、Deutsch、Français、Español. Titles entered by users are preserved. Some diagnostic errors retain English fallback.

Reference ideas: [Apple widget gallery and editing](https://support.apple.com/guide/mac-help/add-and-customize-widgets-mchl52be5da5/mac), [Stats modules and configuration](https://github.com/exelban/stats), [Microsoft Desktop Acrylic](https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/ne-dwmapi-dwm_systembackdrop_type). This is original Windows software, not an Apple product.

Stats also includes richer macOS-specific information such as Bluetooth device batteries, advanced Wi-Fi information and timezone clocks. These are not claimed as supported here. Windows AMD/Intel GPU sensor coverage, battery design-capacity/health, OEM power sensors and shell-extension compatibility need further provider work and hardware verification.

### Software using this hardware

CPU, RAM, GPU and dedicated-VRAM details show up to five software names, sorted
by actual usage after merging processes with the same case-insensitive name.
CPU percentages use the whole machine's logical-processor capacity. RAM shows
working-set bytes, including shared pages. GPU rankings select the busiest
engine after grouping software on the identified Windows adapter; percentages
from different engines are not added. Dedicated VRAM includes cross-process
shared allocations, so summing the software rows does not give device totals.
These definitions follow [psutil](https://psutil.readthedocs.io/stable/#psutil.Process.memory_info)
and [Microsoft's GPU accounting](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/).

The separate process worker samples at most once every two seconds while a
hardware detail is open. Hidden/closed details release demand and native GPU
queries. Names are transient and excluded from history, settings and diagnostic
exports; command lines, accounts and executable paths are not requested. Access
restrictions produce a partial-coverage notice. GPU mapping uses DXGI LUIDs and
physical locations, with explicit errors for ambiguous or unavailable sources.
Temperature/power pages can show associated CPU/GPU activity, never an invented
per-software temperature or watts value. Per-process network tracing is not
enabled, and general process I/O is not mislabelled as selected-disk traffic.

## Data and migration

Preferences, positions and bounded logs live in %LOCALAPPDATA%\DesktopStats. No telemetry, cloud service, auto-download or listening TCP port. A current-user named pipe reopens the existing instance.

Version 4/5/6/7 preferences migrate to version 8 without losing custom titles, units, contents or independent widget identities. An old 10-second interval migrates to the new 5-second maximum. Old unused hardware tabs are kept as dormant preferences but do not appear in the added-widget list. Explicit widget order and independent identities preserve duplicates and deletions.

The first native launch unloads only this app's former Rainmeter skins and restores its recorded Rainmeter DPI override when unchanged. Other Rainmeter skins and HWiNFO are retained.

## Develop, verify and build

Python 3.12, Windows x64:

The public source snapshot contains no collector EXE or dependency DLLs. Run
`tools/fetch_sensor_dependencies.py` once before building the collector or
running the complete tests/exporter. It downloads only the pinned official
LibreHardwareMonitor 0.9.6 release, verifies the archive and all nine selected
libraries, and extracts no GUI, driver or installer. It never executes downloaded
code and refuses to replace a differing local library. An offline copy of the
same verified official ZIP can be supplied with `--archive PATH`.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe tools\fetch_sensor_dependencies.py
$env:DESKTOP_STATS_DATA = Join-Path $PWD '.qa-profile'
.\.venv\Scripts\python.exe tools\build_collector.py --self-test
.\.venv\Scripts\python.exe tools\test_isolated.py
.\.venv\Scripts\python.exe tools\verify_customization.py
.\.venv\Scripts\python.exe app.py
.\.venv\Scripts\python.exe tools\build.py
~~~

The customization verifier forces offscreen rendering, isolated private settings, synthetic local mouse events, stubbed hardware/composition, and no tray. It does not move the OS mouse, touch the system clipboard, activate windows, or change the installed app. The legacy native/upgrade/scroll tools refuse to open windows unless explicitly passed `--allow-visible-desktop`; run them only while the user is idle. Offscreen captures exclude Windows' composited backdrop and cannot verify actual desktop blur. Physical sensor verification covers Windows 11 x64 at 175% DPI on Ryzen 7940HS / RTX 4060 Laptop; it does not establish universal hardware support.

The main settings and detail raster hosts use the guarded WUJI-style DWM type-3/full-frame/readback path. Existing layered desktop widgets and the top strip keep their separate compatibility backend. The app keeps explicit fallback diagnostics and respects high contrast and system transparency settings. No further native visual test is claimed for this candidate; the user requested implementation directly from the working WUJI source.

The settings window coalesces native surface, visibility, theme and composition events before restoring its material. A transient failure has at most two delayed retries; hidden/minimized windows pause recovery. Native request metadata and the exact transparency policy cause are available through the read-only `--status` command, without screenshots. Explicit high contrast or transparency-off settings keep the readable fallback. Recovery does not spoof focus or override system accessibility settings.

CLI: --background (widgets/tray), --headless (sampler), --quit, --status, --diagnose JSON. DESKTOP_STATS_DATA selects an isolated data folder. `--self-check JSON` requires an explicit empty isolated data folder and a new report path within it; it forces offscreen software rendering, checks bundled QML/assets and draws a card without showing windows, starting hardware sampling, IPC, migration or installation. Failure never displays a message box in this mode.

To extend the app, add a typed metric to metrics.py, implement its read-only provider and optional device scope, then reference it from widget_catalog.py. The gallery, formatting, dependency collection and per-widget picker consume these registries. Test provider failures, unknown values, deltas and migrations. This is source-level extensibility, not an unrestricted executable plugin loader.

The directory build includes replaceable Qt libraries, license texts, application source, immutable upstream source references and SHA-256 checksums. It excludes private preferences, logs, snapshots, credentials and development environments. The preview is unsigned; a checksum is not a signing certificate.

`tools/export_source.py` publishes a different, source-only artifact. Its fixed
file inventory excludes all executable libraries and collector runtime files,
including the old runtime build manifest. It retains canonical dependency
manifests, license texts and source references. Preparing dependencies and
compiling the original collector locally is required before running the full
test suite or re-exporting. A new binary distribution still needs its own
third-party notice and corresponding-source review; a passing source export
does not certify a future binary package.

## Licensing

See [the current application license and exceptions](../LICENSING.md). Public availability does not grant commercial permission for new original application code.

Original application source: PolyForm Noncommercial 1.0.0, subject to the scope in ../LICENSING.md. Previously MIT-licensed Niangao artwork and the unchanged collector wrapper retain their prior rights. UI symbols use unmodified Lucide SVG geometry (ISC, with Feather-derived MIT notices), pinned to Lucide 1.61.0. Complete notices and provenance ship in `assets/lucide/` and `THIRD_PARTY_NOTICES.md`. Qt/PySide/Shiboken: LGPL v3 option with dynamically loaded, replaceable libraries. Reverse engineering for debugging modified LGPL libraries is permitted. Application source, rebuilding instructions, upstream source links and license texts ship in source/ and THIRD_PARTY_LICENSES.txt.

The separately loaded, unmodified LibreHardwareMonitor, DiskInfoToolkit, RAMSPDToolkit-NDD and BlackSharp.Core libraries use MPL-2.0. HidSharp uses Apache-2.0; Microsoft support assemblies use MIT. Embedded PawnIO modules carry LGPL-2.1 notices and exact corresponding-source links, although their hardware groups are disabled here. The collector runtime includes an exact dependency manifest, source provenance and full license texts. See `_internal/collector/THIRD-PARTY-NOTICES.md` in a packaged runtime or `third_party/librehardwaremonitor/0.9.6/NOTICE.md` in source. The app's noncommercial license does not replace or restrict those dependency licenses. Rebuild after changing collector source; packaging verifies hashes and refuses to overwrite a versioned release archive.

Read-only ASUS protocol reference: [G-Helper](https://github.com/seerge/g-helper). [Windows battery structure and units](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-system_battery_state).

