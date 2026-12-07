import base64
import heapq
import io
import json
import math
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from PIL import Image, ImageTk


class MapApp:
    def __init__(self, root):
        self.root = root
        root.title('校園地圖錨點與最短路徑')
        root.geometry('1200x760')
        self.data = {'floors': [], 'anchors': [], 'edges': [], 'next_id': 1}
        self.path = None
        self.floor_id = None
        self.selected = []
        self.route = []
        self.photo = None
        self.scale = 1
        self.offset = (0, 0)
        self.dirty = False
        self.build_ui()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.add_floor()

    def build_ui(self):
        bar = ttk.Frame(self.root, padding=6)
        bar.pack(fill='x')
        for text, action in [('新增專案', self.new_project), ('開啟專案', self.open_project), ('儲存', self.save), ('另存新檔', lambda: self.save(True)), ('新增樓層', self.add_floor), ('更換底圖', self.load_image), ('設定選取點距離', self.set_distance), ('計算最短路徑', self.shortest), ('清除選取', self.clear_selection)]:
            ttk.Button(bar, text=text, command=action).pack(side='left', padx=2)
        main = ttk.Frame(self.root)
        main.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(main, bg='#e8edf2', highlightthickness=0)
        self.canvas.pack(side='left', fill='both', expand=True)
        side = ttk.Frame(main, width=240, padding=10)
        side.pack(side='right', fill='y')
        side.pack_propagate(False)
        ttk.Label(side, text='樓層分頁', font=('Microsoft JhengHei', 12, 'bold')).pack(anchor='w')
        self.floor_links = ttk.Frame(side)
        self.floor_links.pack(fill='x', pady=(5, 10))
        ttk.Button(side, text='重新命名目前樓層', command=self.rename_floor).pack(fill='x', pady=2)
        ttk.Button(side, text='刪除目前樓層', command=self.delete_floor).pack(fill='x', pady=2)
        ttk.Separator(side).pack(fill='x', pady=10)
        ttk.Label(side, text='已選取錨點', font=('Microsoft JhengHei', 11, 'bold')).pack(anchor='w')
        self.selection_label = ttk.Label(side, text='尚未選取', wraplength=215, justify='left')
        self.selection_label.pack(anchor='w', pady=5)
        ttk.Label(side, text='操作說明', font=('Microsoft JhengHei', 11, 'bold')).pack(anchor='w', pady=(10, 2))
        ttk.Label(side, text='地圖右鍵：新增錨點\n左鍵選取兩個錨點，可跨樓層。\n右鍵或上方按鈕設定距離。\n選兩點後可計算最短路徑。\n右鍵點錨點可編輯或刪除。', wraplength=215, justify='left').pack(anchor='w')
        self.status = ttk.Label(self.root, text='就緒', relief='sunken', anchor='w', padding=4)
        self.status.pack(fill='x', side='bottom')
        self.canvas.bind('<Configure>', lambda e: self.draw())
        self.canvas.bind('<Button-1>', self.click)
        self.canvas.bind('<Button-3>', self.context)

    def mark(self):
        self.dirty = True
        self.update_title()

    def update_title(self):
        self.root.title(('● ' if self.dirty else '') + '校園地圖錨點與最短路徑 v1.0.0' + (' — ' + os.path.basename(self.path) if self.path else ' — 未命名'))

    def confirm_discard(self):
        if not self.dirty:
            return True
        result = messagebox.askyesnocancel('儲存變更', '專案有尚未儲存的變更，是否先儲存？')
        if result is None:
            return False
        return self.save() if result else True

    def close(self):
        if self.confirm_discard():
            self.root.destroy()

    def new_project(self):
        if not self.confirm_discard():
            return
        self.data = {'floors': [], 'anchors': [], 'edges': [], 'next_id': 1}
        self.path = None
        self.floor_id = None
        self.selected = []
        self.route = []
        self.dirty = False
        self.add_floor()

    def add_floor(self):
        name = simpledialog.askstring('新增樓層', '請輸入樓層名稱：', initialvalue=f'樓層 {len(self.data["floors"]) + 1}', parent=self.root)
        if not name or not name.strip():
            self.update_title()
            return
        fid = max((f['id'] for f in self.data['floors']), default=0) + 1
        self.data['floors'].append({'id': fid, 'name': name.strip(), 'image': None})
        self.floor_id = fid
        self.mark()
        self.refresh()

    def current_floor(self):
        return next((f for f in self.data['floors'] if f['id'] == self.floor_id), None)

    def anchor(self, aid):
        return next((a for a in self.data['anchors'] if a['id'] == aid), None)

    def floor_name(self, fid):
        return next((f['name'] for f in self.data['floors'] if f['id'] == fid), '?')

    def refresh(self):
        for w in self.floor_links.winfo_children():
            w.destroy()
        for floor in self.data['floors']:
            b = tk.Label(self.floor_links, text=('▶ ' if floor['id'] == self.floor_id else '   ') + floor['name'], fg='#125aa3', cursor='hand2', anchor='w', font=('Microsoft JhengHei', 10, 'underline'))
            b.pack(fill='x', pady=2)
            b.bind('<Button-1>', lambda e, fid=floor['id']: self.switch(fid))
        self.selection_label.config(text='\n'.join(f'{self.anchor(i)["id"]}：{self.anchor(i)["name"]}（{self.floor_name(self.anchor(i)["floor"])}）' for i in self.selected if self.anchor(i)) or '尚未選取')
        self.draw()

    def switch(self, fid):
        self.floor_id = fid
        self.refresh()

    def rename_floor(self):
        f = self.current_floor()
        if not f: return
        name = simpledialog.askstring('重新命名', '樓層名稱：', initialvalue=f['name'], parent=self.root)
        if name and name.strip():
            f['name'] = name.strip()
            self.mark()
            self.refresh()

    def delete_floor(self):
        f = self.current_floor()
        if not f or not messagebox.askyesno('刪除樓層', f'確定刪除「{f["name"]}」及其錨點與相關距離？'):
            return
        ids = {a['id'] for a in self.data['anchors'] if a['floor'] == self.floor_id}
        self.data['anchors'] = [a for a in self.data['anchors'] if a['id'] not in ids]
        self.data['edges'] = [e for e in self.data['edges'] if e['a'] not in ids and e['b'] not in ids]
        self.data['floors'].remove(f)
        self.floor_id = self.data['floors'][0]['id'] if self.data['floors'] else None
        self.selected = [i for i in self.selected if i not in ids]
        self.route = []
        self.mark()
        self.refresh()

    def load_image(self):
        f = self.current_floor()
        if not f:
            messagebox.showinfo('提示', '請先新增樓層。')
            return
        path = filedialog.askopenfilename(title='選擇樓層底圖', filetypes=[('圖片', '*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp'), ('所有檔案', '*.*')])
        if not path: return
        try:
            with Image.open(path) as im:
                im = im.convert('RGB')
                output = io.BytesIO()
                im.save(output, format='PNG')
            f['image'] = base64.b64encode(output.getvalue()).decode('ascii')
            self.mark()
            self.refresh()
        except Exception as e:
            messagebox.showerror('無法載入圖片', str(e))

    def draw(self):
        self.canvas.delete('all')
        f = self.current_floor()
        self.photo = None
        if not f:
            self.canvas.create_text(30, 30, text='請新增樓層', anchor='nw', font=('Microsoft JhengHei', 15))
            return
        w, h = max(self.canvas.winfo_width(), 1), max(self.canvas.winfo_height(), 1)
        if f['image']:
            try:
                im = Image.open(io.BytesIO(base64.b64decode(f['image'])))
                self.scale = min(w / im.width, h / im.height)
                iw, ih = max(1, round(im.width * self.scale)), max(1, round(im.height * self.scale))
                self.offset = ((w-iw)/2, (h-ih)/2)
                self.photo = ImageTk.PhotoImage(im.resize((iw, ih), Image.Resampling.LANCZOS))
                self.canvas.create_image(*self.offset, image=self.photo, anchor='nw')
            except Exception:
                self.canvas.create_text(20, 20, text='底圖無法顯示', anchor='nw')
                return
        else:
            self.scale = 1
            self.offset = (0, 0)
            self.canvas.create_text(20, 20, text='空白樓層：可直接新增錨點或使用圖面工具', anchor='nw', fill='#6b7785', font=('Microsoft JhengHei', 12))
        anchors = {a['id']: a for a in self.data['anchors'] if a['floor'] == self.floor_id}
        route_edges = {frozenset((self.route[i], self.route[i+1])) for i in range(len(self.route)-1)}
        for e in self.data['edges']:
            if e['a'] in anchors and e['b'] in anchors:
                a, b = anchors[e['a']], anchors[e['b']]
                x1, y1 = self.screen(a); x2, y2 = self.screen(b)
                active = frozenset((e['a'], e['b'])) in route_edges
                if active and self.route.index(e['a']) > self.route.index(e['b']):
                    x1, y1, x2, y2 = x2, y2, x1, y1
                self.canvas.create_line(x1, y1, x2, y2, fill='#e23434' if active else '#3475ac', width=4 if active else 2, arrow='last' if active else 'none', arrowshape=(12, 15, 5))
                self.canvas.create_text((x1+x2)/2, (y1+y2)/2-9, text=(f'{e["distance"]:g} m' if 'reverse' not in e else f'{e["a"]}→{e["b"]}: {e["distance"]:g} / {e["b"]}→{e["a"]}: {e["reverse"]:g} m'), fill='#1b344a', font=('Microsoft JhengHei', 9, 'bold'))
        for a in anchors.values():
            x, y = self.screen(a)
            color = '#f18718' if a['id'] in self.selected else ('#e23434' if a['id'] in self.route else '#1269aa')
            self.canvas.create_oval(x-8, y-8, x+8, y+8, fill=color, outline='white', width=2)
            self.canvas.create_text(x+11, y-12, text=f'{a["id"]} {a["name"]}', anchor='sw', fill='#111111', font=('Microsoft JhengHei', 10, 'bold'))

    def screen(self, a):
        return (self.offset[0] + a['x']*self.scale, self.offset[1] + a['y']*self.scale)

    def hit(self, x, y):
        choices = [(math.hypot(self.screen(a)[0]-x, self.screen(a)[1]-y), a) for a in self.data['anchors'] if a['floor'] == self.floor_id]
        choices.sort(key=lambda v: v[0])
        return choices[0][1] if choices and choices[0][0] <= 14 else None

    def click(self, event):
        a = self.hit(event.x, event.y)
        if not a: return
        if a['id'] in self.selected:
            self.selected.remove(a['id'])
        else:
            if len(self.selected) == 2: self.selected = []
            self.selected.append(a['id'])
        self.route = []
        self.refresh()

    def clear_selection(self):
        self.selected = []
        self.route = []
        self.status.config(text='已清除選取與路徑')
        self.refresh()

    def context(self, event):
        if not self.current_floor(): return
        a = self.hit(event.x, event.y)
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label='在此設定錨點', command=lambda: self.add_anchor(event.x, event.y))
        if a:
            menu.add_command(label=f'重新命名錨點 {a["id"]}', command=lambda: self.rename_anchor(a))
            menu.add_command(label=f'刪除錨點 {a["id"]}', command=lambda: self.delete_anchor(a))
        menu.add_separator()
        menu.add_command(label='設定所選兩錨點的距離', command=self.set_distance, state='normal' if len(self.selected)==2 else 'disabled')
        menu.add_command(label='刪除所選兩錨點的距離', command=self.delete_edge, state='normal' if len(self.selected)==2 else 'disabled')
        menu.tk_popup(event.x_root, event.y_root)

    def add_anchor(self, x, y):
        f = self.current_floor()
        if not f['image']:
            messagebox.showinfo('提示', '請先載入底圖，再設定錨點。')
            return
        im = Image.open(io.BytesIO(base64.b64decode(f['image'])))
        px, py = (x-self.offset[0])/self.scale, (y-self.offset[1])/self.scale
        if not (0 <= px < im.width and 0 <= py < im.height):
            messagebox.showinfo('提示', '請在底圖範圍內設定錨點。')
            return
        aid = self.data['next_id']
        name = simpledialog.askstring('設定錨點', f'系統編號：{aid}\n請輸入錨點名稱：', initialvalue=f'錨點 {aid}', parent=self.root)
        if not name or not name.strip(): return
        self.data['anchors'].append({'id': aid, 'name': name.strip(), 'floor': self.floor_id, 'x': px, 'y': py})
        self.data['next_id'] += 1
        self.mark(); self.refresh()

    def rename_anchor(self, a):
        name = simpledialog.askstring('重新命名錨點', '名稱：', initialvalue=a['name'], parent=self.root)
        if name and name.strip():
            a['name'] = name.strip(); self.mark(); self.refresh()

    def delete_anchor(self, a):
        if not messagebox.askyesno('刪除錨點', f'確定刪除 {a["id"]}：{a["name"]} 及所有相關距離？'): return
        self.data['anchors'].remove(a)
        self.data['edges'] = [e for e in self.data['edges'] if a['id'] not in (e['a'], e['b'])]
        self.selected = [i for i in self.selected if i != a['id']]
        self.route = []; self.mark(); self.refresh()

    def edge(self):
        if len(self.selected) != 2: return None
        return next((e for e in self.data['edges'] if {e['a'], e['b']} == set(self.selected)), None)

    def set_distance(self):
        if len(self.selected) != 2:
            messagebox.showinfo('提示', '請先以左鍵選取兩個錨點，可以切換樓層選取。'); return
        a, b = (self.anchor(i) for i in self.selected)
        old = self.edge()
        d = simpledialog.askfloat('設定距離', f'{a["id"]}：{a["name"]}（{self.floor_name(a["floor"])}）\n與\n{b["id"]}：{b["name"]}（{self.floor_name(b["floor"])}）\n距離（公尺）：', initialvalue=old['distance'] if old else None, minvalue=0.000001, parent=self.root)
        if d is None: return
        if not math.isfinite(d):
            messagebox.showerror('距離無效', '請輸入有限的正數。'); return
        if old: old['distance'] = d
        else: self.data['edges'].append({'a': a['id'], 'b': b['id'], 'distance': d})
        self.route = []; self.mark(); self.refresh()
        self.status.config(text=f'已設定 {a["id"]} ↔ {b["id"]}：{d:g} 公尺')

    def delete_edge(self):
        e = self.edge()
        if not e:
            messagebox.showinfo('提示', '這兩個錨點之間沒有已設定的距離。'); return
        if messagebox.askyesno('刪除距離', '確定刪除所選兩個錨點之間的距離？'):
            self.data['edges'].remove(e); self.route = []; self.mark(); self.refresh()

    def shortest(self):
        if len(self.selected) != 2:
            messagebox.showinfo('提示', '請先選取起點與終點。'); return
        start, end = self.selected
        graph = {a['id']: [] for a in self.data['anchors']}
        for e in self.data['edges']:
            if e.get('distance') is not None: graph[e['a']].append((e['b'], e['distance']))
            reverse = e.get('reverse', e['distance'])
            if reverse is not None: graph[e['b']].append((e['a'], reverse))
        dist = {start: 0}; prev = {}; queue = [(0, start)]
        while queue:
            d, node = heapq.heappop(queue)
            if d != dist[node]: continue
            if node == end: break
            for nxt, weight in graph[node]:
                nd = d + weight
                if nd < dist.get(nxt, math.inf):
                    dist[nxt] = nd; prev[nxt] = node; heapq.heappush(queue, (nd, nxt))
        if end not in dist:
            self.route = []; self.refresh()
            messagebox.showinfo('無連通路徑', '這兩個錨點之間沒有連通的路徑。請先設定相鄰錨點的距離。'); return
        route = [end]
        while route[-1] != start: route.append(prev[route[-1]])
        self.route = route[::-1]; self.refresh()
        details = '\n→ '.join(f'{i}：{self.anchor(i)["name"]}（{self.floor_name(self.anchor(i)["floor"])}）' for i in self.route)
        self.status.config(text=f'最短距離：{dist[end]:g} 公尺；切換樓層可查看路徑')
        messagebox.showinfo('最短路徑', f'總距離：{dist[end]:g} 公尺\n\n{details}\n\n切換樓層可查看各樓層上的路徑。')

    def save(self, save_as=False):
        path = self.path
        if save_as or not path:
            path = filedialog.asksaveasfilename(title='儲存地圖專案', defaultextension='.campusmap', filetypes=[('校園地圖專案', '*.campusmap'), ('JSON', '*.json')])
        if not path: return False
        try:
            temp = path + '.tmp'
            with open(temp, 'w', encoding='utf-8') as f: json.dump(self.data, f, ensure_ascii=False, indent=2, allow_nan=False)
            os.replace(temp, path)
            self.path = path; self.dirty = False; self.update_title()
            self.status.config(text='專案已儲存：' + path)
            return True
        except (OSError, ValueError) as e:
            messagebox.showerror('儲存失敗', str(e)); return False

    def open_project(self):
        if not self.confirm_discard(): return
        path = filedialog.askopenfilename(title='開啟地圖專案', filetypes=[('校園地圖專案', '*.campusmap *.json'), ('所有檔案', '*.*')])
        if not path: return
        try:
            with open(path, encoding='utf-8') as f: data = json.load(f)
            floors, anchors, edges = data['floors'], data['anchors'], data['edges']
            fids = {f['id'] for f in floors}; aids = {a['id'] for a in anchors}
            if len(fids) != len(floors) or len(aids) != len(anchors) or any(a['floor'] not in fids for a in anchors) or any(e['a'] not in aids or e['b'] not in aids or e['a'] == e['b'] or not math.isfinite(e['distance']) or e['distance'] <= 0 for e in edges):
                raise ValueError('樓層、錨點或距離資料不正確')
            data['next_id'] = max(data.get('next_id', 1), max(aids, default=0)+1)
            self.data = data; self.path = path; self.floor_id = floors[0]['id'] if floors else None
            self.selected = []; self.route = []; self.dirty = False; self.update_title(); self.refresh()
            self.status.config(text='已開啟：' + path)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
            messagebox.showerror('開啟失敗', str(e))


if __name__ == '__main__':
    root = tk.Tk()
    MapApp(root)
    root.mainloop()

