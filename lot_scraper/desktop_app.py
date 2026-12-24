"""Настольный выбор проектов для офисного парсера. Windows / Tkinter."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import uuid
from parser_status import load_statuses

HERE = Path(__file__).resolve().parent
STORE = HERE / 'snapshots' / 'desktop'


def load_catalog():
    import engine
    import snapshot_history
    catalog = {row['key']: dict(row, research=False, available=False) for row in engine.catalog()}
    entries = snapshot_history.targets()
    for t, research in entries:
        key = snapshot_history.key(t)
        catalog[key] = dict(catalog.get(key, {}), **t, research=research, available=True)
    return catalog


def project_groups(catalog):
    groups = {}
    for key, row in catalog.items():
        pid = str(row['project_id'])
        group = groups.setdefault(pid, dict(name=row['project'], keys=[]))
        group['keys'].append(key)
    return dict(sorted(groups.items(), key=lambda item: item[1]['name'].casefold()))


class App:
    def __init__(self, root):
        self.root = root
        self.catalog = load_catalog()
        self.available = {k for k, row in self.catalog.items() if row['available']}
        self.groups = project_groups(self.catalog)
        self.parser_status = load_statuses(HERE / 'snapshots')
        self.preferences = STORE / 'ui_preferences.json'
        try:
            saved = json.loads(self.preferences.read_text(encoding='utf-8'))
            self.selected = set(saved.get('selected', [])) & self.available
        except (OSError, ValueError, TypeError):
            self.selected = set()
        self.items = {}
        self.messages = queue.Queue()
        self.running = False
        exports = STORE / 'exports'
        folders = [p for p in exports.iterdir() if p.is_dir()] if exports.exists() else []
        self.last_folder = max(folders, key=lambda p: p.name, default=None)
        self.last_summary = None
        self.expanded = set()
        root.title('Офисы Москвы · Выгрузка лотов')
        root.geometry('920x680')
        root.minsize(720, 480)
        icon = HERE / 'office_parser.ico'
        if icon.exists():
            try:
                root.iconbitmap(str(icon))
            except tk.TclError:
                pass
        style = ttk.Style(root)
        style.configure('Title.TLabel', font=('Segoe UI', 19, 'bold'))
        style.configure('Muted.TLabel', foreground='#586579')
        style.configure('Run.TButton', font=('Segoe UI', 10, 'bold'), padding=(14, 8))
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Выгрузка офисов', style='Title.TLabel').pack(anchor='w')
        ttk.Label(frame, text='Выберите проекты целиком или отдельные корпуса.',
                  style='Muted.TLabel').pack(anchor='w', pady=(2, 14))
        searchbar = ttk.Frame(frame)
        searchbar.pack(fill='x')
        ttk.Label(searchbar, text='Поиск').pack(side='left', padx=(0, 8))
        self.search = tk.StringVar()
        ttk.Entry(searchbar, textvariable=self.search).pack(side='left', fill='x', expand=True)
        ttk.Button(searchbar, text='Очистить', command=lambda: self.search.set('')).pack(side='left', padx=(8, 0))
        tools = ttk.Frame(frame)
        tools.pack(fill='x', pady=(12, 8))
        self.all_var = tk.IntVar(value=0)
        self.all_check = ttk.Checkbutton(tools, text='Все проекты', variable=self.all_var,
                                         onvalue=1, offvalue=0, command=self.toggle_all)
        self.all_check.pack(side='left')
        ttk.Button(tools, text='Снять выбор', command=self.clear).pack(side='left', padx=8)
        self.counter = ttk.Label(tools, style='Muted.TLabel')
        self.counter.pack(side='right')
        legend = ttk.Frame(frame)
        legend.pack(fill='x', pady=(0, 6))
        for label, color in [('● Готово', '#237a43'), ('● Проверить / архив', '#946500'),
                             ('● Ошибка', '#b52b32'), ('● Нет запусков', '#687382')]:
            tk.Label(legend, text=label, fg=color).pack(side='left', padx=(0, 12))
        treebox = ttk.Frame(frame)
        treebox.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(treebox, columns=('id', 'source', 'status'), show='tree headings', selectmode='browse')
        self.tree.heading('#0', text='Проект / корпус')
        self.tree.heading('id', text='ID проекта')
        self.tree.heading('source', text='Источник')
        self.tree.heading('status', text='Последняя выгрузка')
        for tag, bg, fg in [('green', '#e4f3e8', '#21643a'), ('yellow', '#fff2cd', '#805900'),
                            ('red', '#fbe2e2', '#a32129'), ('gray', '#f1f2f4', '#596271')]:
            self.tree.tag_configure(tag, background=bg, foreground=fg)
        self.tree.column('#0', width=480, minwidth=280)
        self.tree.column('id', width=100, minwidth=75, stretch=False)
        self.tree.column('source', width=155, minwidth=95, stretch=False)
        self.tree.column('status', width=175, minwidth=135, stretch=False)
        scroll = ttk.Scrollbar(treebox, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        self.tree.bind('<Button-1>', self.click)
        self.tree.bind('<space>', self.space)
        self.tree.bind('<<TreeviewOpen>>', self.opened)
        self.tree.bind('<<TreeviewClose>>', self.closed)
        self.search.trace_add('write', lambda *_: self.render())
        options = ttk.Frame(frame)
        options.pack(fill='x', pady=(12, 4))
        self.interactive = tk.BooleanVar(value=False)
        ttk.Checkbutton(options, text='Пробовать Chrome при сетевых сбоях и проверке доступа',
                        variable=self.interactive).pack(side='left')
        ttk.Button(options, text='Каталог STONE через Chrome',
                   command=self.start_stone_catalog).pack(side='right')
        buttons = ttk.Frame(frame)
        buttons.pack(fill='x', pady=(8, 4))
        self.run_button = ttk.Button(buttons, text='Выгрузить выбранное', style='Run.TButton', command=self.start)
        self.run_button.pack(side='left')
        self.retry_button = ttk.Button(buttons, text='Повторить проблемные', command=self.retry_problem)
        self.retry_button.pack(side='left', padx=(8, 0))
        self.retry_button.state(['disabled'])
        ttk.Button(buttons, text='Папка выгрузок', command=self.open_folder).pack(side='left', padx=8)
        self.progress = ttk.Progressbar(frame, mode='determinate', maximum=100)
        self.progress.pack(fill='x', pady=(6, 3))
        self.status = ttk.Label(frame, text='Готово к запуску', style='Muted.TLabel', wraplength=850)
        self.status.pack(anchor='w')
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.render()
        root.after(300, self.poll)

    def render(self):
        position = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        query = self.search.get().strip().casefold()
        for pid, group in self.groups.items():
            keys = group['keys']
            matches = [k for k in keys if not query or query in ' '.join(str(v) for v in
                       (pid, group['name'], self.catalog[k]['project'], self.catalog[k]['corpus'],
                        self.catalog[k].get('developer', ''), self.catalog[k].get('site', ''))).casefold()]
            if not matches:
                continue
            available = set(keys) & self.available
            count = len(available & self.selected)
            mark = '—' if not available else '☑' if count == len(available) else '◩' if count else '☐'
            colors = [self.parser_status[k][1] if k in self.parser_status else 'gray' for k in available]
            color = ('red' if 'red' in colors else 'green' if colors and all(c == 'green' for c in colors)
                     else 'yellow' if any(c != 'gray' for c in colors) else 'gray')
            summary = {'red': 'Есть ошибки', 'green': 'Готово', 'yellow': 'Проверить', 'gray': 'Нет запусков'}[color]
            parent = self.tree.insert('', 'end', text=f'{mark}  {group["name"]}  ({len(keys)})',
                                      values=(pid, '', summary), tags=(color,), open=bool(query) or pid in self.expanded)
            self.items[parent] = ('project', pid)
            for key in sorted(matches, key=lambda k: self.catalog[k]['sub_id']):
                row = self.catalog[key]
                label = '—' if key not in self.available else '☑' if key in self.selected else '☐'
                source = (row.get('site') or 'нет парсера') + (' · справочно' if row['research'] else '')
                status = self.parser_status.get(key)
                child = self.tree.insert(parent, 'end', text=f'{label}  {row["corpus"]}',
                                         values=(pid, source, status[2] if status else 'Нет запусков'),
                                         tags=(status[1] if status else 'gray',))
                self.items[child] = ('corpus', key)
        self.counter.config(text=f'Выбрано корпусов: {len(self.selected)} из {len(self.available)} с парсером')
        self.all_var.set(int(len(self.selected) == len(self.available) and bool(self.available)))
        self.all_check.state(['alternate'] if 0 < len(self.selected) < len(self.available) else ['!alternate'])
        self.run_button.state(['disabled'] if self.running or not self.selected else ['!disabled'])
        self.tree.yview_moveto(position)

    def opened(self, _):
        item = self.tree.focus()
        if item in self.items and self.items[item][0] == 'project':
            self.expanded.add(self.items[item][1])

    def closed(self, _):
        item = self.tree.focus()
        if item in self.items and self.items[item][0] == 'project':
            self.expanded.discard(self.items[item][1])

    def toggle(self, item):
        if item not in self.items or self.running:
            return
        kind, value = self.items[item]
        keys = (set(self.groups[value]['keys']) if kind == 'project' else {value}) & self.available
        if not keys:
            return
        if keys <= self.selected:
            self.selected.difference_update(keys)
        else:
            self.selected.update(keys)
        self.render()

    def click(self, event):
        item = self.tree.identify_row(event.y)
        if item and 'indicator' not in self.tree.identify_element(event.x, event.y):
            self.toggle(item)
            return 'break'

    def space(self, _):
        self.toggle(self.tree.focus())
        return 'break'

    def toggle_all(self):
        if not self.running:
            self.selected = set(self.available) if self.all_var.get() else set()
            self.render()

    def clear(self):
        if not self.running:
            self.selected.clear()
            self.render()

    def start_stone_catalog(self):
        if self.running:
            return
        if not messagebox.askokcancel('Каталог STONE',
                'Включите VPN в Windows, если он нужен. Chrome откроет каталог STONE и скачает лоты.'):
            return
        python = Path(sys.executable)
        if python.name.lower() == 'pythonw.exe':
            python = python.with_name('python.exe')
        self.running = True
        self.stone_running = True
        self.last_summary = None
        self.run_button.state(['disabled'])
        self.retry_button.state(['disabled'])
        self.progress['value'] = 0
        self.status.config(text='Открываю каталог STONE в Chrome')

        def worker():
            try:
                with subprocess.Popen([str(python), str(HERE / 'stone_browser_export.py')],
                        cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding='utf-8', errors='replace',
                        env=dict(os.environ, PYTHONUTF8='1', PYTHONUNBUFFERED='1'),
                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
                    for line in process.stdout:
                        self.messages.put(('line', line.strip()))
                    self.messages.put(('done', process.wait()))
            except Exception as exc:
                self.messages.put(('error', str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def start(self, resume_run=None, keys=None):
        chosen = set(keys) if keys is not None else set(self.selected)
        if self.running or not chosen:
            return
        STORE.mkdir(parents=True, exist_ok=True)
        self.preferences.write_text(json.dumps({'selected': sorted(self.selected)}, ensure_ascii=False), encoding='utf-8')
        requests = STORE / 'requests'
        requests.mkdir(exist_ok=True)
        selection = requests / (uuid.uuid4().hex + '.json')
        selection.write_text(json.dumps(sorted(chosen), ensure_ascii=False), encoding='utf-8')
        python = Path(sys.executable)
        if python.name.lower() == 'pythonw.exe':
            python = python.with_name('python.exe')
        cmd = [str(python), str(HERE / 'desktop_export.py'), str(selection)]
        if resume_run is not None:
            cmd.extend(['--resume-run', str(resume_run)])
        if self.interactive.get():
            cmd.append('--interactive')
        self.running = True
        self.stone_running = False
        self.last_summary = None
        self.retry_button.state(['disabled'])
        self.run_button.state(['disabled'])
        self.progress['value'] = 0
        self.status.config(text='Запуск парсеров. Можно продолжать смотреть список.')

        def worker():
            try:
                env = dict(os.environ, PYTHONUTF8='1', PYTHONUNBUFFERED='1')
                flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
                with subprocess.Popen(cmd, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, encoding='utf-8', errors='replace', env=env,
                                      creationflags=flags) as process:
                    for line in process.stdout:
                        self.messages.put(('line', line.strip()))
                    self.messages.put(('done', process.wait()))
            except Exception as exc:
                self.messages.put(('error', str(exc)))
            finally:
                selection.unlink(missing_ok=True)

        threading.Thread(target=worker, daemon=True).start()

    def retry_problem(self):
        if self.running or not self.last_summary:
            return
        keys = set(self.last_summary.get('retry_keys', [])) & self.available
        if keys:
            self.start(resume_run=self.last_summary['run_id'], keys=keys)

    def poll(self):
        try:
            while True:
                kind, value = self.messages.get_nowait()
                if kind == 'line':
                    if value.startswith('RESULT_SUMMARY='):
                        self.last_summary = json.loads(value.split('=', 1)[1])
                    elif value.startswith('PROGRESS='):
                        progress = json.loads(value.split('=', 1)[1])
                        done, total = progress['done'], progress['total']
                        self.progress['value'] = 100 * done / total if total else 0
                        key = progress['target']
                        row = self.catalog.get(key, {})
                        self.status.config(text=f"Обработано {done} из {total}. {row.get('project', key)}")
                    elif value.startswith('EXPORT_DIR='):
                        self.last_folder = Path(value.split('=', 1)[1])
                    elif value:
                        self.status.config(text=value[:300])
                else:
                    self.running = False
                    self.progress.stop()
                    self.parser_status = load_statuses(HERE / 'snapshots')
                    self.render()
                    if getattr(self, 'stone_running', False):
                        self.stone_running = False
                        if kind == 'done' and value == 0:
                            self.progress['value'] = 100
                            self.status.config(text='Каталог STONE скачан. Откройте папку выгрузок.')
                        else:
                            self.status.config(text='Выгрузка STONE не завершена. Подробности в Статус.json.')
                            messagebox.showwarning('Каталог STONE', self.status.cget('text'))
                        continue
                    if kind == 'done' and value == 0:
                        summary = self.last_summary or {}
                        self.progress['value'] = 100
                        self.status.config(text=f"Успешных корпусов: {summary.get('ok', 0)}, "
                                                f"лотов: {summary.get('lots', 0)}, "
                                                f"требуют проверки: {summary.get('review', 0)}. "
                                                f"Архивных лотов: {summary.get('archived', 0)}.")
                        if summary.get('retry_keys'):
                            self.retry_button.state(['!disabled'])
                        if summary.get('review'):
                            details = '\n'.join(summary.get('errors') or [])
                            messagebox.showwarning('Часть выгрузок не получена',
                                self.status.cget('text') + ('\n\n' + details if details else '') +
                                '\n\nПодробности находятся в «Статусы.csv».')
                    else:
                        self.status.config(text='Выгрузка прервана.')
                        messagebox.showerror('Ошибка выгрузки', str(value))
        except queue.Empty:
            pass
        self.root.after(300, self.poll)

    def open_folder(self):
        folder = self.last_folder or STORE / 'exports'
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(str(folder))

    def close(self):
        if self.running:
            messagebox.showinfo('Выгрузка выполняется', 'Дождитесь завершения выгрузки перед закрытием.')
        else:
            self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    app = App(root)
    if '--smoke-test' in sys.argv:
        root.update_idletasks()
        root.destroy()
    else:
        root.mainloop()
