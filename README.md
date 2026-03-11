# Контент-завод для YouTube Shorts

Учебный проект: создание вертикальных Shorts без публикации. Оптимизировано под Mac с 8 ГБ RAM.

## Быстрый старт

1. **Установить зависимости**
   ```bash
   brew install ffmpeg
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Собрать первый Short**
   ```bash
   python scripts/build_short.py config/shorts/fact_01.yaml
   ```
   Файл появится в папке `output/`.

3. **Собрать второй пример (цитата)**
   ```bash
   python scripts/build_short.py config/shorts/quote_01.yaml
   ```

## Веб-интерфейс (localhost)

Форма: описание задачи, загрузка картинок (по порядку кадров) и музыки → сборка Short.

```bash
source venv/bin/activate
pip install flask
python app.py
```

Открой в браузере: **http://127.0.0.1:5000**

## Структура

- `config/shorts/` — YAML-описания роликов (сцены, текст, длительность, фон).
- `scripts/build_short.py` — скрипт сборки одного Short из YAML.
- `assets/` — шрифты и фоны (опционально).
- `output/` — готовые MP4.

## Темы и идеи

См. **PLAN.md** — два варианта архитектуры (Python-конвейер и минималистичный), пошаговый план и подборка тем для Shorts.

## Генерация по промпту

По текстовому описанию генерируется сценарий (и опционально картинки DALL-E 2), затем собирается видео.

1. **Настрой API** в `config/api_config.yaml`: платформа (`api_base_url`), модели (`chat_model`, `image_model`), при необходимости `generate_images: true` для картинок к сценам. По умолчанию — proxyapi.ru и dall-e-2.
2. Ключ API — в `.env` (имя переменной в конфиге, по умолчанию `OPENAI_API_KEY`). См. `.env.example`.
3. Запусти:
   ```bash
   pip install openai
   python scripts/generate_short.py "Чек-лист: 5 способов выспаться"
   ```
   Готовый ролик — в `output/`, сценарий — в `config/shorts/generated_*.yaml`.

## Музыка

Положи MP3 в `assets/music/`. В YAML добавь строку (путь от корня проекта):

```yaml
music: "assets/music/calm.mp3"
```

Трек зациклится под длину ролика и наложится как фон (~25% громкость).

## Создание своего Short вручную

Скопируй любой YAML из `config/shorts/`, измени `title` и `scenes` (поля `text`, `duration_sec`, `background` в формате `#rrggbb`). Запусти:

```bash
python scripts/build_short.py config/shorts/твой_файл.yaml
```
