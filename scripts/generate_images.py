#!/usr/bin/env python3
"""
Генерация картинок по теме (DALL-E 2 и др.) — без видео.
Использует config/api_config.yaml и .env.

Примеры:
  python scripts/generate_images.py "утренний кофе у окна"
  python scripts/generate_images.py "cozy morning in bedroom" --count 5
  python scripts/generate_images.py "город на закате" --out my_images
"""
import argparse
import base64
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from api_config_loader import get_api_key, load_api_config


def get_client():
    try:
        from openai import OpenAI
    except ImportError:
        print("Установи: pip install openai")
        sys.exit(1)
    cfg = load_api_config()
    key = get_api_key(cfg)
    if not key:
        print(f"Задай {cfg.get('api_key_env', 'OPENAI_API_KEY')} в .env")
        sys.exit(1)
    return OpenAI(api_key=key, base_url=cfg.get("api_base_url")), cfg


def generate_one(client, model: str, theme: str, index: int, out_path: Path, size: str = "1024x1024") -> bool:
    """Одна картинка по теме. theme — на любом языке, переведём в промпт для DALL-E."""
    prompt = f"High quality image, vertical 9:16 composition. Theme: {theme}. Cinematic, detailed, no text or letters in the image. Scene {index + 1}."
    try:
        resp = client.images.generate(
            model=model,
            prompt=prompt,
            size=size,
            response_format="b64_json",
            n=1,
        )
    except Exception as e:
        if "size" in str(e).lower():
            resp = client.images.generate(
                model=model,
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


def main():
    ap = argparse.ArgumentParser(description="Генерация картинок по теме (DALL-E 2)")
    ap.add_argument("theme", help="Тема картинок (на русском или английском)")
    ap.add_argument("--count", "-n", type=int, default=3, help="Сколько картинок (по умолчанию 3)")
    ap.add_argument("--out", "-o", default="output/generated_images", help="Папка для сохранения")
    args = ap.parse_args()

    client, cfg = get_client()
    model = (cfg.get("image_model") or "").strip()
    if not model:
        print("В config/api_config.yaml укажи image_model (например dall-e-2)")
        sys.exit(1)

    out_dir = PROJECT_ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    size = "1024x1536" if "dall-e-3" in model.lower() else "1024x1024"

    print(f"Тема: {args.theme}. Картинок: {args.count}. Модель: {model}")
    for i in range(args.count):
        path = out_dir / f"image_{i+1:02d}.png"
        print(f"  {i+1}/{args.count} ... ", end="", flush=True)
        try:
            generate_one(client, model, args.theme, i, path, size)
            print(path.name)
        except Exception as e:
            print(f"ошибка: {e}")
    print(f"Готово. Папка: {out_dir}")


if __name__ == "__main__":
    main()
