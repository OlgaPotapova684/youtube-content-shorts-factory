#!/usr/bin/env python3
"""
Генерация Short по текстовому промпту.
Использует настройки из config/api_config.yaml (платформа, модели).
Сначала генерируется сценарий, опционально — картинки к сценам (DALL-E 2 и др.), затем собирается видео.

Использование:
  python scripts/generate_short.py "Чек-лист: 5 способов выспаться"
  echo "Топ-3 приёма тайм-менеджмента" | python scripts/generate_short.py

API-ключ: переменная из api_config.yaml (api_key_env), по умолчанию OPENAI_API_KEY.
Положи ключ в .env в корне проекта или задай в окружении.
"""
import base64
import json
import re
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from api_config_loader import get_api_key, load_api_config


def get_client():
    """OpenAI-совместимый клиент с параметрами из config/api_config.yaml."""
    try:
        from openai import OpenAI
    except ImportError:
        print("Установи клиент: pip install openai")
        sys.exit(1)
    cfg = load_api_config()
    key = get_api_key(cfg)
    if not key:
        env_name = cfg.get("api_key_env", "OPENAI_API_KEY")
        print(f"Задай {env_name} в .env или в окружении.")
        sys.exit(1)
    return OpenAI(
        api_key=key,
        base_url=cfg.get("api_base_url"),
    ), cfg


def generate_scenario(prompt: str, client, chat_model: str) -> dict:
    """По промпту возвращает { title, scenes: [...] }."""
    system = """Ты помогаешь создавать сценарии для вертикальных Shorts (до 60 сек).
Ответь ТОЛЬКО валидным JSON без markdown и пояснений.
Формат:
{
  "title": "Короткое название ролика",
  "scenes": [
    {
      "text": "Текст на экране (1-2 строки, по-русски)",
      "duration_sec": 1.5,
      "background": "#1a1a2e",
      "background_bottom": "#16213e",
      "image_prompt": "Короткое описание картинки на английском: что нарисовать (сцена, объекты, настроение). Пример: Morning sunlight through sheer curtains in a modern bedroom, warm golden light, cinematic."
    }
  ]
}
Правила:
- 5–8 сцен; первая — заголовок/хук, последняя — призыв («Сохрани», «Попробуй»).
- Текст короткий, без переносов посередине фразы; можно \\n для двух строк.
- duration_sec: 1–2.5.
- background и background_bottom — hex-цвета тёмной палитры.
- image_prompt — ОБЯЗАТЕЛЬНО для каждой сцены: 1 предложение на английском, описание визуала для генерации картинки (что изображено: интерьер, природа, человек, предметы и т.д.). Без текста на картинке. Конкретно и наглядно."""

    resp = client.chat.completions.create(
        model=chat_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": f"Тема/промпт: {prompt}"},
        ],
        temperature=0.7,
    )
    text = (resp.choices[0].message.content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
    return json.loads(text)


def generate_scene_image(
    client, image_model: str, scene: dict, out_path: Path
) -> bool:
    """Генерирует изображение для сцены. Если есть image_prompt — рисуем по нему, иначе по тексту сцены."""
    size = "1024x1536" if "dall-e-3" in image_model.lower() else "1024x1024"
    image_prompt = (scene.get("image_prompt") or "").strip()
    scene_text = scene.get("text", "")
    if image_prompt:
        prompt = f"{image_prompt}. Vertical 9:16 composition, no text or letters in the image, cinematic, high quality, detailed."
    else:
        prompt = f"Minimalist vertical background for a short video slide. Theme: {scene_text}. Clean, no text in image, 9:16."
    try:
        resp = client.images.generate(
            model=image_model,
            prompt=prompt,
            size=size,
            response_format="b64_json",
            n=1,
        )
    except Exception as e:
        if "size" in str(e).lower() or "1024x1536" in str(e).lower():
            resp = client.images.generate(
                model=image_model,
                prompt=prompt,
                size="1024x1024",
                response_format="b64_json",
                n=1,
            )
        else:
            raise e
    b64 = getattr(resp.data[0], "b64_json", None)
    if not b64:
        return False
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(b64))
    return True


def scenario_to_config(data: dict) -> dict:
    """Собирает конфиг для сборки (сцены уже могут содержать поле image)."""
    return {
        "title": data.get("title", "Short"),
        "aspect": "9:16",
        "fps": 30,
        "light": True,
        "viral": True,
        "motion": "zoom",
        "scenes": data.get("scenes", []),
    }


def main() -> None:
    if len(sys.argv) > 1:
        prompt = " ".join(sys.argv[1:])
    else:
        prompt = sys.stdin.read().strip()
    if not prompt:
        print('Укажи промпт: python scripts/generate_short.py "Тема ролика"')
        sys.exit(1)

    print("Шаг 1/4: Читаю config/api_config.yaml и ключ из .env...")
    sys.stdout.flush()
    client, cfg = get_client()
    chat_model = cfg.get("chat_model", "gpt-4o-mini")
    image_model = (cfg.get("image_model") or "").strip()
    generate_images = cfg.get("generate_images") is True
    base_url = cfg.get("api_base_url", "")
    print(f"  API: {base_url or 'default'}, модель сценария: {chat_model}")
    sys.stdout.flush()

    print("Шаг 2/4: Генерирую сценарий (запрос к API — списание с баланса proxyapi)...")
    sys.stdout.flush()
    try:
        data = generate_scenario(prompt, client, chat_model)
    except Exception as e:
        print(f"Ошибка при вызове API: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    print(f"  Получено сцен: {len(data.get('scenes', []))}")
    sys.stdout.flush()

    if generate_images and image_model:
        safe_name = re.sub(r"[^\w\s-]", "", data.get("title", "Short"))[:40].strip().replace(" ", "_") or "generated"
        images_dir = PROJECT_ROOT / "output" / f"generated_{safe_name}_{int(time.time())}" / "images"
        images_dir.mkdir(parents=True, exist_ok=True)
        print(f"Генерирую картинки ({image_model})...")
        for i, scene in enumerate(data.get("scenes", [])):
            out_path = images_dir / f"scene_{i:03d}.png"
            try:
                generate_scene_image(client, image_model, scene, out_path)
                data["scenes"][i]["image"] = str(out_path.relative_to(PROJECT_ROOT))
            except Exception as e:
                print(f"  Сцена {i}: ошибка — {e}, буду без картинки.")

    config = scenario_to_config(data)

    print("Шаг 3/4: Сохраняю сценарий в config/shorts/...")
    sys.stdout.flush()
    import yaml
    out_dir = PROJECT_ROOT / "config" / "shorts"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^\w\s-]", "", config["title"])[:40].strip().replace(" ", "_") or "generated"
    yaml_path = out_dir / f"generated_{safe_name}.yaml"
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.dump(config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    print(f"  Файл: {yaml_path}")
    sys.stdout.flush()

    print("Шаг 4/4: Собираю видео (ffmpeg)...")
    sys.stdout.flush()
    import subprocess
    r = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "build_short.py"), str(yaml_path)],
        cwd=str(PROJECT_ROOT),
    )
    if r.returncode != 0:
        print(f"Ошибка сборки видео (код {r.returncode}). Проверь, что ffmpeg установлен.")
        sys.exit(r.returncode)

    title_for_file = (config.get("title", "short") or "short").replace(" ", "_")[:50]
    out_mp4 = PROJECT_ROOT / "output" / f"{title_for_file}.mp4"
    print("")
    print("Готово. Видео сохранено:")
    print(f"  {out_mp4}")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
