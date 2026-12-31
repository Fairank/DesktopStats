# Changes

## 0.26.0-preview.46

- Recover missing top bars when Explorer briefly rejects AppBar registration after a restart or wake. Retry up to six times over about two minutes, keeping working displays and the current layout intact.
- Pause recovery under memory pressure. Allow a fresh attempt after unlocking Windows or leaving memory protection. Respect manually hidden or disabled bars.

## 0.26.0-preview.45

- In **Experiments → Monitor**, keep **Auto** or choose a refresh interval of 1, 2, 5, 10, 30 or 60 seconds. Results appear as they arrive. Slow sources skip overlapping checks, and failed checks back off. At 1, 2 or 5 seconds, Desktop Stats tries to reuse a trusted SSH connection.
- In **Sources**, rename this PC, an SSH host, a device snapshot or a progress file. Display names stay in the local profile. Clear a name and save to restore its default.

## 0.26.0-preview.44

Install preview.44 once for the changes from both preview.43 and preview.44.

- Open **Experiments** from the sidebar, tray menu, Quick find or Ctrl+7. Check GPU load and free VRAM alongside detected training, inference and evaluation jobs. Follow progress and estimated time remaining from supported local logs.
- Add a shared Desktop Stats snapshot or a trusted OpenSSH host with NVIDIA tools. Sharing is off by default. A stale snapshot or a disconnected host never triggers a task completion notification.
- Reduce background sampling while a job is running. Pause monitoring during low memory protection and check the app’s own resource usage, supervisor and recovery status in **Protection & replay**.
- Drag top bar readings to rearrange them. Drag the inner edge to resize a reading and double-click that edge to restore automatic width. Hover for up to 60 seconds of trend data. Load colors flag high readings and confirmed alerts get priority when space runs out.
- Preview six workspace scenes, including Everyday, Office, Gaming and AI experiments. The AI layout places GPU readings alongside available RAM and Windows commit headroom.

## 0.26.0-preview.42

This cumulative update includes the preview.41 and preview.42 changes in one installation.

- Open **Protection & replay** from Overview, Preferences, the tray menu or Ctrl+K. Configure sustained alerts for available RAM, Windows commit headroom, VRAM use and CPU and GPU temperatures. Each rule has a separate clear threshold and a five-minute cooldown.
- Updated the overview, navigation, controls and dialog layouts. Keep the current settings page open when reviewing protection options.
- Review up to 64 local incidents with available readings from 30 seconds before and after each event. Process logging is on by default and can be turned off. It stores up to three names and private memory amounts per snapshot.
- Adapt background sampling during idle periods and sustained high load. Pause decorative motion, reduce diagnostic writes and keep the saved refresh interval. Memory protection still checks RAM and commit headroom every second.
- Check for a stalled desktop heartbeat and confirm the window remains unresponsive before replacing a background worker. Skip forced recovery while editing or under memory pressure. Share the existing crash retry limit.

## 0.26.0-preview.40

- Check physical memory and system commit headroom before starting the desktop. Under pressure, release the hardware readers and update RAM alone every five seconds.
- Temporarily close the desktop during sustained critical pressure when no edits are pending. Resume after 30 seconds of healthy readings.
- Recover from unexpected desktop exits in the background with bounded retries. Respect quit, sign-out, upgrades and uninstall. Added an install-only option for busy machines.

## 0.26.0-preview.39

- Choose Row for a 24 px strip or drag an automatic widget down to 16 px. Resizing keeps the current display assignment and docking preference.
- Fit names, exact values and units to one line, with full names on hover. Restore the title and chart as the widget grows.
- Resize from the right edge, bottom or corner on the unlocked desktop. Adapt wide strips separately to each monitor.

## 0.26.0-preview.38

- Drag a widget’s edges or corner in the preview. See its size and grid update, press Esc to cancel or undo the change after release.
- Fit text, values and units to the available space. Automatic layout uses both width and height. Fixed and manual layouts stay available.
- Choose a specific display, follow the primary display or mirror a widget on all displays. Copies share settings and remember separate positions.
- Keep a selected display’s assignment while disconnected and restore it on reconnection. Preserve existing saved monitor names.

## 0.26.0-preview.37

- Preview widgets at actual size when space permits. Use the zoom controls without resizing the desktop widget.
- Select a reading to see its recent trend, low and peak. Missing samples leave gaps. Add common readings from the same device using Quick add.
- Search by familiar or technical names. The picker retains precise sensor names and device details.
- Group top bar settings by task, identify displays by role and show each value in the preview tooltip.

## 0.26.0-preview.36

- Default to a frosted panel with separate controls for grain and light transmission. Preserve saved styles and keep the desktop and bar material settings independent.
- Align editor previews, headers, controls and footers. Scroll the item list and inspector independently in wide windows, including grouped hardware readings.
- Open widget data and placement settings together. Make diagnostic details available on demand.
- Match the press and spring timing across panel buttons and tabs. Keep click targets stationary and respect Windows reduced motion.

## 0.26.0-preview.35

- Choose Minimal, Studio dark or Glass in Preferences. Preview a style across the panel before applying it. Studio dark keeps the desktop and bar theme independent.
- Align load and cooling trends in three columns. Reduce borders in History and Codex and line up the desktop and top bar editors at wide and narrow sizes.
- Give buttons a short press and release animation that respects reduced motion and keeps hit areas fixed.

## 0.26.0-preview.34

- Search pages, widgets and history metrics with Ctrl+K. Jump to the six sidebar pages with Ctrl+1 through Ctrl+6. Mark editors that have pending changes.
- Inspect six overview readings at the same sample using the mouse or arrow keys. Open a ten-minute comparison of CPU, GPU and memory usage in one click.
- Switch the primary series in the history legend without losing comparison lines or their colors. Select a peak or minimum to inspect its time bucket. Keep gaps in mixed-unit charts.
- Filter sensors with multiple terms and availability counts. Open the matching device history from supported readings. Clear the search or return to the previous page with Esc.

## 0.26.0-preview.33

- Restore the Overview and Codex pages from preview.31. Keep the opaque Codex detail panel from preview.32 and the shared one-second clock.
- Group monitoring and settings in the sidebar. Move shortcuts into the sidebar in shorter windows to keep the charts visible.
- Place the live widget preview beside its controls in wide windows. Separate the top bar preview, metric list and selected item controls. Use a static illustrated background in both editors.
- Group history controls above the chart. Add light and dark theme previews in Preferences and availability filters in Sensors and sources.

## 0.26.0-preview.32

- Give the Codex hover and pinned panels an opaque background with separate light and dark text colors. Keep strip transparency and hardware detail materials unchanged.
- Show load and cooling readings together on Overview. Move task details and quota trends into expandable sections under each Codex account.
- Separate readings, appearance and settings in both editors. Pause the bar style samples outside the Appearance tab.
- Keep history statistics with the plot, consolidate preferences, and align sensor readings by source and value. Return from the sensor browser to the page that opened it.

## 0.26.0-preview.31

- Drive active Codex timers and retry countdowns from a shared clock aligned to whole seconds. Elapsed time uses the turn start time, including after sleep or a delayed update.
- Poll local task metadata on a one-second schedule that accounts for time spent reading profiles. Skip missed polls without a burst of queries. Leave hardware sampling and remote limit queries unchanged.

## 0.26.0-preview.30

- Group usage, cooling, process readings and Codex activity on the overview. Set a minimum chart span for small fluctuations and retain gaps in readings.
- Separate profile selection, task status, duration, activity counts and weekly usage. Make both profiles visible together at the minimum supported window size.
- Align the widget editor, bar editor, history, preferences and sensor browser. Keep native keyboard focus cues, separate setup actions and improve contrast in both themes.

## 0.26.0-preview.29

- Open the main window to Overview on first use. Add a full Codex page and an overview summary with account limits, live activity, concurrent task selection, session diagnostics and observed daily consumption.
- Share the existing Codex service. Allow temporary access from the main window without enabling the bar. Add direct navigation with Ctrl+1, Ctrl+2, --overview and --codex.
- Display the monochrome Niangao mark in the sidebar and use the local Codex vector when available.

## 0.26.0-preview.27

- Use the original monochrome Niangao mark on the top bar and its previews.
- Add a demand-loaded overview with recent readings, process costs and a cooling comparison shortcut.
- Preserve individual icon motion settings under bar-wide presets and opt-in fullscreen suspension. Transfer bar layouts separately from desktop and integration settings.
- Show session-only daily quota changes and a conditional weekly depletion estimate in the Codex panel.

## 0.26.0-preview.26

- Rotate cached top bar fan artwork with Windows DirectComposition. Share one hardware device across displays, release it when no visible fan remains, and fall back to Qt when unavailable.
- Keep sensor sampling and other icon cadences unchanged. Report active rotors, updates, uploads and fallback state per bar in `--status`.

## 0.26.0-preview.25

- Drive visible fan rotors on rendered frames, including high-refresh and idle bars. Other effects retain a bounded cadence.
- Construct settings on first use after background startup. Permit Qt to release hidden graphics resources.
- Navigate local calendar days and compare up to four aligned series. Preserve missing data and original units on hover.
- Add opt-in layouts per display for visibility, order, side, spacing, height and glass transparency.
- Restore each bar after foreground fullscreen transitions. Refresh current material bridges after unlock or session reconnection.
- Report NVMe host reads, host writes and power-on hours, PDH disk transfer latency, adapter link speeds and discard counters. Extend device-scoped history to active disk and storage sources.

## 0.26.0-preview.24

- Hover the Codex mark or either profile to inspect local task activity. Click to pin, switch accounts or concurrent tasks, and close with the close button or Escape.
- Show independent status dots, client, model, reasoning effort, elapsed time, recent events, tool and reply counts, recent outcomes and median completed-turn duration. Interrupted and failed turns stay distinct. Long-running or quiet tasks are not labeled as server overload without a matching retry event.
- Add reset times, manual quota refresh, and explicit clipboard actions for the conversation ID or a diagnostic summary. No message text, command contents, files or credentials are included.
- Keep the existing power setting and hardware configuration. Use the local Codex icon when available and a built-in fallback otherwise.

## 0.26.0-preview.23

- Use fixed sensor deadlines and a reusable paging-file counter. Batch the desktop history writer for five seconds, preserve real network timestamps and flush on normal exit. Readouts still update at the configured rate.
- Cache icon paths and text measurements across displays and share a slower idle animation timer after six seconds away from the bar.
- Add independent switches for a power overview and Codex activity. The optional Codex view reads recent turn metadata and overload retry timing for the two local profiles. It uses the CLI for account and weekly limits every 30 minutes and keeps the results in memory.
- Read single-pack battery voltage on Windows. Separate DC Power In, adapter output, charger input, battery flow and whole-system power. Unsupported meters remain blank.
- Protect the latest three rollback versions and offer manual review of verified program copies. Never scan the contents of legacy profile backups for removal.

## 0.26.0-preview.22

- Supply every native top bar with its own `QScreen.refreshRate()` value. Some
  Windows/Qt builds report zero through QML `Window.screen.refreshRate`, which
  previously made high-refresh screens silently select the 60 Hz fallback.
- Activate the shared 20 fps decoration cadence on the real 119/165 Hz paths,
  propagate live display-mode changes and restore native fan frame driving at
  60 Hz. Keep every effect, material, monitor and one-second sensor update.

## 0.26.0-preview.21

- Share one 20 fps decoration cadence on displays faster than 60 Hz. Fan,
  discharge, flow and pulse effects advance by the same real elapsed time;
  no effect or sensor reading is disabled and the data cadence remains 1 second.
- Avoid interleaved fan and background repaint schedules on high-refresh screens.
  Keep native frame-driven fan motion and the original background cadence on
  displays up to 60 Hz.

## 0.26.0-preview.20

- Cap fan decoration updates at 60 fps on displays faster than 60 Hz instead of
  driving every top-bar window at 119/165 Hz. The rotor, its motion continuity,
  all other effects and the one-second sensor cadence remain enabled.
- Keep native frame-driven fan motion on displays up to 60 Hz, follow screen
  refresh-rate changes, and preserve the shared per-window clock and slower
  background cadence for unrelated effects.

## 0.26.0-preview.19

- Detect suspend/resume with both active and wall-clock gaps. Measure sample
  duration with the scheduler's active-time clock so Windows sleep is not
  misreported as a multi-minute sensor stall.
- Preserve preview.18's one-second cadence, visual effects, acrylic materials,
  background autostart and bounded fair sensor scheduling.

## 0.26.0-preview.18

- Isolate external, ASUS, CPU-power, NVML, battery, storage and activity sampling
  in persistent daemon worker lanes. A slow driver no longer blocks every other
  channel or the one-second UI cadence.
- Use a shared 650 ms provider budget per pass, fairly divided across the
  remaining lanes so one permanently slow first channel cannot starve the rest.
  Pending lanes return their own last valid values with explicit cache age and
  state; they never masquerade as fresh samples or launch duplicate workers.
- Read paging-file usage through native Win32/PDH calls instead of psutil's
  GIL-holding Windows wrapper. Preserve the original swap-total and percentage
  semantics while allowing the caller's timeout to run during a cold PDH query.
- Queue provider cleanup behind in-flight calls and perform CPU PDH resume reset
  inside its worker lane, preventing handle races during shutdown and wake.
- Keep Windows battery-percentage, RAM and swap queries inside the activity lane;
  a cold swap-counter call must not bypass the shared timeout on the caller.
- Start external, ASUS, CPU-power and NVML lanes only on demand (or for owned
  cleanup), so unused hardware providers do not gain idle background work.
- Keep refresh preferences, visual effects, acrylic materials and background
  autostart unchanged.

## 0.26.0-preview.17

- Remove HWiNFO process inspection, recovery timers and scheduled-task launches
  from the sampler. Stats never starts or restarts HWiNFO.
- Keep passive VSB parsing for backward compatibility without requiring HWiNFO.
  Existing CPU/GPU providers, battery readings and unavailable-power semantics
  are unchanged, as are the one-second cadence, effects and materials.

## 0.26.0-preview.16

- Recognize the localized HWiNFO VSB label for system total power. Accept only
  fresh, positive raw readings; a running PC's zero-watt invalid placeholder must
  remain unavailable instead of being displayed as measured power.
- Recover a stopped HWiNFO sensor host through the existing official logon task,
  without another resident script or a visible launcher window. Do not relaunch
  a live host just because a static VSB value has an old registry timestamp.
  Check at most every 15 seconds, limit recovery attempts to one per minute and
  retain diagnostic states.
- Preserve the existing power semantics: battery charging rate is not AC input,
  and CPU/GPU power is never added together to invent system consumption.
- Keep the existing sampling cadence, top-bar effects and materials unchanged.
  Native background launch remains a user preference, not a new remote service.

## 0.26.0-preview.13

- Use the documented DWM Acrylic backdrop for the settings Raster host on
  Windows builds where the legacy WCA blur request no longer produces a visible
  effect. Preserve guarded cleanup, black surface paint, native caption colors,
  foreground opacity, rounded geometry and the solid material fallback.
- Keep desktop widget and top-bar material behavior unchanged. Verified with
  isolated fake-API regression tests and a separate virtual-desktop instance.

## 0.26.0-preview.12

- Read Windows network counters and operating state through a joined native
  snapshot. Refresh IP-adapter membership and friendly names each poll; join by
  LUID so filter interfaces cannot enter automatic selection and IPv6-only
  adapters remain identifiable. Keep the chosen polling interval, units and
  reset-safe rate calculation. Native failures report their API and safe facts.
- Skip the 40-sample Python/QML history transfer for desktop cards and editor
  previews when their chart is explicitly disabled. Keep current readings live;
  enabling a chart immediately obtains fresh history. Saved desktop settings,
  draft preview settings and resizing freezes keep their existing boundaries.
- Retain the original icons, animation cadence, materials and user settings.

## 0.26.0-preview.11

- Replace per-PID Windows software-usage queries with one bounded native process
  snapshot. Keep fresh creation-time identities, whole-machine CPU accounting,
  working-set semantics and selected-adapter GPU attribution.
- Refresh visible software rankings about once per second without adding query
  time to every interval. Establish the initial CPU rate in a short follow-up;
  give GPU counters their full initial rate window. No idle polling, stale
  generation delivery or catch-up query bursts.
- Precompile top-bar details asynchronously after bars are ready. First-open
  requests share the pending component and remain cancelable; native windows
  and glass retain their existing preparation/cleanup lifecycle.
- Preserve native snapshot API/status failures and distinguish unidentified
  process names from permission failures. Keep original icons and animations.

## 0.26.0-preview.10

- Add descending top-five software rankings to top-bar and desktop-widget
  hardware details. Merge names across processes before ranking. CPU uses a
  whole-machine percentage, RAM uses working-set bytes, and GPU/VRAM readings
  are bound to the selected Windows adapter. Shared memory is explicitly noted.
- Query process activity only while a detail card is visible, on one separate
  worker at a two-second interval. Keep rankings out of preferences, sensor
  diagnostics, history and exports. Closing/replacing cards invalidates late
  replies; PID reuse, counter resets and stale samples do not invent activity.
- Resolve duplicated Windows GPU names through verified physical adapter
  locations, excluding explicitly unlocated name aliases only when a matching
  physical device is known. Ambiguous physical devices remain unavailable.
- Show protected-process coverage and precise native API/error codes. Network,
  disk and non-attributable hardware explain their current limitations rather
  than displaying fabricated per-software percentages or watts.
- Keep original icons, effects, sampling preferences, glass and bar placement.

## 0.26.0-preview.9

- Give RAM/VRAM a proportional light band and ten cool-to-amber colour anchors;
  keep occupied extent independent of effect strength and avoid electrical arcs
  or invented temperature on memory icons.
- Replace network/disk arrow discharges with retained directional data packets.
  Download/read use blue; upload/write use purple. Each real direction controls
  its own density and cadence, with a perceptual small-transfer response that
  never changes the formatted throughput. Disk activity lights use the matching
  direction colour while the neutral drive/arrow geometry stays fixed.
- Give the thermometer ten yellow-to-red anchors and a clearer, softly pulsing
  bulb halo; preserve smooth true column height and clip warmth to its own icon.
- Light the original power-bolt interior in blue between the existing irregular
  current bursts. Keep fixed palette textures and increase packet cadence with
  the real power channel, retaining the user's independent strength/speed.
- Keep CPU/GPU feedback, the fan, battery, original glyphs and assets, shared
  clock, data collection, settings, material behavior and layouts intact.

## 0.26.0-preview.8

- Give the top-bar navigation its own official Lucide panel-top symbol, keeping
  preferences distinct and the original Niangao, CPU and GPU geometry intact.
- In optional hardware feedback, CPU/GPU utilisation above50% and real thermal
  activity warm the hardware body and a tightly clipped surrounding aura. Ten
  warm colour anchors blend continuously; no extra temperature reading is inferred.
- Above50% utilisation, smoothly increase existing irregular yellow/blue packet
  cadence:2x at60%,3x at80%,4x at100%. Higher load also selects denser existing
  atlas stages. Missing heat/power still suppresses its respective discharge.
- Retain the same shared animation clock, image/shader assets, sampling cadence,
  fan and thermometer behavior, saved settings and layouts. Keep aura geometry
  retained across active sensor updates and stop all feedback for reduced motion.

## 0.26.0-preview.7

- Give the native settings caption explicit light/dark fill and text colors so
  its title and standard minimize, maximize and close controls remain readable
  with the extended glass frame. Apply after the guarded client paint, preserve
  the original mode once per surface, and release custom colors to Windows
  defaults during cleanup. Keep native window actions and close-to-tray behavior.
- Use an explicit low-tint Acrylic compatibility carrier for the bar, settings
  and details. Keep the continuous foreground transparency control independent
  from icon/text opacity. Ordinary widget and default Raster blur remain on their
  existing carrier; dragging the slider adds no native request or timer.
- Replay a theme changed inside native setup once; if it changes again, clear
  safely and use the existing bounded recovery with the latest theme. Do not
  cache that transient fallback. Continue caption restoration after ordinary
  cleanup read errors, while never crossing ownership or surface generations.
- Preserve original icons, animation assets and cadence, profiles, sampling,
  history and layouts. Own-window native-caption renders and isolated behavior
  checks do not certify the active desktop compositor's glass appearance.

## 0.26.0-preview.6

- Keep bar material and continuous 0–100% transparency controls visible without
  opening secondary settings. Editing an inherited slider makes only the bar
  independent. Apply saves the bar branch; global/widget drafts remain separate.
- Use a lighter bar-only coating, shared by the real band and its previews.
  Paint only existing bands/details during preview, with no metric-model update,
  AppBar placement, extra timer or per-step native blur reconfiguration. Restore
  saved appearance on hide; replay the latest preview after reentrant refresh.
- Use the existing activation-independent Raster compatibility blur for settings
  and details, keeping the transparent foreground and WUJI-style reading planes.
  Prepare before first Show, retain generation/ownership and cleanup guards, and
  use a readable solid fallback when the native request fails. Native API success
  and offscreen tests do not certify the desktop compositor's appearance.
- Retain original icons, animations, shader assets, profile, collection and history.

## 0.26.0-preview.5

- Composite the existing four arc-atlas cells in one RHI shader quad, preserving
  premultiplied source-over order, inherited opacity, stage/frame interpolation,
  atlas artwork and cadence. Retain the original four-image path for software
  rendering and shader errors. Include the original GLSL and generated Qt asset.
- Stop calculating unrelated phases in composite fan ticks. Keep the existing
  per-frame rotor, positive-reading continuity, speed controls and stopping rules.
- Preserve configuration, data collection intervals, device sources and history.

## 0.26.0-preview.4

- Move continuous fan rotation to frame-driven updates in the existing shared
  per-window clock. Keep other effects at their previous bounded cadence; use
  the original background timer when no continuous rotor is subscribed. The
  two drivers run exclusively and retire with the last active subscriber.
- Preserve phase and subscriptions during positive readings and speed changes.
  Bound delayed rotor steps below the four-blade half pitch to avoid apparent
  reversals, without restarting a duration-based animation on every sample.
- Rotate the retained fan layers with one parent transform and update only its
  relevant feedback channel per frame. Preserve the existing icons, palettes,
  strength/speed settings, stopping rules and sensor sampling frequency.

## 0.26.0-preview.3

- Add a validated installed profile pointer and stable production IPC identity,
  so launch contexts can share one explicitly selected profile. Explicit test
  data directories remain isolated. Invalid pointers fail clearly; no automatic
  profile merging, migration or silent reset. Preserve pointers on upgrades and
  read autostart from the selected profile. Add path-free identity diagnostics.
- Make high fan speeds visibly faster with smooth speed changes and a subtle
  retained rotor trail. Preserve the shared clock, phase and stop/reduced-motion
  rules; bound the visual rate to avoid four-blade stroboscopic reversal.
- Pass through genuine LibreHardwareMonitor Noise / dBA channels, expose them
  with a sound icon and cooling-detail context. Missing sources remain explicit;
  do not infer sound pressure from RPM or enable a microphone or extra drivers.
- Keep group, duplex and settings-preview icon delegates alive across ordinary
  readings. Replace their models only when ordered membership changes; numeric
  values and hardware channels continue updating through live bindings. Preserve
  animation phases and clock subscriptions between samples, with smooth target
  changes and the existing zero/missing/hidden/reduced-motion stopping rules.
- Avoid a transient non-duplex state when switching between two-line and inline
  paired readouts. Keep drag freezing, structural changes and layout measuring
  separate from ordinary value updates, without adding animation timers.
- Add a visual guide and reproducible light/dark GIFs covering hardware effects,
  display styles, optional controls and material limitations. Demonstrations use
  synthetic data and offscreen QML; they are not native rendering benchmarks.

## 0.26.0-preview.2

- Stop treating the Shell's fullscreen ordering notification as a global veto
  on menu-bar details. A visible bar accepts a new click, hover or explicit
  details action even while either display retains a fullscreen observation.
  Continue applying the native AppBar ordering notifications independently.
- On a fresh entering transition, cancel only the affected host's older
  automatic hover. Defer its window cleanup outside the native callback and
  bind it to the exact panel and request generation. New pointer intent and
  pinned details survive delayed or duplicate notifications and other displays.
- Distinguish observed fullscreen ordering from detail admission in the local
  diagnostic snapshot. Preserve lifecycle, pause, HWND ownership, failed-cleanup
  and material preparation checks; do not infer which other app is fullscreen.
- Refine optional thermometer warmth, fan rotation and CPU/GPU core feedback
  for slightly clearer movement at menu-bar sizes. Keep real temperature column
  heights, independent power/heat layers and the existing off/reduced-motion
  and missing-data rules; add no animation timers, nodes or image assets.
- Retain unchanged device inventories between readings instead of deep-copying
  them on every sample. Stop hidden or minimized history pages querying the
  store and resume their selected view on exposure. Keep every raw sample and
  the configured detection interval.

## 0.26.0-preview.1

- Recover hidden or minimized menu-bar details on the next click or hover.
  A retained pinned record no longer counts as a visible window. Clear only
  the failed request's own unpublished state, so a creation failure can retry.
- Guard detail replacement and delayed placement by request generation as
  well as window identity. An earlier callback or exception cannot close or
  retarget the newer metric, even when both requests reuse the same window.
- Invalidate old fullscreen observations only after a verified replacement
  Shell process. Keep the guard for same-process display-scaling broadcasts
  and unavailable metadata; apply fresh registration-time notifications before
  showing the bar. No polling or user-window content inspection is added.
- Add a bounded, read-only detail diagnostic snapshot to local status replies.
  Distinguish fullscreen suppression, pending hover, and actual host/client
  visibility without collecting metric readings or creating a window.

## 0.25.0-preview.2

- Separate thermometer feedback from processor overload effects. Temperature
  symbols use a real temperature column and a local yellow/red thermal glow,
  without electrical discharge, including previously saved manual effects.
  Retain the accepted independent thermal/power arcs on CPU and GPU symbols.
- Keep temperature feedback device-scoped, unit-independent and optional;
  missing readings, disabled motion and reduced-motion settings retain the
  static thermometer. Clarify the temperature-specific settings description.

## 0.25.0-preview.1

- Correct optional icon effects that used the current reading only as an on/off
  gate. Drive local color, amplitude and rhythm from normalized live readings,
  with a short transition between samples. Retain an unambiguous static outline
  and the user's chosen effect, intensity and speed.
- Give heat, directional transfer, energy, fan and load feedback distinct local
  accents that remain visible at actual menu-bar and paired-readout sizes.
  Preserve zero, missing-data, hidden-window and reduced-motion stopping rules.
- Shape thermal feedback as intermittent yellow/red discharge at changing
  positions, with bright cores, natural branches and complete decay between
  individual bursts. Real power drives an independently timed blue discharge;
  the layers can coexist without changing the measured number or load area.
  Keep fan feedback to a clear rotating rotor and fixed hub.
- Add hardware-response profiles for processors, memory, transfer, batteries,
  fans, volumes and NVMe temperature. Independent real channels can coexist;
  missing load does not suppress a real thermal or power channel. Keep selected
  devices and canonical units isolated. Never infer memory heat or map SSD wear
  to current activity. Blend continuously across ten visual stages with
  increasing displacement, branch density and burst rate, without quantizing
  measured numbers.
- Keep these effects opt-in. Their visual response is not a calibrated fan RPM,
  electrical propagation simulation, temperature limit or alert severity.

## 0.24.0-preview.1

- Redesign optional menu-bar icon motion around each symbol's structure:
  separate transfer arrows, stationary fan hubs, local heat plumes and quiet
  inner-core feedback. Keep readable outlines and measured hit geometry stable.
  Use elapsed time for delayed ticks; retain default-off, strength, speed and
  reduced-motion controls without interpreting decorative rhythm as telemetry.
- Reorganize detail panels around current readings and real recent trends,
  followed by logical-processor load and related measurements. Use two-column
  groups, visible header actions and sample inspection with real gaps and units.
- Add an exact-width travelling drag preview and active-detail highlighting.
  Preserve source hit slots during dragging; release outside the strip or use
  the right mouse button to cancel without saving. Do not take keyboard focus
  from the application underneath the live bar.
- Keep automatic-network and system-volume history bound to the currently
  named device. Preserve idle zero, pre-device gaps, paired directions and unit
  conversions instead of splicing another device into the same chart.
- Exercise real preferences across fresh processes, section-only apply, live
  reordering, pending drafts and failed atomic writes. Keep the existing native
  Windows material backends; offscreen checks do not certify desktop blur.

## 0.23.0-preview.1

- Add three complete menu-bar treatments: Classic, Capsule and Instrument.
  Share the same chrome between the real bar and its live previews, including
  group boundaries, hover, pinned details, dragging and the overflow control.
  Choose treatments directly from miniature live bars; material inheritance,
  metric order, units, targets and existing display formats remain independent.
- Refine the ten metric formats with consistent numeric alignment, secondary
  units, paired directions and quantity-specific gauges. Preserve the exact
  measured widths and native hit regions at 28/32/40 logical pixels.
- Refine optional icon decorations and add continuous intensity and speed
  controls. Keep movement local, below 30 updates per second, and stop it when
  hidden, minimized, missing, inactive or reduced-motion is requested. Treat
  GPU fan percentages as fan motion in automatic mode, without implying RPM.
- Preserve default static legacy configurations and the existing native
  material path. Offscreen examples demonstrate layout, not Windows blur.
- Keep a history cursor chosen by the keyboard when pointer notifications
  arrive without movement; actual mouse motion resumes sample inspection.

## 0.22.0-preview.1

- Add live per-logical-processor utilization to CPU details, with adaptive,
  scrollable cells and related frequency, temperature, package power and fan
  readings. Preserve valid zero, missing channels, independent sample age and
  recovery baselines; do not invent physical-core telemetry or per-core watts.
- Put visible adjust and remove buttons beside each menu-bar item. Give quiet
  action buttons clear boundaries, hover, focus and disabled states.
- Stage group membership and order locally with explicit Cancel and Confirm
  actions. Reject conflicting external edits, retain failed submissions for retry
  and include unconfirmed group edits in safe-exit protection.
- Add optional heat, flow, fan rotation and pulse decorations to menu-bar icons.
  Keep legacy configurations static by default, preserve independent device and
  paired-channel values, and stop motion for unavailable, zero, hidden or
  reduced-motion states. Decorative strength uses canonical units and does not
  indicate an alarm or an additional sensor reading.

## 0.21.0-preview.1

- Group up to four CPU or same-device GPU readings in one menu-bar item, while
  retaining existing display styles, units, device selection and the primary
  reading. Reorder, hover and overflow operate on the whole group; members retain
  independent missing-data states and their own trend units.
- Retain the PDH CPU-power observation time across cached reads so history does
  not count a cached value as a new hardware sample. Other providers keep their
  own timestamps when replacing that reading.
- Surface channel-level provider failures in diagnostics, including dictionary
  channel reports. Preserve allowlisted API names and numeric error codes in
  anonymous diagnostic exports without device identifiers or raw error strings.
- Keep keyboard-selected dropdown options in view, and give chart inspection
  priority over the settings window's Escape shortcut.
- Wait for the actual old process to exit before installation, recheck after
  staging, and leave an active dirty instance untouched. Clean up the server,
  owned PID marker and sampling resources after startup or shutdown failures.

## 0.20.0-preview.2

- Keep history read, write and clear failures independent. A temporary reader
  error must not postpone healthy writes; a successful read recovers its own
  state without hiding another operation's error.
- Reset source-time deduplication after a significant backwards system-clock
  correction, while preserving cached-sample filtering and bounded write cadence.
- Anchor history aggregation to a fixed time grid, so refreshing the window does
  not redistribute old observations into different means. Clip partial edge bins
  to the requested range and retain the point budget and exact summary values.
- Reusing the current scene no longer overwrites Previous layout or rearranges
  desktop windows. It can still discard pending workspace edits while retaining
  unrelated preference drafts. Restoring Previous layout shows the restored
  workspace's actual applied identity.
- Use one bounded 8 MiB UTF-8 budget for scene reads and writes. Eight legitimate
  complex workspaces remain readable; oversized replacements fail before changing
  the original file. Earlier valid scene files above 1 MiB can be read again.
- Dismiss an unconfirmed history deletion when leaving or hiding the page, and
  preserve an inspected chart observation across refreshes while its series,
  unit and real timestamp remain valid.
- Keep existing history visible after a failed clear when reading still succeeds,
  and contain reader rollback/close errors without losing their original API code.
- Add a six-image native-interface gallery to the repository README, with
  synthetic-data labels and reviewed source-only image assets.

## 0.20.0-preview.1

- Add local history for supported CPU, memory, battery, power, fan, GPU and
  per-adapter network readings, with 10-minute, 1-hour and 24-hour views. Keep
  source timestamps, missing intervals, weighted means and real extrema; use
  straight segments and min/max ranges rather than smoothed decorative curves.
- Keep one-second buckets for an hour and minute rollups for seven days. Batch
  normal writes at most once per second and isolate history failures from live
  readings. Recording can be paused or cleared independently of layout drafts.
- Add previewable workspace scenes, named local layouts and recovery of the
  saved layout from before the last scene switch. Preserve unrelated preferences
  and roll back scene recovery state if saving the new configuration fails.
- Replace the source-text wall with actionable status cards, expandable API
  details, a fresh-reading check and an allowlisted diagnostic export without
  raw readings, device identifiers or local paths.
- Route supported top-bar details directly to the correct metric and device's
  history. Stop diagnostic timers during shutdown and reject reentrant settings
  requests after the owning host is replaced or closed.
- Preserve the approved Niangao artwork, existing display styles and native
  Windows material paths. Offscreen visual checks do not verify native blur.

## 0.19.0-preview.2

- Isolate Windows battery initialization and query failures from other readings;
  preserve API/error details, clear failed battery values, and retry after a delay.
- Enumerate NVIDIA devices independently. An inaccessible GPU 0 must not hide a
  healthy GPU 1 or silently turn it into the default device.
- Retain failed NVML cleanup ownership and retry before initializing a replacement;
  keep cleanup failures separate from the original reading error.
- Block new top-bar hosts and details as shutdown begins, including callbacks
  during preparation or cleanup. Retain failed cleanup resources for an explicit
  retry and do not reopen settings or menus after shutdown.
- Hide a closing top bar before clearing its material. A failed material request
  must not leave the old bar visible or release its ownership prematurely.

## 0.19.0-preview.1

- Isolate live sensor delivery from diagnostic-file export failures. Permission
  errors or a full disk must not stop healthy readings from reaching the interface.
- Preserve network/disk API failure reasons and numeric error codes instead of
  reporting every unavailable reading as a counter warm-up.
- Reuse unchanged HWiNFO registry exports after verifying access and their original
  FILETIME; do not repeatedly enumerate and parse every channel at fast sampling rates.
- Prepare a clean, allowlisted source snapshot with SHA-256 file integrity checks;
  omit old application releases, local profiles, logs and private QA records.
- Offer original new application versions under PolyForm Noncommercial 1.0.0;
  retain third-party and earlier MIT rights explicitly.
- Document a safe isolated test workflow and the limits of sensor and glass checks.

This is a development preview. An offscreen layout check is not proof of Windows
composition quality or universal hardware compatibility.
