"""
Веб-интерфейс: описание, загрузка видео/картинок/музыки, ИИ-тексты, переходы, список проектов.
Запуск: python app.py  →  http://127.0.0.1:5000
"""
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

from flask import Flask, request, render_template_string, jsonify, send_file

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100 MB
ALLOWED_IMAGE = {"image/png", "image/jpeg", "image/jpg", "image/webp"}
ALLOWED_AUDIO = {"audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav"}


HTML = """
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Short — сборка ролика</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: system-ui, sans-serif; max-width: 620px; margin: 2rem auto; padding: 0 1rem; }
    h1 { font-size: 1.5rem; }
    h2 { font-size: 1.1rem; margin-top: 2rem; }
    label { display: block; margin-top: 1rem; font-weight: 600; }
    input, textarea, select { width: 100%; padding: 0.5rem; margin-top: 0.25rem; }
    textarea { min-height: 60px; resize: vertical; }
    button { margin-top: 0.5rem; padding: 0.5rem 1rem; background: #2563eb; color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 0.95rem; }
    button:hover { background: #1d4ed8; }
    button.secondary { background: #6b7280; }
    button.secondary:hover { background: #4b5563; }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    .hint { font-size: 0.85rem; color: #666; margin-top: 0.25rem; }
    .error { color: #b91c1c; margin-top: 0.5rem; }
    .success { color: #15803d; margin-top: 0.5rem; }
    #result { margin-top: 1rem; padding: 1rem; background: #f3f4f6; border-radius: 8px; }
    #result a { color: #2563eb; }
    .file-list { margin: 0.25rem 0; padding: 0.5rem; background: #f9fafb; border-radius: 6px; }
    .file-list span { margin-right: 0.5rem; }
    .file-list button { margin: 0 0.25rem; padding: 0.2rem 0.5rem; font-size: 0.85rem; }
    .image-row { margin-bottom: 0.6rem; padding-bottom: 0.6rem; border-bottom: 1px solid #e5e7eb; }
    .image-row:last-child { margin-bottom: 0; padding-bottom: 0; border-bottom: none; }
    .image-row .row-head { display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.35rem; flex-wrap: wrap; }
    .image-row .row-head span { flex: 1; min-width: 0; font-size: 0.9rem; }
    .image-row .image-text { width: 100%; padding: 0.4rem 0.5rem; font-size: 0.9rem; margin-top: 0.25rem; }
    .projects-wrap { margin-bottom: 1rem; }
    .projects-wrap summary { cursor: pointer; padding: 0.5rem 0; font-weight: 600; color: #374151; list-style: none; display: flex; align-items: center; gap: 0.35rem; }
    .projects-wrap summary::-webkit-details-marker { display: none; }
    .projects-wrap summary::before { content: '▶'; font-size: 0.7rem; transition: transform 0.2s; }
    .projects-wrap[open] summary::before { transform: rotate(90deg); }
    .projects { list-style: none; padding: 0.5rem 0 0 0; margin: 0; max-height: 280px; overflow-y: auto; }
    .projects li { padding: 0.4rem 0; border-bottom: 1px solid #e5e7eb; display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; font-size: 0.9rem; }
    .projects li a { white-space: nowrap; }
    .text-slots { margin-top: 0.5rem; }
    .text-slots label { font-weight: 500; font-size: 0.9rem; }
  </style>
</head>
<body>
  <h1>Сборка Short</h1>

  <details class="projects-wrap" id="projectsWrap">
    <summary>Уже созданные ролики</summary>
    <ul id="projects" class="projects">Загрузка…</ul>
  </details>

  <h2>Новый ролик</h2>
  <form id="form" enctype="multipart/form-data">
    <label for="description">Тема / название ролика</label>
    <input type="text" id="description" name="description" placeholder="Например: Утро понедельника" required>
    <span class="hint">Используется для имени файла и для ИИ-генерации текстов.</span>

    <label>Готовое видео</label>
    <div class="file-list" id="videoList">Не выбрано</div>
    <input type="file" id="videoInput" accept="video/*" style="display:none">
    <button type="button" class="secondary" id="addVideo">+ Добавить видео</button>
    <button type="button" class="secondary" id="clearVideo" style="display:none">Удалить</button>

    <label>Изображения (порядок = порядок кадров)</label>
    <div class="file-list" id="imagesList">Не выбрано</div>
    <input type="file" id="imagesInput" accept="image/*" multiple style="display:none">
    <button type="button" class="secondary" id="addImages">+ Добавить изображения</button>
    <span class="hint">Под каждым изображением — поле для текста к кадру (вручную или сгенерируй ИИ ниже).</span>

    <label>Музыка</label>
    <div class="file-list" id="musicList">Не выбрано</div>
    <input type="file" id="musicInput" accept="audio/*" style="display:none">
    <button type="button" class="secondary" id="addMusic">+ Добавить музыку</button>
    <button type="button" class="secondary" id="clearMusic" style="display:none">Удалить</button>

    <label for="duration">Длительность кадра, сек</label>
    <input type="number" id="duration" name="duration" value="2.5" min="1" max="10" step="0.5">

    <label for="transition">Переход между кадрами</label>
    <select id="transition" name="transition">
      <option value="">Без перехода</option>
      <option value="fade">Плавное появление (fade)</option>
    </select>

    <label for="textVertical">Высота размещения текста</label>
    <select id="textVertical" name="textVertical">
      <option value="top">Вверху</option>
      <option value="upper_3">Верхняя треть</option>
      <option value="upper_2">Выше центра</option>
      <option value="upper_1">Чуть выше центра</option>
      <option value="center" selected>По центру</option>
      <option value="lower_1">Чуть ниже центра</option>
      <option value="lower_2">Ниже центра</option>
      <option value="lower_3">Нижняя треть</option>
      <option value="bottom">Внизу</option>
    </select>

    <label>Тексты по теме (ИИ)</label>
    <button type="button" class="secondary" id="genTexts">Сгенерировать тексты по теме (ИИ)</button>
    <span class="hint">Подставит тексты в поля над каждым изображением; можно править вручную.</span>

    <button type="submit" id="btn">Собрать видео</button>
  </form>

  <div id="result"></div>

  <script>
    let state = { video: null, images: [], music: null };

    const $ = id => document.getElementById(id);
    const videoInput = $('videoInput');
    const imagesInput = $('imagesInput');
    const musicInput = $('musicInput');

    $('addVideo').onclick = () => videoInput.click();
    videoInput.onchange = () => {
      if (videoInput.files[0]) { state.video = videoInput.files[0]; renderFiles(); }
      videoInput.value = '';
    };
    $('clearVideo').onclick = () => { state.video = null; renderFiles(); };

    $('addImages').onclick = () => imagesInput.click();
    imagesInput.onchange = () => {
      if (imagesInput.files.length) {
        state.images = state.images.concat(Array.from(imagesInput.files));
        renderFiles();
      }
      imagesInput.value = '';
    };

    $('addMusic').onclick = () => musicInput.click();
    musicInput.onchange = () => {
      if (musicInput.files[0]) { state.music = musicInput.files[0]; renderFiles(); }
      musicInput.value = '';
    };
    $('clearMusic').onclick = () => { state.music = null; renderFiles(); };

    let sceneTexts = [];

    function renderFiles() {
      $('videoList').textContent = state.video ? state.video.name : 'Не выбрано';
      $('clearVideo').style.display = state.video ? 'inline-block' : 'none';
      if (state.images.length) {
        while (sceneTexts.length < state.images.length) sceneTexts.push('');
        $('imagesList').innerHTML = state.images.map((f, i) =>
          '<div class="image-row">' +
            '<div class="row-head"><span>' + escapeHtml(f.name) + '</span><button type="button" class="secondary" data-remove="' + i + '">×</button></div>' +
            '<input type="text" class="image-text" data-idx="' + i + '" placeholder="Текст к кадру (вручную)" value="' + escapeHtml(sceneTexts[i] || '') + '">' +
          '</div>'
        ).join('');
        $('imagesList').querySelectorAll('[data-remove]').forEach(btn => {
          const i = +btn.dataset.remove;
          btn.onclick = () => { state.images.splice(i, 1); sceneTexts.splice(i, 1); renderFiles(); };
        });
        $('imagesList').querySelectorAll('.image-text').forEach(inp => {
          inp.oninput = inp.onchange = () => { sceneTexts[+inp.dataset.idx] = inp.value; };
        });
      } else {
        $('imagesList').innerHTML = 'Не выбрано';
      }
      $('musicList').textContent = state.music ? state.music.name : 'Не выбрано';
      $('clearMusic').style.display = state.music ? 'inline-block' : 'none';
    }
    function escapeHtml(s) { return (s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;'); }

    $('genTexts').onclick = async () => {
      const theme = $('description').value.trim();
      const count = state.images.length || 5;
      if (!theme) { $('result').innerHTML = '<p class="error">Введи тему.</p>'; return; }
      $('genTexts').disabled = true;
      $('result').innerHTML = '<p>Генерация текстов…</p>';
      try {
        const r = await fetch('/generate_texts', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ theme, count })
        });
        const data = await r.json();
        if (data.error) { $('result').innerHTML = '<p class="error">' + data.error + '</p>'; }
        else {
          sceneTexts = data.texts || [];
          renderFiles();
          $('result').innerHTML = '<p class="success">Тексты подставлены в поля над каждым изображением. Можно править вручную.</p>';
        }
      } catch (e) { $('result').innerHTML = '<p class="error">' + e.message + '</p>'; }
      $('genTexts').disabled = false;
    };

    $('form').onsubmit = async (e) => {
      e.preventDefault();
      if (!state.video && !state.images.length) {
        $('result').innerHTML = '<p class="error">Загрузи видео или хотя бы одно изображение.</p>';
        return;
      }
      $('result').innerHTML = '';
      $('btn').disabled = true;

      const fd = new FormData();
      fd.append('description', $('description').value.trim());
      fd.append('duration', $('duration').value);
      fd.append('transition', $('transition').value);
      fd.append('text_vertical', $('textVertical').value);
      if (state.video) fd.append('video', state.video);
      state.images.forEach(f => fd.append('images', f));
      if (state.music) fd.append('music', state.music);
      sceneTexts.forEach((t, i) => fd.append('text_' + i, t));

      try {
        const r = await fetch('/build', { method: 'POST', body: fd });
        const data = await r.json();
        if (data.error) {
          $('result').innerHTML = '<p class="error">' + (data.error || 'Ошибка') + '</p>';
        } else {
          $('result').innerHTML = '<p class="success">Готово.</p><p><a href="' + data.download + '" download>Скачать видео</a></p>';
          loadProjects();
        }
      } catch (err) {
        $('result').innerHTML = '<p class="error">' + err.message + '</p>';
      }
      $('btn').disabled = false;
    };

    async function loadProjects() {
      try {
        const r = await fetch('/projects');
        const data = await r.json();
        const ul = $('projects');
        if (data.files && data.files.length) {
          ul.innerHTML = data.files.map(f => '<li><span>' + f.name + '</span> <a href="/download/' + encodeURIComponent(f.name) + '" download>' + f.name + '</a></li>').join('');
        } else {
          ul.innerHTML = '<li>Пока нет созданных роликов.</li>';
        }
      } catch (_) {
        $('projects').innerHTML = '<li>Не удалось загрузить список.</li>';
      }
    }
    loadProjects();
  </script>
</body>
</html>
"""


def sanitize_title(s: str) -> str:
    return re.sub(r"[^\w\s-]", "", s)[:50].strip().replace(" ", "_") or "short"


@app.route("/")
def index():
    r = render_template_string(HTML)
    # Отдаём без кэша, чтобы после перезапуска сервера форма обновлялась
    from flask import make_response
    resp = make_response(r)
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return resp


@app.route("/projects")
def projects():
    """Список готовых роликов (output/*.mp4)."""
    output_dir = PROJECT_ROOT / "output"
    if not output_dir.exists():
        return jsonify({"files": []})
    files = []
    for f in sorted(output_dir.iterdir(), key=lambda x: -x.stat().st_mtime):
        if f.suffix.lower() == ".mp4" and f.is_file():
            stat = f.stat()
            files.append({"name": f.name, "size": stat.st_size, "mtime": stat.st_mtime})
    return jsonify({"files": files})


@app.route("/generate_texts", methods=["POST"])
def generate_texts():
    """ИИ-генерация коротких текстов для кадров по теме."""
    try:
        data = request.get_json() or {}
        theme = (data.get("theme") or "").strip()
        count = int(data.get("count") or 5)
        count = max(1, min(15, count))
    except Exception:
        return jsonify({"error": "Некорректный запрос"}), 400
    if not theme:
        return jsonify({"error": "Укажи тему"}), 400
    try:
        from api_config_loader import get_api_key, load_api_config
        cfg = load_api_config()
        key = get_api_key(cfg)
        if not key:
            return jsonify({"error": "Задай OPENAI_API_KEY в .env"}), 500
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url=cfg.get("api_base_url"))
        resp = client.chat.completions.create(
            model=cfg.get("chat_model", "gpt-4o-mini"),
            messages=[
                {"role": "system", "content": "Ты помогаешь писать короткие тексты для вертикального Short (1–2 фразы на кадр, по-русски). Ответь ТОЛЬКО валидным JSON: {\"texts\": [\"текст кадра 1\", \"текст кадра 2\", ...]}. Без markdown, без пояснений."},
                {"role": "user", "content": f"Тема: {theme}. Нужно ровно {count} коротких текстов для {count} кадров. Каждый текст — 1–2 фразы, цепляющие, для соцсетей."},
            ],
            temperature=0.7,
        )
        text = (resp.choices[0].message.content or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```\w*\n?", "", text)
            text = re.sub(r"\n?```\s*$", "", text)
        out = json.loads(text)
        texts = out.get("texts") or []
        return jsonify({"texts": texts[:count]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _add_music_to_video(video_path: Path, music_path: Path, out_path: Path) -> bool:
    """Наложить музыку на видео (зациклить под длину видео, громкость 0.25)."""
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path), "-stream_loop", "-1", "-i", str(music_path),
        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
        "-shortest", "-af", "volume=0.25",
        str(out_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return r.returncode == 0


@app.route("/build", methods=["POST"])
def build():
    description = (request.form.get("description") or "").strip()
    if not description:
        return jsonify({"error": "Укажи описание / название ролика"}), 400

    duration = float(request.form.get("duration") or 2.5)
    duration = max(1, min(10, duration))
    transition = (request.form.get("transition") or "").strip()
    text_vertical = (request.form.get("text_vertical") or "center").strip()

    video_file = request.files.get("video")
    images = request.files.getlist("images")
    images = [f for f in images if f.filename and (f.content_type in ALLOWED_IMAGE or f.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")))]
    music_file = request.files.get("music")

    has_video = video_file and video_file.filename
    has_images = bool(images)
    if not has_video and not has_images:
        return jsonify({"error": "Загрузи готовое видео или хотя бы одно изображение"}), 400

    session_id = str(uuid.uuid4())[:8]
    upload_dir = PROJECT_ROOT / "output" / "uploads" / session_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    title = sanitize_title(description)
    out_name = f"{title}.mp4"
    out_path = PROJECT_ROOT / "output" / out_name

    try:
        if has_video:
            # Вариант: готовое видео + опционально музыка
            ext = Path(video_file.filename).suffix or ".mp4"
            if ext.lower() not in (".mp4", ".mov", ".avi", ".mkv", ".webm"):
                ext = ".mp4"
            video_path = upload_dir / f"video{ext}"
            video_file.save(str(video_path))
            music_path = None
            if music_file and music_file.filename:
                mext = Path(music_file.filename).suffix or ".mp3"
                music_path = upload_dir / f"music{mext}"
                music_file.save(str(music_path))
            if music_path and music_path.exists():
                if not _add_music_to_video(video_path, music_path, out_path):
                    return jsonify({"error": "Не удалось наложить музыку (проверь ffmpeg)"}), 500
            else:
                import shutil
                shutil.copy(video_path, out_path)
            return jsonify({"video": out_name, "download": f"/download/{out_name}"})

        # Вариант: сборка из картинок
        images_dir = upload_dir / "images"
        images_dir.mkdir(exist_ok=True)
        for i, f in enumerate(images):
            ext = Path(f.filename).suffix or ".png"
            if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                ext = ".png"
            path = images_dir / f"scene_{i:03d}{ext}"
            f.save(str(path))

        music_path = None
        if music_file and music_file.filename:
            ext = Path(music_file.filename).suffix or ".mp3"
            music_path = upload_dir / f"music{ext}"
            music_file.save(str(music_path))

        texts = []
        for i in range(len(images)):
            t = (request.form.get(f"text_{i}") or "").strip()
            texts.append(t)

        scenes = []
        for i in range(len(images)):
            ext = Path(images[i].filename).suffix or ".png"
            if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                ext = ".png"
            rel_image = f"output/uploads/{session_id}/images/scene_{i:03d}{ext}"
            scenes.append({
                "text": texts[i] if i < len(texts) else "",
                "duration_sec": duration,
                "background": "#1a1a2e",
                "image": rel_image,
            })

        config = {
            "title": title,
            "aspect": "9:16",
            "fps": 30,
            "light": True,
            "viral": bool(any(texts)),
            "text_vertical": text_vertical if text_vertical else "center",
            "scenes": scenes,
        }
        if transition == "fade":
            config["transition"] = "fade"
            config["transition_duration"] = 0.5
        if music_path and music_path.exists():
            config["music"] = str(Path(f"output/uploads/{session_id}/music{music_path.suffix}"))

        import yaml
        yaml_path = PROJECT_ROOT / "config" / "shorts" / f"upload_{session_id}.yaml"
        with open(yaml_path, "w", encoding="utf-8") as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

        proc = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "scripts" / "build_short.py"), str(yaml_path)],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=300,
        )
        if proc.returncode != 0:
            return jsonify({"error": proc.stderr or proc.stdout or "Ошибка сборки"}), 500

        if not out_path.exists():
            return jsonify({"error": "Видео не создано"}), 500

        return jsonify({"video": out_name, "download": f"/download/{out_name}"})
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Сборка заняла слишком много времени"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/download/<path:filename>")
def download(filename):
    if ".." in filename or filename.startswith("/"):
        return "Not found", 404
    path = (PROJECT_ROOT / "output" / filename).resolve()
    output_dir = (PROJECT_ROOT / "output").resolve()
    if not path.exists() or not str(path).startswith(str(output_dir)):
        return "Not found", 404
    return send_file(path, as_attachment=True, download_name=Path(filename).name)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
