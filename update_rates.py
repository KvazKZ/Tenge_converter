#!/usr/bin/env python3
"""Забирает официальные курсы Нацбанка РК и сохраняет их в rates.json.

Запускается автоматически раз в день через GitHub Actions
(см. .github/workflows/update-rates.yml). Использует только стандартную
библиотеку Python, ничего устанавливать не нужно.
"""
import json
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

ASTANA = timezone(timedelta(hours=5))
REQUIRED = ["USD", "EUR", "RUB", "CNY", "GBP", "AED"]  # без них файл не сохраняем


def source_urls():
    today = datetime.now(ASTANA).strftime("%d.%m.%Y")
    return [
        f"https://www.nationalbank.kz/rss/get_rates.cfm?fdate={today}",
        "https://www.nationalbank.kz/rss/rates_all.xml",
    ]


def download(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; rates-bot)"}
    )
    last = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except Exception as exc:  # повторяем при сетевых сбоях
            last = exc
            time.sleep(3)
    raise last


def parse(data):
    """Возвращает ({код: курс за 1 единицу}, дата_публикации_или_None)."""
    root = ET.fromstring(data)
    rates, pub = {}, None
    for item in root.iter("item"):
        code = (item.findtext("title") or "").strip()
        desc = (item.findtext("description") or "").strip().replace(",", ".")
        quant = (item.findtext("quant") or "1").strip() or "1"
        if not code:
            continue
        try:
            rates[code] = round(float(desc) / float(quant), 4)
        except ValueError:
            continue
        if pub is None:
            pub = (item.findtext("pubDate") or "").strip() or None
    return rates, pub


def to_iso(pub):
    if pub:
        try:
            return datetime.strptime(pub, "%d.%m.%Y").strftime("%Y-%m-%d")
        except ValueError:
            pass
    return datetime.now(ASTANA).strftime("%Y-%m-%d")


def main():
    errors = []
    for url in source_urls():
        try:
            rates, pub = parse(download(url))
            missing = [c for c in REQUIRED if c not in rates]
            if missing:
                raise ValueError(f"нет валют: {', '.join(missing)}")
            if not 100 < rates["USD"] < 2000:
                raise ValueError(f"подозрительный курс USD: {rates['USD']}")
            out = {
                "date": to_iso(pub),
                "fetched_at": datetime.now(ASTANA).isoformat(timespec="seconds"),
                "source": "Нацбанк РК",
                "rates": rates,
            }
            with open("rates.json", "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)
                f.write("\n")
            print(f"OK: {url}")
            print(f"Дата курсов: {out['date']}, USD = {rates['USD']}, EUR = {rates['EUR']}")
            return 0
        except Exception as exc:
            errors.append(f"{url}: {exc}")
            print(f"Не получилось: {url}: {exc}", file=sys.stderr)
    print("Все источники недоступны, rates.json не изменён.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
