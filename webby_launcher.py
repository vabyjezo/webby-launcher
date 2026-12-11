# -*- coding: utf-8 -*-
"""Webby Launcher — красивая оболочка для Webby Visuals."""
import customtkinter as ctk
import minecraft_launcher_lib as mll
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from tkinter import filedialog, messagebox

VERSIONS = ["1.21.1", "1.21.4", "1.21.11"]
PERF_PACK = ["fabric-api", "sodium", "lithium", "ferrite-core",
             "immediatelyfast", "entityculling", "moreculling", "dynamic-fps"]
UA = {"User-Agent": "webby-launcher/1.0 (Webby Visuals project)"}

BG, PANEL, PANEL2 = "#0b0b12", "#12121a", "#191926"
ACCENT, ACCENT2, TEXT, MUTED = "#7c4dff", "#00e5ff", "#e8e8f0", "#8888aa"

CONFIG_PATH = Path.home() / ".webbyvisuals_launcher.json"


def offline_uuid(name: str) -> str:
    """UUID как у официального сервера в offline-режиме (Java nameUUIDFromBytes)."""
    b = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest())
    b[6] = (b[6] & 0x0F) | 0x30
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def mr_get(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


def mr_search(query: str, kind: str, mcver: str):
    facets = [[f"project_type:{kind}"], [f"versions:{mcver}"]]
    if kind == "mod":
        facets.append(["categories:fabric"])
    params = urllib.parse.urlencode({
        "query": query, "limit": 20, "index": "relevance", "facets": json.dumps(facets)})
    return mr_get("https://api.modrinth.com/v2/search?" + params)["hits"]


def mr_install(project_id: str, kind: str, mcver: str, gamedir: Path) -> str:
    url = (f"https://api.modrinth.com/v2/project/{project_id}/version"
           f"?game_versions=%5B%22{mcver}%22%5D")
    if kind == "mod":
        url += "&loaders=%5B%22fabric%22%5D"
    versions = mr_get(url)
    if not versions:
        raise RuntimeError(f"нет версии под {mcver}")
    files = versions[0]["files"]
    f = next((x for x in files if x.get("primary")), files[0])
    dest = gamedir / ("mods" if kind == "mod" else "resourcepacks")
    dest.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(f["url"], headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r, open(dest / f["filename"], "wb") as out:
        shutil.copyfileobj(r, out)
    return f["filename"]


class GradientBar(ctk.CTkCanvas):
    def __init__(self, master, w=1000, h=4):
        super().__init__(master, height=h, highlightthickness=0, bg=PANEL, bd=0)
        c1, c2 = (124, 77, 255), (0, 229, 255)
        for i in range(w):
            t = i / w
            r, g, b = (int(c1[k] + (c2[k] - c1[k]) * t) for k in range(3))
            self.create_line(i, 0, i, h, fill=f"#{r:02x}{g:02x}{b:02x}")


class StoreTab(ctk.CTkFrame):
    """Вкладка магазина: поиск + установка в один клик."""
    def __init__(self, master, app, kind):
        super().__init__(master, fg_color="transparent")
        self.app, self.kind = app, kind
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(14, 6))
        self.query = ctk.CTkEntry(top, placeholder_text="Поиск на Modrinth…",
                                  fg_color=PANEL, border_color=ACCENT, text_color=TEXT, height=38)
        self.query.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.query.bind("<Return>", lambda e: self.search())
        self.btn = ctk.CTkButton(top, text="🔍 Найти", width=110, height=38,
                                 fg_color=ACCENT, hover_color="#6a3df0", command=self.search)
        self.btn.pack(side="right")
        self.results = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.results.pack(fill="both", expand=True, padx=12, pady=6)
        self.hint = ctk.CTkLabel(self.results, text="Введи запрос и нажми «Найти» ✨",
                                 text_color=MUTED)
        self.hint.pack(pady=30)

    def search(self):
        q = self.query.get().strip()
        self.btn.configure(state="disabled", text="⏳")
        threading.Thread(target=self._search, args=(q,), daemon=True).start()

    def _search(self, q):
        try:
            hits = mr_search(q, self.kind, self.app.version.get())
            self.app.ui(lambda: self._show(hits))
        except Exception as e:
            self.app.log(f"❌ Поиск: {e}")
        finally:
            self.app.ui(lambda: self.btn.configure(state="normal", text="🔍 Найти"))

    def _show(self, hits):
        for w in self.results.winfo_children():
            w.destroy()
        if not hits:
            ctk.CTkLabel(self.results, text="Ничего не найдено 🙁", text_color=MUTED).pack(pady=30)
            return
        for h in hits:
            row = ctk.CTkFrame(self.results, fg_color=PANEL, corner_radius=10)
            row.pack(fill="x", pady=4, padx=4)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            ctk.CTkLabel(info, text=h["title"], text_color=TEXT,
                         font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w")
            ctk.CTkLabel(info, text=(h["description"][:110] + "…"), text_color=MUTED,
                         wraplength=560, justify="left").pack(anchor="w")
            ctk.CTkLabel(info, text=f"⬇ {h['downloads']:,}".replace(",", " "),
                         text_color=ACCENT2, font=ctk.CTkFont(size=11)).pack(anchor="w")
            btn = ctk.CTkButton(row, text="Установить", width=110, fg_color=ACCENT,
                                hover_color="#6a3df0")
            btn.configure(command=lambda b=btn, pid=h["project_id"], t=h["title"]:
                          self._install(b, pid, t))
            btn.pack(side="right", padx=12)

    def _install(self, btn, pid, title):
        btn.configure(state="disabled", text="⏳")
        self.app.log(f"⬇ Ставлю {title}…")

        def work():
            try:
                fn = mr_install(pid, self.kind, self.app.version.get(), self.app.gamedir)
                self.app.log(f"✅ {title} → {fn}")
                self.app.ui(lambda: btn.configure(text="✅ Готово"))
            except Exception as e:
                self.app.log(f"❌ {title}: {e}")
                self.app.ui(lambda: btn.configure(state="normal", text="Установить"))
        threading.Thread(target=work, daemon=True).start()


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Webby Launcher")
        self.geometry("1000x660")
        self.configure(fg_color=BG)
        self.gamedir = Path.home() / ".webbyvisuals"
        self.cfg = {}
        if CONFIG_PATH.exists():
            try:
                self.cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                self.gamedir = Path(self.cfg.get("gamedir", str(self.gamedir)))
            except Exception:
                pass

        # ── Хедер ──
        head = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        head.pack(fill="x")
        logo = ctk.CTkFrame(head, fg_color="transparent")
        logo.pack(side="left", padx=18, pady=12)
        ctk.CTkLabel(logo, text="WEBBY", text_color=ACCENT,
                     font=ctk.CTkFont("Segoe UI", 24, "bold")).pack(side="left")
        ctk.CTkLabel(logo, text="VISUALS", text_color=ACCENT2,
                     font=ctk.CTkFont("Segoe UI", 24, "bold")).pack(side="left", padx=(6, 0))
        ctk.CTkLabel(head, text="лаунчер · моды · ресурспаки · оптимизация",
                     text_color=MUTED).pack(side="right", padx=18)
        GradientBar(self).pack(fill="x")

        tabs = ctk.CTkTabview(self, fg_color=PANEL, segmented_button_fg_color=PANEL2,
                              segmented_button_selected_color=ACCENT,
                              segmented_button_selected_hover_color="#6a3df0",
                              segmented_button_unselected_color=PANEL2, text_color=TEXT)
        tabs.pack(fill="both", expand=True, padx=14, pady=10)
        t_game = tabs.add("🎮 Игра")
        t_mods = tabs.add("🧩 Моды")
        t_packs = tabs.add("🎨 Ресурспаки")
        t_set = tabs.add("⚙ Настройки")

        # ── Вкладка «Игра» ──
        form = ctk.CTkFrame(t_game, fg_color="transparent")
        form.pack(fill="x", padx=16, pady=12)
        ctk.CTkLabel(form, text="Ник", text_color=MUTED).grid(row=0, column=0, sticky="w")
        self.nick = ctk.CTkEntry(form, width=220, fg_color=PANEL, border_color=ACCENT,
                                 text_color=TEXT, placeholder_text="WebbyPlayer")
        self.nick.grid(row=1, column=0, padx=(0, 16), pady=(2, 10))
        self.nick.insert(0, self.cfg.get("nick", "WebbyPlayer"))
        ctk.CTkLabel(form, text="Версия", text_color=MUTED).grid(row=0, column=1, sticky="w")
        self.version = ctk.CTkOptionMenu(form, values=VERSIONS, width=140,
                                         fg_color=ACCENT, button_color=ACCENT,
                                         button_hover_color="#6a3df0")
        self.version.grid(row=1, column=1, padx=(0, 16))
        self.version.set(self.cfg.get("version", VERSIONS[0]))
        ctk.CTkLabel(form, text="Память", text_color=MUTED).grid(row=0, column=2, sticky="w")
        self.ram_lbl = ctk.CTkLabel(form, text="RAM: 4 GB", text_color=ACCENT2)
        self.ram_lbl.grid(row=1, column=2, sticky="w")
        self.ram = ctk.CTkSlider(t_game, from_=1, to=16, number_of_steps=15,
                                 button_color=ACCENT, progress_color=ACCENT2,
                                 command=lambda v: self.ram_lbl.configure(text=f"RAM: {int(v)} GB"))
        self.ram.set(self.cfg.get("ram", 4))
        self.ram_lbl.configure(text=f"RAM: {int(self.ram.get())} GB")
        self.ram.pack(fill="x", padx=16)

        self.play_btn = ctk.CTkButton(t_game, text="▶  ИГРАТЬ", height=52,
                                      font=ctk.CTkFont("Segoe UI", 20, "bold"),
                                      fg_color=ACCENT, hover_color="#6a3df0", corner_radius=14,
                                      command=self.play)
        self.play_btn.pack(fill="x", padx=16, pady=12)

        row = ctk.CTkFrame(t_game, fg_color="transparent")
        row.pack(fill="x", padx=16)
        ctk.CTkButton(row, text="📦 Установить Webby Visuals (.jar)", fg_color=PANEL2,
                      hover_color="#23233a", command=self.install_client).pack(side="left", expand=True, fill="x", padx=(0, 6))
        ctk.CTkButton(row, text="⚡ Оптимизация в 1 клик", fg_color=PANEL2,
                      hover_color="#23233a", command=self.perf_pack).pack(side="left", expand=True, fill="x", padx=(6, 0))

        self.progress = ctk.CTkProgressBar(t_game, progress_color=ACCENT2, fg_color=PANEL2)
        self.progress.set(0)
        self.progress.pack(fill="x", padx=16, pady=(14, 2))
        self.status = ctk.CTkLabel(t_game, text="Готов к запуску ✨", text_color=MUTED)
        self.status.pack(anchor="w", padx=16)
        self.logbox = ctk.CTkTextbox(t_game, fg_color=PANEL, text_color=TEXT,
                                     state="disabled", height=140)
        self.logbox.pack(fill="both", expand=True, padx=16, pady=10)

        # ── Магазины ──
             StoreTab(t_mods, self, "mod").pack(fill="both", expand=True)
        StoreTab(t_packs, self, "resourcepack").pack(fill="both", expand=True)
      # см. примечание ниже — StoreTab пакуется сам

        # ── Настройки ──
        ctk.CTkLabel(t_set, text="Папка игры", text_color=MUTED).pack(anchor="w", padx=16, pady=(16, 2))
        dirrow = ctk.CTkFrame(t_set, fg_color="transparent")
        dirrow.pack(fill="x", padx=16)
        self.dir_entry = ctk.CTkEntry(dirrow, fg_color=PANEL, border_color=ACCENT, text_color=TEXT)
        self.dir_entry.insert(0, str(self.gamedir))
        self.dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(dirrow, text="📁 Обзор", width=90, fg_color=ACCENT,
                      hover_color="#6a3df0", command=self.browse).pack(side="left")
        ctk.CTkButton(t_set, text="📂 Открыть папку игры", fg_color=PANEL2,
                      hover_color="#23233a", command=self.open_dir).pack(anchor="w", padx=16, pady=10)
        ctk.CTkLabel(t_set, text="Java и Fabric ставятся автоматически при первом запуске.\n"
                                 "Аккаунт: оффлайн-ник (Microsoft-вход — в следующем апдейте).",
                     text_color=MUTED, justify="left").pack(anchor="w", padx=16, pady=6)

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.log("Привет! Это Webby Launcher 🚀 Выбери версию и жми ИГРАТЬ.")

    # ── Утилиты UI ──
    def ui(self, fn):
        self.after(0, fn)

    def log(self, msg):
        def do():
            self.logbox.configure(state="normal")
            self.logbox.insert("end", msg + "\n")
            self.logbox.see("end")
            self.logbox.configure(state="disabled")
        self.ui(do)

    def set_status(self, s):
        self.ui(lambda: self.status.configure(text=s))

    def set_progress(self, p, m):
        self.ui(lambda: self.progress.set(0 if m <= 0 else min(1.0, p / m)))

    def callback(self):
        return {"setStatus": self.set_status,
                "setProgress": lambda p: self.set_progress(p, self._max),
                "setMax": lambda m: setattr(self, "_max", m)}
    _max = 1

    # ── Действия ──
    def browse(self):
        d = filedialog.askdirectory(initialdir=str(self.gamedir))
        if d:
            self.gamedir = Path(d)
            self.dir_entry.delete(0, "end")
            self.dir_entry.insert(0, d)

    def open_dir(self):
        self.gamedir.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(self.gamedir)
        else:
            subprocess.Popen(["xdg-open", str(self.gamedir)])

    def install_client(self):
        f = filedialog.askopenfilename(filetypes=[("Fabric mod", "*.jar")])
        if not f:
            return
        dest = self.gamedir / "mods"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy(f, dest / Path(f).name)
        self.log(f"✅ Webby Visuals установлен: {Path(f).name}")

    def perf_pack(self):
        mc = self.version.get()
        self.log(f"⚡ Ставлю оптимизацию под {mc}…")

        def work():
            ok = 0
            for slug in PERF_PACK:
                try:
                    pid = mr_get(f"https://api.modrinth.com/v2/project/{slug}")["id"]
                    fn = mr_install(pid, "mod", mc, self.gamedir)
                    self.log(f"  ✅ {slug} → {fn}")
                    ok += 1
                except Exception as e:
                    self.log(f"  ⚠ {slug}: {e} — пропускаю")
            self.log(f"⚡ Готово: {ok}/{len(PERF_PACK)} модов оптимизации.")
        threading.Thread(target=work, daemon=True).start()

    def play(self):
        nick = self.nick.get().strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", nick):
            messagebox.showerror("Ник", "Ник: 3–16 символов, буквы/цифры/_")
            return
        self.play_btn.configure(state="disabled", text="⏳ Подготовка…")
        threading.Thread(target=self._play, args=(nick,), daemon=True).start()

    def _play(self, nick):
        mc = self.version.get()
        gd = str(self.gamedir)
        try:
            self.gamedir.mkdir(parents=True, exist_ok=True)
            installed = [v["id"] for v in mll.utils.get_installed_versions(gd)]

            if mc not in installed:
                self.log(f"⬇ Качаю Minecraft {mc}…")
                self.set_status(f"Загрузка Minecraft {mc}…")
                mll.install.install_minecraft_version(mc, gd, callback=self.callback())

            fabric_id = next((i for i in installed
                              if i.startswith("fabric-loader-") and i.endswith("-" + mc)), None)
            if not fabric_id:
                self.log("⬇ Ставлю Fabric…")
                self.set_status("Установка Fabric…")
                mll.fabric.install_fabric(mc, gd, callback=self.callback())
                installed = [v["id"] for v in mll.utils.get_installed_versions(gd)]
                fabric_id = next(i for i in installed
                                 if i.startswith("fabric-loader-") and i.endswith("-" + mc))

            # Java: берём компонент из json версии и качаем runtime Mojang
            comp = "java-runtime-gamma"
            for vid in (fabric_id, mc):
                p = Path(gd) / "versions" / vid / f"{vid}.json"
                if p.exists():
                    j = json.loads(p.read_text(encoding="utf-8"))
                    comp = j.get("javaVersion", {}).get("component", comp)
                    break
            self.set_status("Проверка Java…")
            mll.runtime.install_jvm_runtime(comp, gd, callback=self.callback())
            java = mll.runtime.get_executable_path(comp, gd)

            for sub in ("mods", "resourcepacks"):
                (self.gamedir / sub).mkdir(exist_ok=True)

            options = {
                "username": nick,
                "uuid": offline_uuid(nick),
                "token": "0",
                "executablePath": java,
                "jvmArguments": [f"-Xmx{int(self.ram.get())}G"],
                "gameDirectory": gd,
            }
            cmd = mll.command.get_minecraft_command(fabric_id, gd, options)
            self.log(f"🚀 Запуск {fabric_id} (ник {nick})…")
            flags = 0x08000000 if os.name == "nt" else 0
            subprocess.Popen(cmd, cwd=gd, creationflags=flags)
            self.set_status("Игра запущена 🚀")
            self.ui(lambda: self.progress.set(1))
        except Exception as e:
            self.log(f"❌ Ошибка запуска: {e}")
            self.set_status("Ошибка ❌ смотри лог")
            self.ui(lambda: messagebox.showerror("Webby Launcher", str(e)))
        finally:
            self.ui(lambda: self.play_btn.configure(state="normal", text="▶  ИГРАТЬ"))

    def on_close(self):
        try:
            CONFIG_PATH.write_text(json.dumps({
                "nick": self.nick.get(), "version": self.version.get(),
                "ram": int(self.ram.get()), "gamedir": str(self.gamedir)},
                ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    App().mainloop()
