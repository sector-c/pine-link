"""Asynchronous, card-paired Cobra print capture plus atomic PNG export.

Only original completed print passes enter this writer; expensive artwork
rasterization never occurs in the C1231LR command/status callback.
"""
# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path
import queue
import tempfile
import threading

from .card_inventory import valid_saved_name
from .print_render import render_job_png
from .sanwa_fonts import FONT_SOURCES

MAX_JOB_BYTES=1048576


def paired_stem(card_path):
    """card.bin -> card; card.bin.1 -> card.1, never arbitrary paths."""
    name=Path(card_path).name
    if name=='card.bin':
        return 'card'
    if valid_saved_name(name):
        return 'card.'+name.split('.')[-1]
    raise ValueError('not a generated virtual card filename')


def _atomic_write(path,body,*,replace):
    temporary=None
    try:
        if path.is_symlink() or (path.exists() and not replace):
            raise ValueError('print output exists or is a symbolic link')
        with tempfile.NamedTemporaryFile(mode='wb',dir=path.parent,
                                         prefix='.pine-print-',delete=False) as output:
            temporary=output.name
            output.write(body)
            output.flush()
            os.fsync(output.fileno())
        if path.is_symlink() or (path.exists() and not replace):
            raise ValueError('print destination changed during save')
        os.replace(temporary,path)
        temporary=None
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)


class PrintJobSink:
    """One bounded writer for both original print-source JSON and preview PNG."""

    supports_card_lock = True

    def __init__(self,cards,*,max_pending=8,font_source=None):
        self.cards=Path(cards)
        # Runtime override for cabinet users; default stays auto. The font
        # choice affects artwork only, never serial ACKs or magnetic tracks.
        self.font_source = font_source if font_source is not None else os.environ.get('PINE_PRINT_FONT_SOURCE', 'auto').lower()
        if self.font_source not in FONT_SOURCES:
            raise ValueError('invalid PINE_PRINT_FONT_SOURCE')
        self.tasks=queue.Queue(maxsize=max_pending)
        self.dropped=0
        self.failures=0
        self.saved=0
        self.images_saved=0
        self.render_failures=0
        self.closed=False
        self.worker=threading.Thread(target=self._run,name='pine-reader-print-jobs',daemon=True)
        self.worker.start()

    def _enqueue(self,card_path,record,replace,card_lock=None):
        if self.closed:
            return False
        retained = None
        try:
            stem=paired_stem(card_path)
            if stem=='card':
                raise ValueError('no image for the zero-byte blank card marker')
            if card_lock is not None:
                retained = card_lock.retain()
            self.tasks.put_nowait((stem,record,replace is True,retained))
            return True
        except (queue.Full,ValueError,TypeError,RuntimeError):
            if retained is not None:
                retained.close()
            self.dropped+=1
            return False

    def submit(self,card_path,completed_passes,*,replace_existing=False,card_lock=None):
        """Save complete original print passes and create/replace matching PNG."""
        if not completed_passes:
            return False
        record={'schema':'cta-print-job-v2','passes':completed_passes}
        return self._enqueue(card_path,record,replace_existing,card_lock)

    def refresh(self,card_path,*,card_lock=None):
        """On magnetic-only rewrite, rerender previous job with current design.

        If no print job exists, create the blank/design-only PNG. Do not
        fabricate a print-job JSON from a read or magnetic write.
        """
        return self._enqueue(card_path,None,True,card_lock)

    def _run(self):
        while True:
            task=self.tasks.get()
            try:
                if task is None:
                    return
                stem,record,replace,card_lock=task
                source=self.cards/(stem+'.print.json')
                image=self.cards/(stem+'.png')
                if record is not None:
                    try:
                        body=json.dumps(record,separators=(',',':'),
                                        ensure_ascii=True).encode('utf-8')
                        if len(body)>MAX_JOB_BYTES:
                            raise ValueError('print-source size limit')
                        _atomic_write(source,body,replace=replace)
                        self.saved+=1
                    except (OSError,ValueError,TypeError,OverflowError):
                        self.failures+=1
                        continue
                else:
                    record={'schema':'cta-print-job-v2','passes':[]}
                    try:
                        if source.is_symlink():
                            raise ValueError('unsafe source symlink')
                        if source.is_file():
                            if source.stat().st_size>MAX_JOB_BYTES:
                                raise ValueError('prior source size limit')
                            record=json.loads(source.read_text(encoding='utf-8'))
                    except (OSError,UnicodeError,ValueError,TypeError):
                        # Do not destroy prior source or output on bad metadata.
                        self.render_failures+=1
                        continue
                try:
                    card_name='card.bin.'+stem.split('.',1)[1]
                    png=render_job_png(record,cards=self.cards,card_name=card_name,
                                       font_source=self.font_source)
                    _atomic_write(image,png,replace=True)
                    self.images_saved+=1
                except Exception:
                    # Rendering failure never changes a magnetic card ACK,
                    # original JSON capture or previous complete PNG image.
                    self.render_failures+=1
            finally:
                if task is not None:
                    lease = task[3]
                    if lease is not None:
                        lease.close()
                self.tasks.task_done()

    def close(self):
        if self.closed:
            return
        self.closed=True
        try:
            self.tasks.put(None,timeout=1)
            self.worker.join(timeout=3)
        except queue.Full:
            self.dropped+=1
