import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

CAMERA = "/dev/video0"
READY = 1.2
STEPS = [
    ("calm", 5, "Спокойное лицо, смотри в камеру"),
    ("brows_up", 5, "Подними брови высоко, опусти. Ещё раз. И ещё"),
    ("brows_down", 5, "Нахмурься сильно, отпусти. Ещё раз"),
    ("brow_left", 4, "Подними только ЛЕВУЮ бровь (как получится)"),
    ("brow_right", 4, "Подними только ПРАВУЮ бровь"),
    ("wink_left", 5, "Подмигни ЛЕВЫМ глазом три раза"),
    ("wink_right", 5, "Подмигни ПРАВЫМ глазом три раза"),
    ("blink", 4, "Поморгай обоими глазами"),
    ("eyes_shut", 4, "Закрой глаза и подержи. Потом зажмурься сильно"),
    ("eyes_wide", 4, "Вытаращи глаза"),
    ("gaze", 8, "Голова неподвижно. Глазами: влево, вправо, вверх, вниз, по кругу"),
    ("smile_closed", 4, "Улыбнись с закрытым ртом"),
    ("smile_teeth", 4, "Улыбнись широко, с зубами"),
    ("laugh", 5, "Засмейся"),
    ("smirk", 5, "Ухмыльнись только влево, потом только вправо"),
    ("sad", 4, "Уголки рта вниз, грустное лицо"),
    ("disgust", 4, "Сморщи нос, как от вонючего"),
    ("anger", 4, "Оскалься, как будто рычишь"),
    ("surprise", 4, "Удивись, рот открыт"),
    ("vowels", 9, "Медленно: А - О - У - Э - И - Ы"),
    ("closures", 8, "Чётко: ПА-ПА-ПА, БА-БА, МА-МА, ФА-ФА, ВА-ВА"),
    ("lips", 7, "Губы трубочкой, поцелуй. Потом втяни губы внутрь"),
    ("cheeks", 5, "Надуй щёки. Обе, потом левую, потом правую"),
    ("tongue", 5, "Покажи язык. Влево, вправо"),
    ("jaw", 6, "Челюсть: влево, вправо, вперёд, широко открой рот"),
    ("text", 16, "Прочитай вслух: «Съешь ещё этих мягких французских булок, да выпей чаю. Шла Саша по шоссе и сосала сушку. Мама мыла раму, а папа варил борщ»"),
    ("talk", 15, "Расскажи что угодно, живо, с эмоциями и руками"),
    ("head", 10, "Голова: влево до упора, вправо, вверх, вниз, наклон к плечам"),
    ("lean", 7, "Наклонись к камере, назад, влево, вправо"),
    ("palms", 6, "Обе ладони к камере, пальцы врозь. Потом тыльной стороной"),
    ("fists", 5, "Сожми кулаки, разожми. Три раза"),
    ("count", 10, "На каждой руке считай пальцами от 1 до 5"),
    ("signs", 10, "Знаки: V, класс, OK, коза, указательный в камеру"),
    ("near_face", 9, "Потрогай нос, щёку, подбородок. Поправь волосы"),
    ("hands_fast", 7, "Помаши руками, похлопай, скрести пальцы в замок"),
    ("turn", 14, "Повернись на стуле ПОЛНЫЙ круг, медленно. Потом обратно"),
    ("calm_end", 4, "Спокойное лицо. Почти всё"),
]


def big(top, text, share):
    width, height = shutil.get_terminal_size()
    bar = int((width - 8) * share)
    lines = [f"\033[2m{top}\033[0m", "", f"\033[1;93m{text}\033[0m", "", "    " + "\033[93m" + "█" * bar + "\033[0m\033[2m" + "░" * (width - 8 - bar) + "\033[0m"]
    print("\033[2J\033[H" + "\n" * (height // 4) + "\n".join("    " + line if i < 4 else line for i, line in enumerate(lines)), flush=True)


def main(target):
    target = Path(target)
    if subprocess.run(["fuser", "-s", CAMERA], stderr=subprocess.DEVNULL).returncode == 0:
        sys.exit("Камера занята. Закрой маску (или программу с видео) и запусти ещё раз.")
    total = sum(READY + seconds for _, seconds, _ in STEPS)
    print(f"\n  Запись лица и рук, {total / 60:.0f} мин. Пишется видео и звук с микрофона, только на этот ноутбук:\n  {target}.mkv\n")
    print("  Сядь так, чтобы было видно голову, плечи и руки. Свет лучше спереди. Прервать: Ctrl+C\n")
    input("  Enter, чтобы начать ")
    log = open(f"{target}.log", "w")
    film = subprocess.Popen(["ffmpeg", "-hide_banner", "-f", "v4l2", "-input_format", "mjpeg", "-video_size", "1280x720", "-framerate", "30", "-thread_queue_size", "512", "-i", CAMERA,
                             "-f", "pulse", "-thread_queue_size", "512", "-i", "default", "-c:v", "copy", "-c:a", "flac", "-y", f"{target}.mkv"], stdin=subprocess.PIPE, stdout=log, stderr=log)
    while film.poll() is None and "frame=" not in Path(log.name).read_text(errors="ignore"):
        time.sleep(0.05)
    if film.poll() is not None:
        sys.exit(f"Камера не открылась, подробности в {log.name}")
    began, marks = time.monotonic(), []
    try:
        for number, (name, seconds, text) in enumerate(STEPS):
            top = f"{number + 1} / {len(STEPS)}"
            big(top + "   приготовься", text, 0)
            time.sleep(READY)
            start = time.monotonic()
            while (gone := time.monotonic() - start) < seconds:
                big(top, text, gone / seconds)
                time.sleep(0.1)
            marks.append({"name": name, "from": round(start - began, 3), "to": round(time.monotonic() - began, 3)})
    except KeyboardInterrupt:
        print("\n  Прервано, записанное сохранено")
    film.communicate(b"q", timeout=20)
    Path(f"{target}.json").write_text(json.dumps(marks))
    print(f"\n\n  Готово, спасибо! {target}.mkv, {Path(f'{target}.mkv').stat().st_size / 1e6:.0f} МБ\n")


if __name__ == "__main__":
    main(sys.argv[1])
