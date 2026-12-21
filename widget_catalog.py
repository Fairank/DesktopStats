"""Declarative widget templates, independent of desktop instance identities."""

from responsive_layout import STRIP_HEIGHT

GLASS_DEFAULTS = {
    "glass_transparency": 50.0,
    "glass_curvature": 50.0,
}

MODULES = {
    "cpu": dict(
        label="CPU",
        subtitle="温度 · 使用率 · 频率",
        color="#2884ff",
        category="cpu",
        primary={"temp": "温度", "usage": "使用率", "frequency": "频率"},
        secondary={"usage": "使用率", "temp": "温度", "cores": "核心 / 线程", "none": "不显示"},
    ),
    "gpu": dict(
        label="GPU",
        subtitle="温度 · 使用率 · 功率",
        color="#16a6a1",
        category="gpu",
        primary={"temp": "温度", "usage": "使用率", "power": "显卡功耗"},
        secondary={
            "usage_power": "使用率 + 显卡功耗",
            "usage": "使用率",
            "power": "显卡功耗",
            "vram": "显存",
            "none": "不显示",
        },
    ),
    "memory": dict(
        label="内存",
        subtitle="使用量 · 占用率",
        color="#9273e8",
        category="memory",
        primary={"percent": "占用率", "used": "已用容量"},
        secondary={"capacity": "已用 / 总容量", "available": "可用容量", "none": "不显示"},
    ),
    "vram": dict(
        label="显存",
        subtitle="使用量 · 容量",
        color="#74859d",
        category="gpu",
        primary={"used": "已用容量", "percent": "占用率"},
        secondary={"capacity": "总容量", "none": "不显示"},
    ),
    "battery": dict(
        label="电池",
        subtitle="电量 · 续航 · 容量",
        color="#35b47e",
        category="battery",
        primary={"percent": "电量", "voltage": "电压", "time": "预计剩余时间"},
        secondary={"state": "供电状态", "power": "充 / 放电功率", "none": "不显示"},
    ),
    "power": dict(
        label="电力",
        subtitle="充电输入 · 放电输出",
        color="#e4a445",
        category="power",
        primary={"watts": "充 / 放电功率", "voltage": "电压"},
        secondary={"state": "充 / 放电方向", "battery": "电池电量", "none": "不显示"},
    ),
    "network": dict(
        label="网络",
        subtitle="下载 · 上传 · 流量",
        color="#4c93bd",
        category="network",
        primary={"download": "下载速度", "upload": "上传速度"},
        secondary={"none": "不显示"},
    ),
    "disk": dict(
        label="磁盘",
        subtitle="读写速度 · 存储空间",
        color="#c18160",
        category="disk",
        primary={"read": "磁盘读取速度", "write": "磁盘写入速度", "percent": "磁盘空间占用"},
        secondary={"none": "不显示"},
    ),
    "custom": dict(
        label="自由组合",
        subtitle="把关心的指标放在一起",
        color="#887bd8",
        category="custom",
        primary={"usage": "处理器使用率"},
        secondary={"none": "不显示"},
    ),
}
CATEGORIES = {
    "all": "全部",
    "cpu": "处理器",
    "gpu": "图形与显存",
    "memory": "内存",
    "battery": "电池",
    "power": "电力与温度",
    "cooling": "散热",
    "network": "网络",
    "disk": "磁盘",
    "custom": "自由组合",
    "advanced": "扩展传感器",
}
TEMPLATES = {
    "status_bar": dict(
        kind="custom",
        category="custom",
        label="顶部状态条",
        description="紧凑横向信息，点击查看详情",
        content=[
            "cpu_usage",
            "gpu_usage",
            "ram_percent",
            "cpu_power",
            "battery_percent",
            "net_download",
        ],
        form="bar",
        layout_mode="auto",
        width=900,
        height=STRIP_HEIGHT,
        dock="top",
        layer="desktop",
        show_title=False,
        chart=False,
    ),
    "cooling": dict(
        kind="custom",
        category="cooling",
        label="散热风扇",
        description="CPU 与 GPU 风扇的实际转速",
        content=["cpu_fan_rpm", "gpu_fan_rpm"],
        presentation="list",
        form="wide",
    ),
    "cpu": dict(
        kind="cpu",
        label="处理器",
        description="负载、温度和实时频率",
        content=["cpu_usage", "cpu_temp", "cpu_frequency"],
    ),
    "cpu_cores": dict(
        kind="cpu",
        label="每核负载",
        description="每个逻辑处理器的实时使用率",
        content=["cpu_usage"],
        presentation="cores",
    ),
    "gpu": dict(
        kind="gpu",
        label="显卡",
        description="显卡负载、温度和板卡功率",
        content=["gpu_usage", "gpu_temp", "gpu_power"],
    ),
    "memory": dict(
        kind="memory",
        label="内存",
        description="占用率、已用和可用内存",
        content=["ram_percent", "ram_used_gb", "ram_available_gb"],
    ),
    "vram": dict(
        kind="vram",
        label="显存",
        description="显存占用与实际容量",
        content=["vram_percent", "vram_gb"],
    ),
    "battery": dict(
        kind="battery",
        label="电池",
        description="电量、预计续航和剩余能量",
        content=["battery_percent", "battery_time_minutes", "battery_remaining_wh"],
    ),
    "power": dict(
        kind="power",
        label="电力流向",
        description="CPU、GPU 功率与电池充放电",
        content=[
            "cpu_power",
            "gpu_power",
            "battery_charge_watts",
            "battery_discharge_watts",
        ],
        presentation="list",
        form="wide",
    ),
    "network": dict(
        kind="network",
        label="网络速率",
        description="选择网卡，查看下载与上传",
        content=["net_download", "net_upload"],
        presentation="list",
    ),
    "traffic": dict(
        kind="network",
        label="网络流量",
        description="网卡计数器累计接收与发送",
        content=["net_received_gb", "net_sent_gb"],
        presentation="list",
    ),
    "disk": dict(
        kind="disk",
        label="磁盘读写",
        description="选择物理磁盘，查看实时读写",
        content=["disk_read", "disk_write"],
        presentation="list",
    ),
    "storage": dict(
        kind="disk",
        label="存储空间",
        description="选择分区，查看占用与剩余空间",
        content=["disk_percent", "disk_used_gb", "disk_free_gb"],
    ),
    "thermals": dict(
        kind="custom",
        category="power",
        label="温度与功率",
        description="CPU 与 GPU 的真实传感器读数",
        content=["cpu_temp", "gpu_temp", "cpu_power", "gpu_power"],
        presentation="list",
        form="wide",
    ),
    "overview": dict(
        kind="custom",
        label="系统总览",
        description="一块卡片，自由组合六项指标",
        content=["cpu_usage", "gpu_usage", "ram_percent", "battery_percent"],
        presentation="list",
        form="wide",
    ),
    "custom": dict(
        kind="custom",
        label="自由组合",
        description="从指标库逐项添加所需内容",
        content=["cpu_usage"],
    ),
}


def widget_defaults(kind):
    meta = MODULES[kind]
    return dict(
        kind=kind,
        template=kind if kind in TEMPLATES else "custom",
        enabled=True,
        primary=next(iter(meta["primary"])),
        secondary=next(iter(meta["secondary"])),
        chart=True,
        size=None,
        content=None,
        sensor_bindings={},
        title="",
        show_title=True,
        skin=None,
        **dict.fromkeys(GLASS_DEFAULTS),
        grouped=kind in ("cpu", "gpu", "memory"),
        presentation="auto",
        form="square",
        width=None,
        height=None,
        layout_mode="auto",
        columns=2,
        metric_positions={},
        dock="free",
        layer="desktop",
        screen_mode="auto",
        screen_target="",
        precision="auto",
        temperature_unit="C",
        network_unit="MBps",
        network_target="auto",
        disk_target="all",
        volume_target="system",
        gpu_target="0",
        storage_target="0",
    )


def from_template(key):
    template = TEMPLATES[key]
    result = widget_defaults(template["kind"])
    result.update(template=key, content=list(template["content"]))
    for field in (
        "presentation",
        "form",
        "layout_mode",
        "width",
        "height",
        "dock",
        "layer",
        "show_title",
        "chart",
    ):
        if field in template:
            result[field] = template[field]
    return result
