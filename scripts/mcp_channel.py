"""Канал прокси 1c-mcp-toolkit: адрес пробы и ответ `/1c/status`.

Проба нужна двум входам — `doctor.py` (прокси жив, клиент 1С канал не
опрашивает) и `db_status.py` (группа «канал» в `--status`). Правило одно,
поэтому код один: 200 с `last_seen_at: null` — канал без клиента, значение —
последний контакт.

Эндпоинт общий для всех каналов: недоступность, 404 или чужой ответ значат
«не прокси тулкита» — проверка канала пропускается, вердикт живости не
меняется.
"""
import json
import urllib.parse
import urllib.request

from contour_paths import channel_url

# Проба не держит диагностику: прокси на localhost отвечает мгновенно,
# таймаут — граница для чужого/зависшего эндпоинта.
PROBE_TIMEOUT = 1.5


def origin(url: str) -> str:
	"""Оригин прокси из адреса MCP-строки: `http://host:port/mcp` → `http://host:port`."""
	split = urllib.parse.urlsplit(url)
	if not split.scheme or not split.netloc:
		return ""
	return f"{split.scheme}://{split.netloc}"


def main_channel(url: str, contour: dict) -> str:
	"""Канал main: `channel` из query адреса, затем `1c_db.channel`, иначе `default`."""
	values = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("channel") or []
	if values:
		return values[0]
	layer = contour.get("1c_db") if isinstance(contour, dict) else None
	channel = layer.get("channel") if isinstance(layer, dict) else None
	return channel if isinstance(channel, str) and channel else "default"


def probe(url: str, channel: str, timeout: float = PROBE_TIMEOUT):
	"""Ответ `/1c/status` прокси либо None.

	None — эндпоинт не ответил, ответил не 200, ответ не JSON-объект или это
	не прокси тулкита. Ответ без `last_seen_at` возвращается как есть:
	контракт эндпоинта проверяет вызывающий — он знает, молчание это или
	незнакомый ответ.
	"""
	target = origin(url)
	if not target:
		return None
	try:
		with urllib.request.urlopen(channel_url(f"{target}/1c/status", channel),
		                            timeout=timeout) as response:
			if response.status != 200:
				return None
			payload = json.loads(response.read(65536).decode("utf-8"))
	except Exception:  # noqa: BLE001 — любая причина = «не прокси тулкита»
		return None
	return payload if isinstance(payload, dict) else None