"""
MONSTER HUNTER - Εκκινητής με αυτόματη αναβάθμιση
==================================================
Αυτό το αρχείο μπαίνει στο APK και ΔΕΝ χρειάζεται να αλλάζει.

Κάθε φορά που ανοίγει η εφαρμογή:
  1. κοιτάει στο GitHub αν το game.py έχει μεγαλύτερο GAME_VERSION
  2. αν ναι, το κατεβάζει, ελέγχει ότι είναι σωστό και το αποθηκεύει στο τάμπλετ
  3. ξεκινάει την πιο καινούργια έκδοση του παιχνιδιού

Χωρίς ίντερνετ παίζει κανονικά την τελευταία έκδοση που έχει.
Αν μια νέα έκδοση έχει λάθος και δεν ξεκινάει, γυρίζει μόνο του στην προηγούμενη.
"""

import importlib.util
import os
import re
import ssl
import sys
import time
import traceback
import urllib.request

import pygame

GAME_URL = "https://raw.githubusercontent.com/alexTsapi/MonsterHunter/main/game.py"

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("ANDROID_PRIVATE", APP_DIR)
BUNDLED = os.path.join(APP_DIR, "game.py")                 # η έκδοση που ήρθε μέσα στο APK
CACHED = os.path.join(DATA_DIR, "game_latest.py")          # η τελευταία που κατέβηκε
PREVIOUS = os.path.join(DATA_DIR, "game_previous.py")      # η προηγούμενη (για ασφάλεια)
BAD_FILE = os.path.join(DATA_DIR, "game_bad_version.txt")  # έκδοση που δεν ξεκίνησε σωστά
ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ
VER_RE = re.compile(rb"GAME_VERSION\s*=\s*(\d+)")
W, H = 1120, 700


def version_of_bytes(data):
    m = VER_RE.search(data[:20000])
    return int(m.group(1)) if m else 0


def version_of_file(path):
    try:
        with open(path, "rb") as f:
            return version_of_bytes(f.read(20000))
    except OSError:
        return 0


def bad_version():
    try:
        with open(BAD_FILE) as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def fetch(byte_range=None, timeout=8):
    req = urllib.request.Request(f"{GAME_URL}?t={int(time.time())}", headers={"User-Agent": "MonsterHunter"})
    if byte_range:
        req.add_header("Range", byte_range)
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as r:
        return r.read()


class Splash:
    def __init__(self):
        pygame.init()
        flags = pygame.SCALED | (pygame.FULLSCREEN if ANDROID else 0)
        try:
            self.screen = pygame.display.set_mode((W, H), flags)
        except Exception:
            self.screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("Monster Hunter")
        fpath = os.path.join(APP_DIR, "font.ttf")
        mk = (lambda s: pygame.font.Font(fpath, s)) if os.path.exists(fpath) else (lambda s: pygame.font.SysFont(None, s))
        self.big, self.small = mk(64), mk(30)

    def show(self, text, color=(255, 255, 255)):
        s = self.screen
        s.fill((34, 46, 92))
        t = self.big.render("MONSTER HUNTER", True, (255, 205, 40))
        s.blit(t, (W // 2 - t.get_width() // 2, 220))
        m = self.small.render(text, True, color)
        s.blit(m, (W // 2 - m.get_width() // 2, 360))
        pygame.display.flip()
        pygame.event.pump()


def check_update(splash):
    local = max(version_of_file(CACHED), version_of_file(BUNDLED))
    splash.show("Ψάχνω για νέες πίστες και τέρατα...")
    try:
        remote = version_of_bytes(fetch("bytes=0-16383", timeout=6))
    except Exception as e:
        print("Χωρίς σύνδεση / δεν βρέθηκε έκδοση:", e)
        return
    if remote <= local or remote == bad_version():
        return
    splash.show(f"Νέα έκδοση {remote}! Κατεβαίνει...", (150, 230, 255))
    try:
        data = fetch(timeout=40)
        if version_of_bytes(data) < remote or b"def main(" not in data:
            raise ValueError("ελλιπές αρχείο")
        compile(data, "game.py", "exec")          # δεν δεχόμαστε αρχείο με λάθη
        tmp = CACHED + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        if os.path.exists(CACHED) and version_of_file(CACHED) != bad_version():
            os.replace(CACHED, PREVIOUS)
        os.replace(tmp, CACHED)
        splash.show(f"Έτοιμο! Έκδοση {remote}", (140, 255, 160))
        time.sleep(1.0)
    except Exception as e:
        print("Η αναβάθμιση απέτυχε:", e)
        splash.show("Η αναβάθμιση δεν πέτυχε, παίζουμε την προηγούμενη.", (255, 200, 120))
        time.sleep(1.5)


def run_game(path):
    os.environ["MH_ASSETS"] = APP_DIR            # εκεί είναι η γραμματοσειρά
    spec = importlib.util.spec_from_file_location("game", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["game"] = mod
    spec.loader.exec_module(mod)
    mod.main()


def candidates():
    """Οι διαθέσιμες εκδόσεις, από την πιο καινούργια στην πιο παλιά (χωρίς όσες έχουν χαλάσει)."""
    bad = bad_version()
    found = [(version_of_file(p), p) for p in (CACHED, PREVIOUS, BUNDLED) if os.path.exists(p)]
    found = [(v, p) for v, p in found if v and (v != bad or p == BUNDLED)]
    found.sort(key=lambda vp: (vp[0], vp[1] == BUNDLED), reverse=True)
    return [p for _, p in found] or [BUNDLED]


def main():
    splash = Splash()
    check_update(splash)
    order = candidates()
    for i, path in enumerate(order):
        try:
            run_game(path)
            return
        except SystemExit:
            raise
        except Exception:
            traceback.print_exc()
            if path == BUNDLED or i == len(order) - 1:
                raise
            # αυτή η έκδοση χάλασε: τη σημειώνουμε και δοκιμάζουμε την προηγούμενη
            try:
                with open(BAD_FILE, "w") as f:
                    f.write(str(version_of_file(path)))
            except OSError:
                pass


if __name__ == "__main__":
    main()
