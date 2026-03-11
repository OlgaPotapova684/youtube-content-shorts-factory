#!/usr/bin/env python3
"""
Сборка одного Short из YAML-описания.
Использование: python scripts/build_short.py config/shorts/fact_01.yaml
Результат в output/
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import yaml
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# Размер для YouTube Shorts (вертикальное видео)
# Для старого Mac: SHORT_LIGHT=1 или в YAML "light: true" — 720×1280 (быстрее, меньше памяти)
FPS = 30


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def hex_to_rgb(hex_color: str) -> tuple:
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def _draw_text_with_outline(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: str = "white",
    outline_color: tuple[int, ...] = (0, 0, 0),
    outline_width: int = 3,
):
    """Рисует текст с контуром — лучше читается и «цепляет» глаз."""
    x, y = xy
    for dx in range(-outline_width, outline_width + 1):
        for dy in range(-outline_width, outline_width + 1):
            if dx != 0 or dy != 0:
                draw.text((x + dx, y + dy), text, font=font, fill=outline_color)
    draw.text((x, y), text, font=font, fill=fill)


def _wrap_line(
    draw: ImageDraw.ImageDraw,
    line: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    """Переносит длинную строку в несколько строк по ширине (вертикальный формат)."""
    line = line.strip()
    if not line:
        return []
    words = line.split()
    if not words:
        return [line]
    lines = []
    current = []
    for word in words:
        candidate = " ".join(current + [word])
        bbox = draw.textbbox((0, 0), candidate, font=font)
        w = bbox[2] - bbox[0]
        if w <= max_width:
            current.append(word)
        else:
            if current:
                lines.append(" ".join(current))
            # одно длинное слово — режем по символам
            bbox_one = draw.textbbox((0, 0), word, font=font)
            if bbox_one[2] - bbox_one[0] > max_width:
                s = ""
                for c in word:
                    b = draw.textbbox((0, 0), s + c, font=font)
                    if b[2] - b[0] > max_width and s:
                        lines.append(s)
                        s = c
                    else:
                        s += c
                current = [s] if s else []
            else:
                current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def _get_font(size: int, font_path: str | None = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Шрифт с поддержкой кириллицы (на Mac — Arial)."""
    if font_path and os.path.exists(font_path):
        return ImageFont.truetype(font_path, size)
    # Системные шрифты с кириллицей на macOS
    for path in (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _draw_gradient_background(
    img: Image.Image, color_top: tuple[int, int, int], color_bottom: tuple[int, int, int]
) -> None:
    """Вертикальный градиент — выглядит живее, чем плоский фон."""
    draw = ImageDraw.Draw(img)
    w, h = img.size
    for py in range(h):
        t = py / h
        r = int(color_top[0] + (color_bottom[0] - color_top[0]) * t)
        g = int(color_top[1] + (color_bottom[1] - color_top[1]) * t)
        b = int(color_top[2] + (color_bottom[2] - color_top[2]) * t)
        draw.line([(0, py), (w, py)], fill=(r, g, b))


# Высота размещения текста: ключ → доля по вертикали (0 = верх, 0.5 = центр, 1 = низ)
TEXT_VERTICAL = {
    "top": 0.06,
    "upper_3": 0.18,
    "upper_2": 0.30,
    "upper_1": 0.42,
    "center": 0.5,
    "lower_1": 0.58,
    "lower_2": 0.70,
    "lower_3": 0.82,
    "bottom": 0.95,
}


def draw_scene(
    text: str,
    background: str,
    output_path: str,
    font_path: str | None = None,
    width: int = 1080,
    height: int = 1920,
    background_bottom: str | None = None,
    text_outline: bool = True,
    background_image_path: str | None = None,
    text_vertical: str | float = "center",
):
    """Рисует один кадр. text_vertical — ключ из TEXT_VERTICAL или число 0–1 (высота центра текста)."""
    if background_image_path and os.path.exists(background_image_path):
        img = Image.open(background_image_path).convert("RGB")
        img = img.resize((width, height), Image.Resampling.LANCZOS)
    else:
        color_top = hex_to_rgb(background)
        color_bottom = hex_to_rgb(background_bottom) if background_bottom else color_top
        img = Image.new("RGB", (width, height), color_top)
        if background_bottom:
            _draw_gradient_background(img, color_top, color_bottom)
    draw = ImageDraw.Draw(img)

    raw_lines = (text or "").strip().split("\n")
    if not raw_lines or not any(ln.strip() for ln in raw_lines):
        img.save(output_path, "PNG")
        return

    font_size = 72 if width >= 1080 else 48
    font = _get_font(font_size, font_path)
    line_height = 100 if width >= 1080 else 64
    max_text_width = int(width * 0.88)  # вертикальный формат — оставляем поля по бокам

    # Разбиваем по предложениям: после . ! ? и пробела — новая строка
    lines = []
    for ln in raw_lines:
        for sentence in re.split(r"(?<=[.!?])\s+", ln.strip()):
            sentence = sentence.strip()
            if sentence:
                lines.extend(_wrap_line(draw, sentence, font, max_text_width))

    total_h = len(lines) * line_height
    ratio = TEXT_VERTICAL.get(text_vertical, text_vertical) if isinstance(text_vertical, str) else float(text_vertical)
    ratio = max(0, min(1, ratio))
    y_center = height * ratio
    y = int(y_center - total_h / 2)
    margin = 20
    y = max(margin, min(height - total_h - margin, y))
    outline = (0, 0, 0) if text_outline else None
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        x = (width - tw) // 2
        if text_outline:
            _draw_text_with_outline(draw, (x, y), line, font, fill="white", outline_color=outline, outline_width=3)
        else:
            draw.text((x, y), line, fill="white", font=font)
        y += line_height

    img.save(output_path, "PNG")


def build_short(config_path: str, output_dir: str = "output", project_root: str | None = None) -> str:
    config = load_config(config_path)
    scenes = config.get("scenes", [])
    fps = config.get("fps", FPS)
    # Лёгкий режим для старого Mac: меньше разрешение, быстрее и меньше памяти
    light = config.get("light") or os.environ.get("SHORT_LIGHT", "").strip() in ("1", "true", "yes")
    width, height = (720, 1280) if light else (1080, 1920)

    # Корень проекта: config_path обычно .../config/shorts/foo.yaml → три уровня вверх
    cfg_path = Path(config_path).resolve()
    if project_root:
        root = Path(project_root)
    else:
        p = cfg_path.parent
        root = p.parent.parent if p.name == "shorts" else p.parent  # config/shorts -> 2 уровня вверх

    Path(output_dir).mkdir(parents=True, exist_ok=True)
    title = config.get("title", "short").replace(" ", "_")[:50]
    out_name = f"{title}.mp4"
    out_path = os.path.join(output_dir, out_name)

    with tempfile.TemporaryDirectory() as tmp:
        list_file = os.path.join(tmp, "list.txt")
        with open(list_file, "w") as f:
            viral = config.get("viral", True)
            text_vertical = config.get("text_vertical", "center")
            for i, scene in enumerate(scenes):
                frame_path = os.path.join(tmp, f"scene_{i:03d}.png")
                bg_img = scene.get("image")
                bg_path = str(root / bg_img) if bg_img else None
                draw_scene(
                    scene["text"],
                    scene.get("background", "#1a1a2e"),
                    frame_path,
                    width=width,
                    height=height,
                    background_bottom=scene.get("background_bottom"),
                    text_outline=viral,
                    background_image_path=bg_path,
                    text_vertical=scene.get("text_vertical", text_vertical),
                )
                duration = scene.get("duration_sec", 2)
                # FFmpeg concat: file path + duration
                f.write(f"file '{frame_path}'\nduration {duration}\n")
            # Повтор последнего кадра для concat demuxer
            f.write(f"file '{os.path.join(tmp, f'scene_{len(scenes)-1:03d}.png')}'\n")

        raw_path = os.path.join(tmp, "raw.mp4")
        transition = config.get("transition")  # "fade" или пусто
        transition_dur = float(config.get("transition_duration", 0.5))

        if transition == "fade" and transition_dur > 0:
            # Каждый кадр — отдельный ролик с fade in/out, потом concat
            clip_list = os.path.join(tmp, "clips.txt")
            with open(clip_list, "w") as cf:
                for i, scene in enumerate(scenes):
                    dur = scene.get("duration_sec", 2)
                    frame_path = os.path.join(tmp, f"scene_{i:03d}.png")
                    clip_path = os.path.join(tmp, f"clip_{i:03d}.mp4")
                    fd_in = min(transition_dur, dur * 0.4)
                    fd_out = min(transition_dur, dur * 0.4)
                    st_out = max(0, dur - fd_out)
                    vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fade=t=in:st=0:d={fd_in},fade=t=out:st={st_out}:d={fd_out}"
                    subprocess.run([
                        "ffmpeg", "-y", "-loop", "1", "-i", frame_path, "-t", str(dur),
                        "-vf", vf, "-r", str(fps), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        clip_path,
                    ], check=True, capture_output=True)
                    cf.write(f"file '{clip_path}'\n")
            subprocess.run([
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", clip_list,
                "-c", "copy", raw_path,
            ], check=True, capture_output=True)
        else:
            cmd = [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", list_file,
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
                "-r", str(fps),
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                raw_path,
            ]
            subprocess.run(cmd, check=True, capture_output=True)

        # Опционально: лёгкий зум для «вирусного» вида (небольшая нагрузка на старый Mac)
        if config.get("motion") == "zoom":
            cmd_zoom = [
                "ffmpeg", "-y", "-i", raw_path,
                "-vf", f"zoompan=z='min(1.08,1+0.04*on)':d=1:s={width}x{height}:fps={fps}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                out_path,
            ]
            subprocess.run(cmd_zoom, check=True, capture_output=True)
        else:
            shutil.move(raw_path, out_path)

        # Опционально: наложить фоновую музыку (путь в YAML: music: "assets/music/трек.mp3")
        music_rel = config.get("music")
        if music_rel:
            music_path = root / music_rel
            if music_path.exists():
                with_music = os.path.join(tmp, "with_music.mp4")
                cmd_music = [
                    "ffmpeg", "-y", "-i", out_path, "-stream_loop", "-1", "-i", str(music_path),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
                    "-shortest", "-af", "volume=0.25",
                    with_music,
                ]
                subprocess.run(cmd_music, check=True, capture_output=True)
                shutil.copy(with_music, out_path)
            # если файл не найден — собираем без музыки, не падаем

    return os.path.abspath(out_path)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Использование: python scripts/build_short.py <path_to.yaml>")
        sys.exit(1)
    config_path = sys.argv[1]
    result = build_short(config_path)
    print("Готово:", result)
