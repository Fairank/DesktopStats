"""Reviewed short display names, separate from the complete metric catalogue.

Order matches the eight supported UI languages. Short names retain measurement
source and battery direction; they are selected only after real font measurement.
"""

from functools import lru_cache

from external_sensor import EXTERNAL_SLOTS
from localization import LANGUAGES, translate
from metrics import METRICS, metric_info

# Keep raw sensor names in METRICS for diagnostics and provider bindings.
# Each override describes one exact reading; do not infer names from substrings.
_DISPLAY_NAMES = {
    "cpu_temp": "处理器温度",
    "cpu_usage": "处理器使用率",
    "cpu_frequency": "处理器频率",
    "cpu_power": "处理器功耗",
    "gpu_temp": "显卡温度",
    "gpu_usage": "显卡使用率",
    "gpu_power": "显卡功耗",
    "gpu_asic_power": "显卡芯片功耗",
    "gpu_clock": "显卡核心频率",
    "gpu_fan_percent": "显卡风扇目标转速",
    "cpu_fan_rpm": "处理器风扇转速",
    "gpu_fan_rpm": "显卡风扇转速",
    "ram_percent": "内存占用",
    "vram_percent": "显存占用",
    "battery_watts": "电池充放电功率",
    "battery_charge_watts": "电池充电功率",
    "battery_discharge_watts": "电池放电功率",
    "dc_input_watts": "直流输入功率",
    "disk_read": "磁盘读取速度",
    "disk_write": "磁盘写入速度",
    "disk_percent": "磁盘空间占用",
}


_ROWS = """
cpu_temp|CPU 温度|CPU 溫度|CPU temp.|CPU温度|CPU 온도|CPU-Temp.|Temp. CPU|Temp. CPU
cpu_usage|处理器占用|處理器使用率|CPU usage|CPU使用率|CPU 사용률|CPU-Last|Usage CPU|Uso CPU
cpu_frequency|CPU 频率|CPU 頻率|CPU clock|CPU周波数|CPU 클럭|CPU-Takt|Fréq. CPU|Frec. CPU
cpu_cores|物理核心|實體核心|CPU cores|物理コア|물리 코어|CPU-Kerne|Cœurs CPU|Núcleos CPU
cpu_threads|逻辑线程|邏輯執行緒|CPU threads|論理スレッド|CPU 스레드|CPU-Threads|Threads CPU|Hilos CPU
cpu_power|CPU 功耗|CPU 功耗|CPU power|CPUパッケージ|CPU 패키지|CPU-Paket|Package CPU|Paquete CPU
gpu_temp|GPU 温度|GPU 溫度|GPU temp.|GPU温度|GPU 온도|GPU-Temp.|Temp. GPU|Temp. GPU
gpu_usage|GPU 使用率|GPU 使用率|GPU usage|GPU使用率|GPU 사용률|GPU-Last|Usage GPU|Uso GPU
gpu_power|GPU 功耗|GPU 功耗|GPU power|GPU電力|GPU 전력|GPU-Leistung|Puiss. GPU|Pot. GPU
gpu_asic_power|GPU 芯片|GPU 晶片|GPU ASIC|GPUチップ|GPU 칩|GPU-Chip|Puce GPU|Chip GPU
gpu_clock|GPU 频率|GPU 頻率|GPU clock|GPU周波数|GPU 클럭|GPU-Takt|Fréq. GPU|Frec. GPU
gpu_memory_clock|显存频率|顯存頻率|VRAM clock|VRAM周波数|VRAM 클럭|VRAM-Takt|Fréq. VRAM|Frec. VRAM
gpu_fan_percent|GPU 风扇|GPU 風扇|GPU fan|GPUファン|GPU 팬|GPU-Lüfter|Ventil. GPU|Vent. GPU
cpu_fan_rpm|CPU 风扇|CPU 風扇|CPU fan|CPUファン|CPU 팬|CPU-Lüfter|Ventil. CPU|Vent. CPU
gpu_fan_rpm|GPU 风扇|GPU 風扇|GPU fan|GPUファン|GPU 팬|GPU-Lüfter|Ventil. GPU|Vent. GPU
system_fan_rpm|系统风扇|系統風扇|System fan|システムファン|시스템 팬|Systemlüfter|Ventil. syst.|Vent. sistema
ram_percent|内存占用|記憶體用量|RAM usage|RAM使用率|RAM 사용률|RAM-Last|Usage RAM|Uso RAM
ram_used_gb|已用内存|已用記憶體|RAM used|使用中RAM|사용 RAM|RAM belegt|RAM utilisée|RAM usada
ram_available_gb|可用内存|可用記憶體|RAM free|空きRAM|가용 RAM|RAM frei|RAM libre|RAM libre
commit_free_gb|提交余量|認可餘量|Commit free|空きコミット|커밋 여유|Commit frei|Marge engagée|Margen de uso
ram_total_gb|总内存|總記憶體|RAM total|合計RAM|전체 RAM|RAM gesamt|RAM totale|RAM total
swap_percent|分页占用|分頁用量|Swap usage|スワップ使用率|스왑 사용률|Swap-Last|Usage swap|Uso swap
swap_used_gb|已用分页|已用分頁|Swap used|使用スワップ|사용 스왑|Swap belegt|Swap utilisé|Swap usada
vram_gb|已用显存|已用顯存|VRAM used|使用中VRAM|사용 VRAM|VRAM belegt|VRAM utilisée|VRAM usada
vram_total_gb|总显存|總顯存|VRAM total|合計VRAM|전체 VRAM|VRAM gesamt|VRAM totale|VRAM total
vram_free_gb|可用显存|可用顯存|VRAM free|空きVRAM|여유 VRAM|VRAM frei|VRAM libre|VRAM libre
vram_percent|显存占用|顯存用量|VRAM usage|VRAM使用率|VRAM 사용률|VRAM-Last|Usage VRAM|Uso VRAM
battery_percent|电池电量|電池電量|Battery level|電池残量|배터리 잔량|Akkustand|Niv. batterie|Nivel batería
battery_watts|电池充放电|電池充放電|Battery power|電池充放電|배터리 충방전|Akku-Leist.|Puiss. batt.|Pot. batería
battery_charge_watts|电池充电|電池充電|Batt. charge|電池充電|배터리 충전|Akku lädt|Batt. charge|Carga batería
battery_discharge_watts|电池放电|電池放電|Batt. dischg.|電池放電|배터리 방전|Akku entlädt|Batt. déch.|Descarga bat.
voltage|电池电压|電池電壓|Batt. voltage|電池電圧|배터리 전압|Akkuspannung|Tension batt.|Voltaje bat.
battery_remaining_wh|剩余能量|剩餘能量|Energy left|残り電力量|남은 에너지|Restenergie|Énergie rest.|Energía rest.
battery_time_minutes|剩余时间|剩餘時間|Time left|残り時間|남은 시간|Restlaufzeit|Temps restant|Tiempo rest.
dc_input_watts|DC 输入|DC 輸入|DC in|DC入力|DC 입력|DC ein|Entrée DC|Entrada CC
adapter_output_watts|适配器输出|變壓器輸出|Adapter out|アダプタ出力|어댑터 출력|Netzteil aus|Sortie adapt.|Salida adapt.
adapter_input_watts|充电器输入|充電器輸入|Charger input|充電器入力|충전기 입력|Netzteil ein|Entrée charg.|Entrada carg.
system_power|整机功耗|整機功耗|System power|システム電力|시스템 전력|Systemleist.|Puiss. système|Pot. sistema
net_download|下载速度|下載速度|Download|ダウンロード|다운로드|Download|Réception|Descarga
net_upload|上传速度|上傳速度|Upload|アップロード|업로드|Upload|Envoi|Subida
net_received_gb|累计接收|累計接收|Received total|受信合計|총 수신|Empfang ges.|Total reçu|Total recibido
net_sent_gb|累计发送|累計傳送|Sent total|送信合計|총 송신|Gesendet ges.|Total envoyé|Total enviado
disk_read|磁盘读取|磁碟讀取|Disk read|ディスク読込|디스크 읽기|Leserate|Lect. disque|Lectura disco
disk_write|磁盘写入|磁碟寫入|Disk write|ディスク書込|디스크 쓰기|Schreibrate|Écrit. disque|Escr. disco
disk_percent|磁盘占用|磁碟用量|Disk used %|ディスク使用率|디스크 사용률|Disk belegt|Disque utilisé|Disco usado
disk_used_gb|已用空间|已用空間|Disk used|使用済み容量|사용 공간|Belegter Platz|Espace utilisé|Esp. usado
disk_free_gb|可用空间|可用空間|Disk free|空き容量|가용 공간|Freier Platz|Espace libre|Espacio libre
disk_total_gb|磁盘容量|磁碟容量|Disk total|ディスク容量|디스크 용량|Gesamtplatz|Cap. disque|Cap. disco
net_rx_link|接收链路|接收鏈路|RX link|受信リンク|수신 링크|RX-Link|Lien RX|Enlace RX
net_tx_link|发送链路|傳送鏈路|TX link|送信リンク|송신 링크|TX-Link|Lien TX|Enlace TX
net_discards|丢弃包|捨棄封包|Discards|破棄|폐기|Verworfen|Rejets|Descartes
disk_latency_ms|盘响应|磁碟回應|Disk latency|応答時間|디스크 지연|Latenz|Latence|Latencia
storage_read_tb|累计读|累計讀|Total read|総読込|총 읽기|Gelesen|Total lu|Lectura total
storage_write_tb|累计写|累計寫|Total written|総書込|총 쓰기|Geschrieben|Total écrit|Escritura total
storage_power_hours|通电时间|通電時間|Power-on|通電時間|사용 시간|Betriebszeit|Durée|Horas
storage_temp|NVMe 温度|NVMe 溫度|NVMe temp.|NVMe温度|NVMe 온도|NVMe-Temp.|Temp. NVMe|Temp. NVMe
storage_spare_percent|NVMe 备用|NVMe 備用|NVMe spare|NVMe予備|NVMe 예비|NVMe-Reserve|Réserve NVMe|Reserva NVMe
storage_wear_percent|NVMe 寿命使用|NVMe 壽命使用|NVMe life used|NVMe寿命使用|NVMe 수명 사용|NVMe verbraucht|Usure NVMe|Vida NVMe usada
"""

COMPACT_LABELS = {}
for _row in _ROWS.strip().splitlines():
    _key, *_translations = _row.split("|")
    if len(_translations) != len(LANGUAGES):
        raise ValueError("A compact metric label needs all eight languages: " + _key)
    COMPACT_LABELS[_key] = dict(zip(LANGUAGES, _translations))


def display_label(metric, language, preferences=None):
    """Use the full name for actual rendering; provider channel names are literal."""
    if metric in EXTERNAL_SLOTS:
        return metric_info(metric, preferences)["label"]
    return translate(_DISPLAY_NAMES.get(metric, METRICS[metric]["label"]), language)


@lru_cache(maxsize=512)
def _fixed_names(metric, language):
    original = METRICS[metric]["label"]
    friendly = _DISPLAY_NAMES.get(metric, original)
    label = display_label(metric, language)
    technical = translate(original, language)
    short = COMPACT_LABELS[metric].get(language, COMPACT_LABELS[metric]["en"])
    terms = (metric, original, technical, friendly, label, translate(original, "en"),
             translate(friendly, "en"), short)
    # Both old and new full names remain searchable, including common queries
    # without a space between Latin abbreviations and Chinese characters.
    aliases = (text.replace(" ", "") for text in (original, technical, short))
    search = " ".join(dict.fromkeys((*terms, *aliases)))
    return label, technical if technical != label else "", search


def metric_names(metric, language, preferences=None, unit=None):
    """Give consumers their own mutable row, without caching user-supplied data."""
    if metric in EXTERNAL_SLOTS:
        meta = metric_info(metric, preferences)
        label, technical = meta["label"], ""
        search = metric + " " + label
    else:
        meta = METRICS[metric]
        label, technical, search = _fixed_names(metric, language)
    return dict(label=label, technical_label=technical,
                search=search + " " + (meta["unit"] if unit is None else unit))


def label_options(metric, full_label, language):
    short = COMPACT_LABELS.get(metric, {}).get(language)
    return tuple(dict.fromkeys((full_label, short or full_label)))
