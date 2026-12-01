"""Optional Tk desktop card selector; no PINE access and no extra runtime deps.

Launch with: python pine_link.py --reader-cards-ui --revision jp --slots 1 2
The running reader consumes each queued choice on its next safe ENQ boundary.
"""
# SPDX-License-Identifier: GPL-3.0-only
import argparse

from .card_picker import CardPicker
from .reader_paths import default_reader_state_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', choices=('ex', 'jp'), default='jp')
    parser.add_argument('--slots', type=int, nargs='+', default=[1, 2],
                        help='independent configured reader slots 1..8')
    parser.add_argument('--reader-state-dir', default=None)
    args = parser.parse_args(argv)
    if any(type(slot) is not int or slot not in range(1, 9) for slot in args.slots) or len(args.slots) != len(set(args.slots)):
        parser.error('provide distinct reader slots from 1 to 8')
    try:
        import tkinter as tk
        from tkinter import messagebox, simpledialog, ttk
    except ImportError:
        parser.error('Tkinter is unavailable; use the --reader-card CLI selector instead')

    root = tk.Tk()
    root.title('PiNE.LINK | Cobra Player Cards')
    root.resizable(True, False)
    root.geometry('520x' + str(max(290, 195 * len(args.slots) + 90)))
    cards_root = args.reader_state_dir or default_reader_state_dir()
    head = ttk.Label(root, text='Cobra card selectors', font=('', 15, 'bold'))
    head.pack(padx=16, pady=(15, 4), anchor='w')
    ttk.Label(root, text='Selection is separate from physical insertion and removal.').pack(
        padx=16, pady=(0, 12), anchor='w')

    class Panel:
        def __init__(self, slot):
            self.slot = slot
            self.picker = CardPicker(cards_root, 'cobra.' + args.revision, slot)
            self.current = self.picker.current_selection() or 'blank'
            frame = ttk.LabelFrame(root, text=f'Cabinet {slot}')
            frame.pack(fill='x', padx=16, pady=5, ipady=7)
            self.label = ttk.Label(frame, text='', font=('', 12, 'bold'))
            self.label.pack(pady=5)
            self.filename = ttk.Label(frame, text='')
            self.filename.pack()
            bar = ttk.Frame(frame)
            bar.pack(pady=8)
            ttk.Button(bar, text='◀ Previous', command=lambda:self.move(-1)).pack(side='left', padx=6)
            ttk.Button(bar, text='Next ▶', command=lambda:self.move(1)).pack(side='left', padx=6)
            ttk.Button(bar, text='Rename', command=self.rename).pack(side='left', padx=6)
            ttk.Button(bar, text='Design…', command=self.choose_design).pack(side='left', padx=6)
            actions = ttk.Frame(frame)
            actions.pack(pady=(0, 8))
            ttk.Button(actions, text='Insert selected card', command=self.insert).pack(side='left', padx=6)
            ttk.Button(actions, text='Take ejected card', command=self.remove).pack(side='left', padx=6)
            self.design = ttk.Label(frame, text='Design: not assigned')
            self.design.pack()
            self.status = ttk.Label(frame, text='No card request queued')
            self.status.pack()
            self.refresh()

        def refresh(self):
            choices = dict(self.picker.choices())
            pending = (self.picker.directory/'select_card.request').is_file()
            accepted = self.picker.current_selection()
            if not pending and accepted in choices:
                self.current = accepted
            if self.current not in choices:
                self.current = 'blank'
            self.label.config(text=choices[self.current])
            self.filename.config(text='Blank template' if self.current == 'blank' else self.current)
            if self.current == 'blank':
                self.design.config(text='Design: random selection at original dispense')
            else:
                try:
                    assigned = self.picker.design_for(self.current)
                    self.design.config(text=(
                        f"Design: {assigned['design']} ({assigned['source']})"
                        if assigned is not None else 'Design: none assigned'))
                except (OSError, RuntimeError, ValueError):
                    self.design.config(text='Design: metadata unavailable')
            if (self.picker.directory/'insert_card.request').is_file():
                self.status.config(text='Insertion queued: waiting for Cobra to request the card')
            elif (self.picker.directory/'remove_card.request').is_file():
                self.status.config(text='Removal queued: waiting for eject position')
            elif pending:
                self.status.config(text='Pending: reader will apply selection when safe')
            elif accepted is None:
                self.status.config(text='No automatic card selected yet')
            else:
                self.status.config(text='Reader selection: ' + accepted)

        def move(self, delta):
            try:
                name, _ = self.picker.cycle(self.current, delta)
                self.picker.request(name)
                self.current = name
                self.status.config(text='Selection requested (not yet acknowledged)')
                self.refresh()
            except (OSError, ValueError) as exc:
                messagebox.showerror('Card selection failed', str(exc), parent=root)

        def insert(self):
            try:
                name = self.picker.insert(self.current)
                self.status.config(text=f'Insertion queued for {name}; waits for Cobra read')
                self.refresh()
            except (OSError, ValueError) as exc:
                messagebox.showerror('Card insertion failed', str(exc), parent=root)

        def remove(self):
            try:
                self.picker.remove()
                self.status.config(text='Removal queued; applies only at eject position')
                self.refresh()
            except (OSError, ValueError) as exc:
                messagebox.showerror('Card removal failed', str(exc), parent=root)

        def choose_design(self):
            if self.current == 'blank':
                messagebox.showinfo('Card design', 'The blank dispenser draws from the SVG pool when Cobra dispenses a card.', parent=root)
                return
            try:
                designs = self.picker.design_pool()
                if not designs:
                    messagebox.showinfo('Card designs', 'Put SVG files in the shared game\'s designs folder first.', parent=root)
                    return
                current = self.picker.design_for(self.current)
                chosen = simpledialog.askstring('Choose card SVG',
                    'Available designs:\n' + '\n'.join(designs) + '\n\nEnter exactly one SVG filename:',
                    initialvalue=current['design'] if current else designs[0], parent=root)
                if chosen is None:
                    return
                self.picker.set_card_design(self.current, chosen.strip())
                self.refresh()
            except (OSError, RuntimeError, ValueError) as exc:
                messagebox.showerror('Design override failed', str(exc), parent=root)

        def rename(self):
            if self.current == 'blank':
                return
            labels = dict(self.picker.choices())
            result = simpledialog.askstring('Card nickname', 'Player nickname (1-32 characters):',
                                            initialvalue=labels[self.current], parent=root)
            if result is None:
                return
            try:
                self.picker.set_nickname(self.current, result)
                self.refresh()
            except (OSError, ValueError) as exc:
                messagebox.showerror('Rename failed', str(exc), parent=root)

    panels = [Panel(slot) for slot in args.slots]

    def poll():
        for panel in panels:
            try:
                panel.refresh()
            except (OSError, ValueError):
                panel.status.config(text='Unable to read card inventory')
        root.after(1000, poll)

    root.after(1000, poll)
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
