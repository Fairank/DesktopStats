<h1 align="center"><img src="assets/icon-128.png" width="48" height="48" align="absmiddle" alt=""> 年糕 · Desktop Stats</h1>

<p align="center">一条 Windows 顶栏看清电脑负载，一个窗口跟踪多台设备的训练进度。</p>

<p align="center">
  <a href="https://github.com/Fairank/DesktopStats/releases/download/v0.26.0-preview.46/DesktopStats-0.26.0-preview.46-Windows-x64.zip"><img src="docs/screenshots/preview45/download.svg" width="268" alt="下载 Windows x64 安装包（ZIP）"></a><br>
  <strong>0.26.0-preview.46</strong> · 预览版 · 73.3 MiB · 完整解压后运行 <code>Install.cmd</code>
</p>

<p align="center">
  <a href="https://github.com/Fairank/DesktopStats/releases/tag/v0.26.0-preview.46">版本说明</a>　·
  <a href="https://github.com/Fairank/DesktopStats/blob/v0.26.0-preview.46/docs/USER_GUIDE.md#安装与使用">使用指南</a>　·
  <a href="https://github.com/Fairank/DesktopStats/releases/download/v0.26.0-preview.46/SHA256SUMS-0.26.0-preview.46.txt">SHA-256 校验</a>　·
  <a href="https://github.com/Fairank/DesktopStats/releases">所有版本</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/preview45/desktop-dark.png">
  <img src="docs/screenshots/preview45/desktop-light.png" width="100%" alt="顶部栏与四张桌面组件显示 CPU、显卡、内存和显存，右侧展开网速曲线">
</picture>

<p align="center"><sub>本页展示年糕的实际界面，设备、任务和读数均为演示数据。</sub></p>

**本版更新**　电脑唤醒或 Windows 资源管理器重启后，年糕会自动尝试恢复缺失的顶栏。

## 第一次使用

1. **安装**　下载 [Windows x64 安装包（ZIP）](https://github.com/Fairank/DesktopStats/releases/download/v0.26.0-preview.46/DesktopStats-0.26.0-preview.46-Windows-x64.zip)，完整解压后双击 `Install.cmd`。保留同一目录里的 `DesktopStats.exe` 和 `_internal`，无需另装 Python。升级前请先保存设置。
2. **选布局**　从系统托盘打开设置，在 **场景方案** 里预览日常、游戏或 AI 实验布局。喜欢简洁的桌面，可以关闭所有组件，只留顶部栏。
3. **看趋势**　拖动顶栏上的指标调整顺序，悬停看最近一分钟的变化，单击固定详情。找设置时，按 <kbd>Ctrl</kbd> + <kbd>K</kbd> 搜索。

## 电脑刚才为什么变慢了？

打开 **运行概览**，对照 CPU、显卡和内存曲线。点 **对比负载**，把三个指标放到同一条时间轴上，查看过去 10 分钟、1 小时或 24 小时的峰值。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/preview45/overview-dark.png">
  <img src="docs/screenshots/preview45/overview-light.png" width="100%" alt="运行概览中并排显示 CPU、显卡和内存曲线，下方是温度与风扇转速">
</picture>

<details>
<summary><strong>展开历史记录，查看三条曲线如何对齐</strong></summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/preview45/history-dark.png">
  <img src="docs/screenshots/preview45/history-light.png" width="100%" alt="历史记录在同一时间轴上对比处理器、显卡和内存的使用率">
</picture>

历史记录保存在本机，可随时暂停或清空。温度、功耗和转速取决于硬件提供的读数，缺测时可在 **传感器与来源** 查看原因。

</details>

在 **保护与回放** 里可设置内存、显存和温度预警。收到提醒后，点 **事件回放** 查看前后各 30 秒内的可用读数。内存紧张时，年糕会减少自身采集工作。遇到闪退或持续无响应，守护程序可自动重启年糕。

## 训练跑到哪一步了？

在设置中按 <kbd>Ctrl</kbd> + <kbd>7</kbd> 打开 **实验监控**，同时看本机与远程显卡还剩多少显存。年糕能识别常见的训练、推理和评测任务。接入含进度信息的日志后，还能查看步数和预计剩余时间。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/preview45/experiments-dark.png">
  <img src="docs/screenshots/preview45/experiments-light.png" width="100%" alt="实验监控示例，工作站正在训练，远程设备正在评测，刷新间隔设为 1 秒">
</picture>

- **刷新间隔**　可选自动或 1、2、5、10、30、60 秒。实际更新速度取决于设备、网络和日志写入频率。
- **来源管理**　给设备起个容易认的名字，或通过可信的 OpenSSH 主机和共享快照接入另一台电脑。快照共享默认关闭。[查看跨设备设置与进度文件示例](https://github.com/Fairank/DesktopStats/blob/v0.26.0-preview.46/docs/USER_GUIDE.md#实验进度与跨设备监控)

---

<p align="center">
  <strong><a href="https://github.com/Fairank/DesktopStats/releases/download/v0.26.0-preview.46/DesktopStats-0.26.0-preview.46-Windows-x64.zip">下载 Windows x64 预览版</a></strong>　·
  <a href="https://github.com/Fairank/DesktopStats/blob/v0.26.0-preview.46/CHANGELOG.md">更新记录</a>　·
  <a href="https://github.com/Fairank/DesktopStats/tree/v0.26.0-preview.46">浏览对应源码</a>
</p>

<details>
<summary>源码与开发文档</summary>

- 本页介绍的是 **0.26.0-preview.46**。[下载该版本源码](https://github.com/Fairank/DesktopStats/releases/download/v0.26.0-preview.46/DesktopStats-0.26.0-preview.46-source.zip) 或查看 [构建步骤](https://github.com/Fairank/DesktopStats/blob/v0.26.0-preview.46/docs/USER_GUIDE.md#develop-verify-and-build)。安装应用请使用上方的 Windows 压缩包。
- 仓库的 `main` 分支保留 **0.27.0-preview.2** 的代码。该分支的[功能与开发说明](docs/MAIN.md)、[视觉指南](VISUAL-GUIDE.md)和[变更记录](CHANGELOG.md)可单独查阅。

</details>

原创应用代码采用 [PolyForm Noncommercial 1.0.0](LICENSE)，仅限许可允许的非商业用途。详见[许可范围](LICENSING.md)、[署名要求](NOTICE)和[第三方声明](THIRD_PARTY_NOTICES.md)。
