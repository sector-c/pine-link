"""Optional non-blocking, card-paired CTA print-job source capture.

This is NOT a renderer. The printer status machine never waits on disk,
JavaScript, PDF export, fonts, or image codecs. Only successfully completed
printer commands can contribute to a card's final print-job snapshot.
"""
# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path
import queue
import tempfile
import threading


def paired_stem(card_path):
    """Match card.bin -> card, card.bin.1 -> card.1; no arbitrary paths."""
    name = Path(card_path).name
    if name == "card.bin":
        return "card"
    prefix = "card.bin."
    if name.startswith(prefix) and name[len(prefix):].isascii() and name[len(prefix):].isdigit():
        return "card." + name[len(prefix):]
    raise ValueError("not a generated virtual card filename")


class PrintJobSink:
    """Bounded optional writer with an independent worker and atomic files."""

    def __init__(self, cards, *, max_pending=8):
        self.cards = Path(cards)
        self.tasks = queue.Queue(maxsize=max_pending)
        self.dropped = 0
        self.failures = 0
        self.saved = 0
        self.closed = False
        self.worker = threading.Thread(target=self._run, name="pine-reader-print-jobs", daemon=True)
        self.worker.start()

    def submit(self, card_path, completed_passes, *, replace_existing=False):
        if self.closed or not completed_passes:
            return False
        try:
            target = self.cards / (paired_stem(card_path) + ".print.json")
            # The caller already built an independent, generation-local
            # snapshot. The writer owns this immutable JSON-serializable data.
            record = {"schema": "cta-print-job-v2", "passes": completed_passes}
            self.tasks.put_nowait((target, record, replace_existing is True))
            return True
        except (queue.Full, ValueError, TypeError):
            self.dropped += 1
            return False

    def _run(self):
        while True:
            task = self.tasks.get()
            try:
                if task is None:
                    return
                target, record, replace_existing = task
                tmp_name = None
                try:
                    # The renderer's 1 MiB input bound is also enforced at
                    # capture, before creating a durable incomplete artifact.
                    body = json.dumps(record, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
                    if len(body) > 1048576 or target.is_symlink() or (target.exists() and not replace_existing):
                        raise ValueError("print job size or target conflict")
                    with tempfile.NamedTemporaryFile(
                            mode="wb", dir=self.cards, prefix=".printer-", suffix=".tmp",
                            delete=False) as output:
                        tmp_name = output.name
                        output.write(body)
                        output.flush()
                        os.fsync(output.fileno())
                    if target.is_symlink() or (target.exists() and not replace_existing):
                        raise FileExistsError("print job target conflict")
                    os.replace(tmp_name, target)
                    tmp_name = None
                    self.saved += 1
                except (OSError, ValueError, TypeError, OverflowError):
                    self.failures += 1
                finally:
                    if tmp_name is not None:
                        try:
                            os.unlink(tmp_name)
                        except OSError:
                            pass
            finally:
                self.tasks.task_done()

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            # Model teardown happens after guest ownership ends; bounded
            # waiting here cannot stall an in-flight printer acknowledgement.
            self.tasks.put(None, timeout=1)
            self.worker.join(timeout=3)
        except queue.Full:
            self.dropped += 1
