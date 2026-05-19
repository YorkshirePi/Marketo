"""A simple windowed app so the report can be produced without a terminal.

Uses Tkinter, which ships with the standard Python installer — nothing to
install. Launch by double-clicking "Marketo Stats.pyw", or run
`python -m marketo_stats.gui`.
"""

from __future__ import annotations

import os
import queue
import threading
import webbrowser
from datetime import date

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .client import MarketoClient
from .config import Config
from .report import render
from .stats import gather_range, month_range
from .__main__ import _default_name, _demo_series, _parse_month


def _prev_month() -> str:
    pm = date.today().replace(day=1)
    pm = pm.replace(year=pm.year - 1, month=12) if pm.month == 1 else pm.replace(
        month=pm.month - 1
    )
    return f"{pm.year:04d}-{pm.month:02d}"


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.log_q: "queue.Queue[str]" = queue.Queue()
        root.title("Marketo Monthly Stats")
        root.geometry("640x520")
        root.minsize(560, 480)

        pad = {"padx": 10, "pady": 6}
        frm = ttk.Frame(root)
        frm.pack(fill="x", **pad)

        default_cfg = os.path.abspath("config.json")
        prev = _prev_month()
        self.cfg_var = tk.StringVar(value=default_cfg)
        self.from_var = tk.StringVar(value=prev)
        self.to_var = tk.StringVar(value=prev)
        self.demo_var = tk.BooleanVar(value=not os.path.exists(default_cfg))

        ttk.Label(frm, text="Config file").grid(row=0, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.cfg_var, width=46).grid(
            row=0, column=1, sticky="we"
        )
        ttk.Button(frm, text="Browse…", command=self._browse).grid(
            row=0, column=2, padx=4
        )

        ttk.Label(frm, text="From (YYYY-MM)").grid(row=1, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.from_var, width=14).grid(
            row=1, column=1, sticky="w"
        )
        ttk.Label(frm, text="To (YYYY-MM)").grid(row=2, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.to_var, width=14).grid(
            row=2, column=1, sticky="w"
        )
        ttk.Checkbutton(
            frm, text="Demo mode (sample data, no Marketo login)",
            variable=self.demo_var,
        ).grid(row=3, column=1, sticky="w", pady=4)

        frm.columnconfigure(1, weight=1)

        self.run_btn = ttk.Button(
            root, text="Generate report", command=self._start
        )
        self.run_btn.pack(pady=8)

        ttk.Label(root, text="Progress").pack(anchor="w", padx=10)
        self.log = tk.Text(root, height=16, wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._poll_log()

    def _browse(self) -> None:
        path = filedialog.askopenfilename(
            title="Select config.json",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
        )
        if path:
            self.cfg_var.set(path)

    def _say(self, msg: str) -> None:
        self.log_q.put(msg)

    def _poll_log(self) -> None:
        while not self.log_q.empty():
            line = self.log_q.get_nowait()
            self.log.configure(state="normal")
            self.log.insert("end", line + "\n")
            self.log.see("end")
            self.log.configure(state="disabled")
        self.root.after(150, self._poll_log)

    def _start(self) -> None:
        try:
            sy, sm = _parse_month(self.from_var.get().strip())
            ey, em = _parse_month(self.to_var.get().strip())
            months = list(month_range(sy, sm, ey, em))
        except SystemExit as exc:
            messagebox.showerror("Invalid dates", str(exc))
            return
        self.run_btn.configure(state="disabled")
        threading.Thread(
            target=self._work, args=(sy, sm, ey, em, months), daemon=True
        ).start()

    def _work(self, sy, sm, ey, em, months) -> None:
        try:
            cfg_path = self.cfg_var.get().strip()
            out_dir = (
                os.path.dirname(cfg_path) if os.path.dirname(cfg_path) else "."
            )
            output = os.path.join(out_dir, _default_name(months))

            if self.demo_var.get():
                self._say("Building demo report (no Marketo login)…")
                series = _demo_series(months)
            else:
                self._say(f"Loading config: {cfg_path}")
                cfg = Config.load(cfg_path)
                cfg.require_connection()
                client = MarketoClient(
                    cfg.base_url, cfg.client_id, cfg.client_secret
                )
                series = gather_range(
                    client, cfg, sy, sm, ey, em, progress=self._say
                )

            with open(output, "w", encoding="utf-8") as fh:
                fh.write(render(series))

            for s in series:
                self._say(
                    f"  {s.month_label}: contacts={s.new_contacts} "
                    f"accounts={s.new_accounts} unsub={s.unsubscribes} "
                    f"marketable={s.marketable_contacts} "
                    f"deals={s.total_new_deals} "
                    f"brochures={s.brochure_downloads}"
                )
            self._say(f"\nDone. Saved: {output}")
            self._say("Opening in your browser…")
            webbrowser.open("file://" + os.path.abspath(output))
        except SystemExit as exc:
            self._say(f"\nStopped: {exc}")
        except Exception as exc:  # surface any failure in the window
            self._say(f"\nError: {exc}")
        finally:
            self.root.after(0, lambda: self.run_btn.configure(state="normal"))


def main() -> int:
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
