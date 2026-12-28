"""Локальный пульт для проверки тех же ответов и клавиатур без токена."""

import tkinter as tk
from tkinter import scrolledtext
from pathlib import Path
from dialog import BotDB

NAVY = "#0B0C0A"
MINT = "#AAFA0C"
GOLD = "#D1FA80"
BG = "#F4F6F1"


class Window:
    def __init__(self, root, db=None, day=None):
        self.root = root
        self.db = db or BotDB()
        self.day = day
        root.title("Авант • локальная проверка")
        root.geometry("960x780")
        root.configure(bg=BG)
        root.tk.call("tk", "scaling", 1.33)
        head = tk.Frame(root, bg=NAVY)
        head.pack(fill="x")
        self.icon = None
        avatar = Path(__file__).resolve().parent.parent / "Аватар.png"
        if avatar.exists():
            self.icon = tk.PhotoImage(file=str(avatar), format="png").subsample(24, 24)
            tk.Label(head, image=self.icon, bg=NAVY).pack(side="left", padx=(24, 12), pady=12)
        tk.Label(head, text="Авант", font=("Segoe UI", 20, "bold"), fg=MINT, bg=NAVY).pack(
            side="left"
        )
        tk.Label(
            head,
            text="Локальная проверка   /   Данные до закрытия окна",
            font=("Segoe UI", 11),
            fg="white",
            bg=NAVY,
        ).pack(side="right", padx=24)
        foot = tk.Frame(root, bg=BG)
        foot.pack(side="bottom", fill="x", padx=24, pady=14)
        self.input = tk.Entry(foot, font=("Segoe UI", 14), relief="flat", fg=NAVY)
        self.input.pack(side="left", expand=True, fill="both")
        self.input.bind("<Return>", lambda _: self.send(self.input.get()))
        self.button(foot, "Отправить", lambda: self.send(self.input.get()), GOLD).pack(
            side="left", padx=6
        )
        self.button(foot, "/menu", lambda: self.send("/menu"), MINT).pack(side="left")
        self.hint = tk.Label(
            root, text="", font=("Segoe UI", 12, "italic"), fg="#396600", bg=BG, anchor="w"
        )
        self.hint.pack(fill="x", padx=26, pady=(12, 0))
        main = tk.Frame(root, bg=BG)
        main.pack(expand=True, fill="both", padx=22, pady=10)
        self.keys = tk.Frame(main, bg=BG, width=375)
        self.keys.pack(side="right", fill="y")
        self.keys.pack_propagate(False)
        self.output = scrolledtext.ScrolledText(
            main,
            wrap="word",
            font=("Segoe UI", 12),
            bg="white",
            fg=NAVY,
            relief="flat",
            padx=14,
            pady=10,
        )
        self.output.pack(side="left", fill="both", expand=True)
        self.output.tag_configure("first", font=("Segoe UI", 15, "bold"))
        self.send("/start")

    def button(self, box, text, cmd, color):
        return tk.Button(
            box,
            text=text,
            font=("Segoe UI", 11, "bold"),
            command=cmd,
            bg=color,
            fg=NAVY,
            relief="flat",
            padx=5,
            pady=8,
            cursor="hand2",
            wraplength=178,
        )

    def send(self, s):
        if not s.strip():
            return
        self.input.delete(0, "end")
        msg, keys = self.db.reply(1, s, self.day)
        self.hint.configure(text="›  " + s[:80])
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("end", msg)
        self.output.tag_add("first", "1.0", "1.end")
        self.output.configure(state="disabled")
        for w in self.keys.winfo_children():
            w.destroy()
        for row in keys:
            box = tk.Frame(self.keys, bg=BG)
            box.pack(fill="x", pady=2, padx=(10, 0))
            for i, t in enumerate(row):
                box.columnconfigure(i, weight=1, uniform="all")
                btn = self.button(box, t, lambda x=t: self.send(x), MINT if i == 0 else "#E3E9DE")
                if len(keys) > 10:
                    btn.configure(pady=3, font=("Segoe UI", 10, "bold"))
                btn.grid(row=0, column=i, sticky="nsew", padx=2)
        self.input.focus_set()
        self.root.update_idletasks()
        return msg, keys


if __name__ == "__main__":
    main = tk.Tk()
    Window(main)
    main.mainloop()
