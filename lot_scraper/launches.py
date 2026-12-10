"""Проверенные новые старты и ещё не подключённые предложения; без вымышленных лотов."""
import json
from pathlib import Path


def load_launches():
    return json.loads(Path(__file__).with_name('launches.json').read_text(encoding='utf-8'))
