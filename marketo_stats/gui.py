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

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .__main__ import _parse_month, _prev_month, build_stats_map
from .client import MarketoClient
from .config import Config
from .periods import (
    plan_last12,
    plan_month_vs_prior_year,
    plan_range,
    plan_ytd_vs_prior,
)
from .report import build_html


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.log_q: "queue.Queue[str]" = queue.Queue()
        root.title("Marketo Monthly Stats")
        root.geometry("660x560")
        root.minsize(600, 520)

        pad = {"padx": 10, "pady": 6}
        frm = ttk.Frame(root)
        frm.pack(fill="x", **pad)

        default_cfg = os.path.abspath("config.json")
        py, pm = _prev_month()
        prev = f"{py:04d}-{pm:02d}"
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
        ttk.Label(frm, text="To / reference (YYYY-MM)").grid(
            row=2, column=0, sticky="w"
        )
        ttk.Entry(frm, textvariable=self.to_var, width=14).grid(
            row=2, column=1, sticky="w"
        )
        ttk.Checkbutton(
            frm,
            text="Demo mode (sample data, no Marketo login)",
            variable=self.demo_var,
        ).grid(row=3, column=1, sticky="w", pady=4)
        frm.columnconfigure(1, weight=1)

        ttk.Label(
            root,
            text="Presets use the 'To / reference' month as their anchor.",
        ).pack(anchor="w", padx=12)

        btns = ttk.Frame(root)
        btns.pack(fill="x", padx=10, pady=8)
        self.buttons = [
            ttk.Button(
                btns, text="Custom range (From → To)",
                command=lambda: self._go("range"),
            ),
            ttk.Button(
                btns, text="Last 12 months", command=lambda: self._go("last12")
            ),
            ttk.Button(
                btns, text="YTD vs prior YTD",
                command=lambda: self._go("ytd"),
            ),
            ttk.Button(
                btns, text="Month vs same month last year",
                command=lambda: self._go("mvy"),
            ),
        ]
        for i, b in enumerate(self.buttons):
            b.grid(row=i // 2, column=i % 2, sticky="we", padx=4, pady=4)
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)

        self.list_btn = ttk.Button(
            root,
            text="List my Marketo activity types (to find deal names)",
            command=self._list_activities,
        )
        self.list_btn.pack(padx=10, pady=(0, 4))

        ttk.Label(root, text="Progress").pack(anchor="w", padx=10)
        self.log = tk.Text(root, height=15, wrap="word", state="disabled")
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

    def _set_buttons(self, enabled: bool) -> None:
        for b in self.buttons:
            b.configure(state="normal" if enabled else "disabled")
        self.list_btn.configure(state="normal" if enabled else "disabled")

    def _list_activities(self) -> None:
        self._set_buttons(False)
        threading.Thread(target=self._list_activities_worker, daemon=True).start()

    def _list_activities_worker(self) -> None:
        try:
            cfg = Config.load(self.cfg_var.get().strip())
            cfg.require_connection()
            client = MarketoClient(cfg.base_url, cfg.client_id, cfg.client_secret)
            self._say("Fetching activity types from your Marketo…")
            types = client.activity_types()
            self._say(f"\nFound {len(types)} activity types:\n")
            for name, aid in sorted(types.items()):
                self._say(f"  {aid:>6}  {name}")
            self._say(
                "\nTo count a deal, put its name into config.json under "
                "deal_definitions, e.g.:\n"
                '  {"name": "New Linac", "activity_name": "New Linac Notification"}'
            )
        except Exception as exc:
            self._say(f"\nError: {exc}")
        finally:
            self.root.after(0, lambda: self._set_buttons(True))

    def _go(self, kind: str) -> None:
        try:
            ay, am = _parse_month(self.to_var.get().strip())
            if kind == "range":
                sy, sm = _parse_month(self.from_var.get().strip())
                plan = plan_range(sy, sm, ay, am)
            elif kind == "last12":
                plan = plan_last12(ay, am)
            elif kind == "ytd":
                plan = plan_ytd_vs_prior(ay, am)
            else:
                plan = plan_month_vs_prior_year(ay, am)
        except SystemExit as exc:
            messagebox.showerror("Invalid dates", str(exc))
            return
        self._set_buttons(False)
        threading.Thread(target=self._work, args=(plan,), daemon=True).start()

    def _work(self, plan) -> None:
        try:
            cfg_path = self.cfg_var.get().strip()
            out_dir = os.path.dirname(cfg_path) or "."
            output = os.path.join(out_dir, f"{plan.name}.html")

            if self.demo_var.get():
                self._say("Building demo report (no Marketo login)…")
            stats_map = build_stats_map(
                plan, self.demo_var.get(), cfg_path, progress=self._say
            )
            with open(output, "w", encoding="utf-8") as fh:
                fh.write(build_html(plan, stats_map))

            self._say(f"\nDone. Saved: {output}")
            self._say("Opening in your browser…")
            webbrowser.open("file://" + os.path.abspath(output))
        except SystemExit as exc:
            self._say(f"\nStopped: {exc}")
        except Exception as exc:  # surface any failure in the window
            self._say(f"\nError: {exc}")
        finally:
            self.root.after(0, lambda: self._set_buttons(True))


def main() -> int:
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
