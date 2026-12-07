import math
import json
import os
import copy
import threading
import urllib.request
import webbrowser
import subprocess
import base64
import ssl
from tkinter import filedialog
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox, colorchooser
from campus_map import MapApp

COLORS = ['#1769aa', '#a32a87', '#17865a', '#bd5918', '#6240b0', '#b23b42', '#007c83', '#865b16']

class EnhancedMap(MapApp):
    def __init__(self, root):
        try: root.iconbitmap(os.path.join(os.path.dirname(__file__), "app.ico"))
        except tk.TclError: pass
        style=ttk.Style(root)
        style.configure("TButton", padding=4)
        style.configure("TLabelFrame.Label", foreground="#1769aa")
        self.panes = []
        self.active = 0
        self.mode = None
        self.points = []
        self.drag = None
        self.last_press = (0, None)
        self.route_floor_index = 0
        self.clipboard_anchors = []
        self.clipboard_edges = []
        self.multi = []
        self.box_start = None
        self.allow_elevator = tk.BooleanVar(value=True)
        super().__init__(root)
        self.root.after(1200, self.check_updates)

    def check_updates(self):
        def check():
            try:
                headers={'User-Agent':'CampusMapAnchors'}
                # Private releases require an existing GitHub credential; never prompt on startup.
                try:
                    env=os.environ.copy(); env['GIT_TERMINAL_PROMPT']='0'; env['GCM_INTERACTIVE']='never'
                    result=subprocess.run(['git','credential','fill'],input='protocol=https\nhost=github.com\n\n',text=True,capture_output=True,timeout=3,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    credentials=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
                    if credentials.get('password'):
                        token=base64.b64encode((credentials.get('username','x-access-token')+':'+credentials['password']).encode()).decode()
                        headers['Authorization']='Basic '+token
                except (OSError,subprocess.SubprocessError): pass
                request=urllib.request.Request('https://api.github.com/repos/funny4875/CampusMapAnchors/releases/latest',headers=headers)
                try:
                    import truststore
                    context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                except ImportError: context=ssl.create_default_context()
                with urllib.request.urlopen(request,timeout=5,context=context) as response:
                    release=json.load(response)
                tag=release.get('tag_name','')
                def version(v): return tuple(int(part) for part in v.lstrip('v').split('.'))
                if version(tag)>version('1.0.0'):
                    self.root.after(0, lambda: self.offer_update(tag))
            except (OSError,ValueError,KeyError): pass
        threading.Thread(target=check,daemon=True).start()

    def offer_update(self, tag):
        if messagebox.askyesno('發現新版',f'發現新版 {tag}，是否開啟 GitHub 發行頁面查看並下載？'):
            webbrowser.open('https://github.com/funny4875/CampusMapAnchors/releases/latest')

    def build_ui(self):
        super().build_ui()
        old = self.canvas
        parent = old.master
        old.pack_forget()
        self.workspace = ttk.Frame(parent)
        self.workspace.pack(side='left', fill='both', expand=True, before=parent.winfo_children()[1])
        for i in range(2):
            box = ttk.Frame(self.workspace)
            box.pack(side='left', fill='both', expand=True)
            title = ttk.Label(box, text='未選擇樓層', anchor='center')
            title.pack(fill='x')
            canvas = tk.Canvas(box, bg='#fff', highlightthickness=2, highlightbackground='#ccd4dc')
            canvas.pack(fill='both', expand=True)
            self.panes.append({'canvas':canvas, 'title':title, 'floor':None, 'scale':1, 'offset':(0,0), 'photo':None})
            canvas.bind('<Configure>', lambda e: self.draw())
            canvas.bind('<ButtonPress-1>', lambda e, n=i: self.press(e,n))
            canvas.bind('<B1-Motion>', lambda e, n=i: self.move(e,n))
            canvas.bind('<ButtonRelease-1>', lambda e, n=i: self.release(e,n))
            canvas.bind('<Button-3>', lambda e, n=i: self.right(e,n))
        old.destroy()
        self.canvas = self.panes[0]['canvas']
        side = self.floor_links.master
        tools = ttk.LabelFrame(side, text='圖面工具', padding=4)
        tools.pack(fill='x', before=self.selection_label, pady=4)
        ttk.Button(tools, text='匯出目前樓層', command=self.export_floor).pack(fill='x')
        ttk.Button(tools, text='匯入樓層', command=self.import_floor).pack(fill='x')
        ttk.Button(tools, text='套用其他樓層比例尺', command=self.copy_scale).pack(fill='x')
        ttk.Button(tools, text='設定比例尺（點兩處）', command=self.start_scale).pack(fill='x')
        for kind in ('方塊／文字', '牆', '門', '樓梯', '電梯', '操場'):
            ttk.Button(tools, text='繪製'+kind, command=lambda k=kind:self.start_shape(k)).pack(fill='x')
        ttk.Button(tools, text='路徑上一樓層', command=lambda:self.route_floor(-1)).pack(fill='x')
        ttk.Button(tools, text='路徑下一樓層', command=lambda:self.route_floor(1)).pack(fill='x')
        ttk.Checkbutton(tools, text='最短路徑允許搭電梯', variable=self.allow_elevator).pack(anchor='w')

    def activate(self, n):
        self.active = n
        p = self.panes[n]
        self.canvas = p['canvas']; self.floor_id = p['floor']
        self.scale = p['scale']; self.offset = p['offset']

    def add_floor(self):
        super().add_floor()
        if self.floor_id is not None and self.panes:
            self.panes[self.active]['floor'] = self.floor_id
            self.refresh()

    def switch(self, fid):
        self.panes[self.active]['floor'] = fid
        self.floor_id = fid
        self.refresh()

    def refresh(self):
        if not self.panes: return
        ids = [f['id'] for f in self.data['floors']]
        for p in self.panes:
            if p['floor'] not in ids: p['floor'] = None
        if self.floor_id in ids:
            self.panes[self.active]['floor'] = self.floor_id
        if self.panes[1]['floor'] is None:
            self.panes[1]['floor'] = next((i for i in ids if i != self.panes[0]['floor']), None)
        super().refresh()
        for i,p in enumerate(self.panes):
            p['title'].config(text=('● ' if i == self.active else '') + (self.floor_name(p['floor']) if p['floor'] is not None else '請選擇此畫面，再點右側樓層'))
            p['canvas'].config(highlightbackground='#277bd0' if i == self.active else '#ccd4dc')

    def draw(self):
        if not self.panes: return
        old = self.active
        for i,p in enumerate(self.panes):
            self.activate(i)
            super().draw()
            p['scale'], p['offset'], p['photo'] = self.scale, self.offset, self.photo
            self.draw_extras()
        self.activate(old)

    def draw_extras(self):
        f = self.current_floor()
        if not f:
            self.canvas.create_text(self.canvas.winfo_width()/2,self.canvas.winfo_height()/2,text='＋ 新增樓層',fill='#277bd0',font=('Microsoft JhengHei',20,'bold'))
            return
        c = self.canvas
        # Place drawing components behind the graph and anchors.
        for s in f.get('shapes', []):
            x1,y1 = self.screen({'x':s['x1'],'y':s['y1']})
            x2,y2 = self.screen({'x':s['x2'],'y':s['y2']})
            opts = dict(fill=s['fill'], outline=s['outline'], width=s['width'])
            angle=math.radians(s.get('angle',0)); cx=(x1+x2)/2; cy=(y1+y2)/2
            def rot(x,y):
                return (cx+(x-cx)*math.cos(angle)-(y-cy)*math.sin(angle),cy+(x-cx)*math.sin(angle)+(y-cy)*math.cos(angle))
            if s['kind']=='操場':
                points=[rot(cx+(x2-x1)/2*math.cos(t*math.tau/48),cy+(y2-y1)/2*math.sin(t*math.tau/48)) for t in range(48)]
            else: points=[rot(x1,y1),rot(x2,y1),rot(x2,y2),rot(x1,y2)]
            item=c.create_polygon(*[v for pt in points for v in pt], **opts)
            c.tag_lower(item)
            if self.photo: c.tag_raise(item, 'all') if False else c.tag_lower(item)
            if s['kind'] == '樓梯':
                for j in range(1, 6):
                    line=c.create_line(*rot(x1,y1+(y2-y1)*j/6),*rot(x2,y1+(y2-y1)*j/6),fill=s['outline'] or '#334455')
                    c.tag_lower(line); c.tag_raise(line,item)
            if s['kind'] == '電梯':
                line=c.create_line(*rot(x1,y1),*rot(x2,y2),*rot(x1,y2),*rot(x2,y1),fill=s['outline'] or '#334455')
                c.tag_lower(line); c.tag_raise(line,item)
            if s['text']:
                t = c.create_text((x1+x2)/2,(y1+y2)/2,text=s['text'],font=('Microsoft JhengHei', max(6, round(s['font']*self.scale))), width=max(1,abs(x2-x1)), angle=-s.get('angle',0))
                c.tag_lower(t)
                c.tag_raise(t, item)
        # Base image is the first canvas item: ensure shapes are above it, below graph.
        items = c.find_all()
        images = [item for item in items if c.type(item) == 'image']
        if images: c.tag_lower(images[0])
        def ordinal(n):
            suffix = 'th' if 10 <= n % 100 <= 20 else {1:'st', 2:'nd', 3:'rd'}.get(n % 10, 'th')
            return f'{n}{suffix}'
        linked = set()
        for e in self.data['edges']:
            if e['a'] in self.selected: linked.add(e['b'])
            if e['b'] in self.selected: linked.add(e['a'])
        idx = next((i for i,floor in enumerate(self.data['floors']) if floor['id']==self.floor_id), 0)
        color = COLORS[idx % len(COLORS)]
        for a in self.data['anchors']:
            if a['floor'] != self.floor_id: continue
            x,y = self.screen(a)
            bright = a['id'] in self.multi or a['id'] in linked and a['id'] not in self.selected
            if bright: c.create_oval(x-14,y-14,x+14,y+14,fill='#ffe86b',outline='#ff9800',width=2)
            fill = '#ff8b00' if a['id'] in self.selected else color
            c.create_oval(x-8,y-8,x+8,y+8,fill=fill,outline='white',width=2)
            label = f'{a["id"]} {a["name"]}' + (' 🛗' if a.get('kind')=='elevator' else '')
            c.create_text(x+11,y-12,text=label,anchor='sw',fill='#111',font=('Microsoft JhengHei',10,'bold'))

        for j in range(len(self.route)-1):
            a,b=self.anchor(self.route[j]),self.anchor(self.route[j+1])
            if a['floor']==self.floor_id and b['floor']==self.floor_id:
                x1,y1=self.screen(a); x2,y2=self.screen(b)
                self.canvas.create_line(x1,y1,x2,y2,fill='#e23434',width=3,arrow='last',arrowshape=(12,15,5))
        # Number drawable segments consecutively across all floors.
        visible_number = 0
        for j in range(len(self.route)-1):
            a,b=self.anchor(self.route[j]),self.anchor(self.route[j+1])
            if a['floor']==b['floor']:
                visible_number += 1
            if a['floor']==self.floor_id and b['floor']==self.floor_id:
                x1,y1=self.screen(a); x2,y2=self.screen(b)
                dx,dy=x2-x1,y2-y1; length=max(math.hypot(dx,dy),1)
                self.canvas.create_text(x1+dx*.3-dy/length*22,y1+dy*.3+dx/length*22,text=ordinal(visible_number),fill='#c51c32',font=('Microsoft JhengHei',11,'bold'))

    def press(self,e,n):
        self.activate(n); self.refresh()
        if self.floor_id is None:
            self.add_floor(); return
        x,y = (e.x-self.offset[0])/self.scale, (e.y-self.offset[1])/self.scale
        if self.mode:
            self.points.append((x,y))
            if len(self.points)==2:
                if self.mode=='scale': self.finish_scale()
                else: self.finish_shape()
            return
        a = self.hit(e.x,e.y)
        import time
        shape = None if a else self.shape_at(e.x,e.y)
        target = ('anchor', a['id']) if a else (('shape', id(shape)) if shape else None)
        now = time.monotonic()
        double = target is not None and self.last_press[1] == target and now - self.last_press[0] < .55
        self.last_press = (now, target)
        resize = bool(shape and abs(x-shape['x2'])*self.scale < 12 and abs(y-shape['y2'])*self.scale < 12)
        self.drag = {'a':a,'shape':shape,'resize':resize,'start':(e.x,e.y),'last':(e.x,e.y),'moved':False} if double else None
        if not target: self.box_start=(e.x,e.y)
        if a and not double: super().click(e)

    def move(self,e,n):
        if self.box_start and not self.drag and self.active==n:
            self.canvas.delete('selection_box')
            self.canvas.create_rectangle(*self.box_start,e.x,e.y,outline='#1769aa',width=2,dash=(5,3),tags='selection_box')
            return
        if not self.drag or self.active!=n: return
        if math.hypot(e.x-self.drag['start'][0],e.y-self.drag['start'][1]) < 4 and not self.drag['moved']: return
        self.drag['moved']=True
        a = self.drag['a']
        if a:
            a['x']=(e.x-self.offset[0])/self.scale; a['y']=(e.y-self.offset[1])/self.scale
        else:
            shape=self.drag['shape']; dx=(e.x-self.drag['last'][0])/self.scale; dy=(e.y-self.drag['last'][1])/self.scale
            if self.drag['resize']:
                shape['x2']=max(shape['x1']+5,shape['x2']+dx); shape['y2']=max(shape['y1']+5,shape['y2']+dy)
            else:
                for k in ('x1','x2'): shape[k]+=dx
                for k in ('y1','y2'): shape[k]+=dy
        self.drag['last']=(e.x,e.y)
        self.route=[]; self.mark(); self.draw()

    def release(self,e,n):
        if self.box_start and self.active==n:
            x0,y0=self.box_start; x1,y1=e.x,e.y
            if abs(x1-x0)>5 and abs(y1-y0)>5:
                self.multi=[a['id'] for a in self.data['anchors'] if a['floor']==self.floor_id and min(x0,x1)<=self.screen(a)[0]<=max(x0,x1) and min(y0,y1)<=self.screen(a)[1]<=max(y0,y1)]
                self.status.config(text=f'框選 {len(self.multi)} 個錨點；右鍵可複製')
                self.draw()
            else:
                self.selected=[]; self.multi=[]; self.route=[]
                self.status.config(text='已清除選取與路徑')
                self.refresh()
        self.canvas.delete('selection_box')
        self.box_start=None; self.drag=None

    def right(self,e,n):
        self.activate(n); self.refresh()
        if not self.current_floor(): return
        a=self.hit(e.x,e.y)
        menu=tk.Menu(self.root,tearoff=False)
        menu.add_command(label='在此設定一般錨點',command=lambda:self.add_anchor(e.x,e.y))
        menu.add_command(label='在此設定電梯錨點',command=lambda:self.add_anchor(e.x,e.y,'elevator'))
        if a:
            menu.add_command(label='切換一般／電梯錨點',command=lambda:self.toggle_anchor(a))
            menu.add_command(label='重新命名錨點',command=lambda:self.rename_anchor(a))
            menu.add_command(label='刪除錨點',command=lambda:self.delete_anchor(a))
        else:
            shape=self.shape_at(e.x,e.y)
            if shape:
                menu.add_command(label='編輯圖形',command=lambda:self.edit_shape(shape))
                menu.add_command(label='刪除圖形',command=lambda:self.delete_shape(shape))
        menu.add_separator()
        menu.add_command(label='複製框選錨點',command=self.copy_anchors)
        menu.add_command(label='貼上錨點',command=lambda:self.paste_anchors(e.x,e.y))
        menu.add_separator()
        menu.add_command(label='設定所選兩錨點距離',command=self.set_distance)
        menu.add_command(label='刪除所選兩錨點距離',command=self.delete_edge)
        menu.tk_popup(e.x_root,e.y_root)

    def add_anchor(self,x,y,kind='normal'):
        if not self.current_floor(): return
        aid=self.data['next_id']
        name=simpledialog.askstring('設定錨點',f'系統編號：{aid}\n錨點名稱：',initialvalue=('電梯' if kind=='elevator' else '錨點')+f' {aid}',parent=self.root)
        if not name or not name.strip(): return
        self.data['anchors'].append({'id':aid,'name':name.strip(),'floor':self.floor_id,'x':(x-self.offset[0])/self.scale,'y':(y-self.offset[1])/self.scale,'kind':kind})
        self.data['next_id']+=1; self.mark(); self.refresh()

    def toggle_anchor(self,a):
        a['kind']='normal' if a.get('kind')=='elevator' else 'elevator'
        self.route=[]; self.mark(); self.refresh()

    def start_scale(self):
        if not self.current_floor(): return
        self.mode='scale'; self.points=[]
        self.status.config(text='在目前樓層圖面依序點選比例尺的兩端；按 Esc 取消')
        self.root.bind('<Escape>', lambda e:self.cancel_mode())

    def finish_scale(self):
        (x1,y1),(x2,y2)=self.points
        pixels=math.hypot(x2-x1,y2-y1)
        if pixels<1: messagebox.showerror('比例尺','兩點距離太近。'); self.cancel_mode(); return
        meters=simpledialog.askfloat('設定比例尺','這兩點的實際距離（公尺）：',minvalue=0.000001,parent=self.root)
        if meters is not None and math.isfinite(meters):
            self.current_floor()['meters_per_unit']=meters/pixels; self.mark()
            self.status.config(text=f'比例尺已設定：{meters:g} 公尺 / {pixels:.2f} 圖面單位')
        self.cancel_mode()

    def cancel_mode(self): self.mode=None; self.points=[]

    def start_shape(self,kind):
        if not self.current_floor(): return
        self.mode=kind; self.points=[]
        self.root.bind('<Escape>', lambda e:self.cancel_mode())
        self.status.config(text=f'繪製{kind}：在目前樓層依序點選對角兩點；按 Esc 取消')

    def finish_shape(self):
        (x1,y1),(x2,y2)=self.points
        if abs(x2-x1)<2 or abs(y2-y1)<2:
            messagebox.showinfo('圖形','請選擇不同的對角點。'); self.cancel_mode(); return
        s={'kind':self.mode,'x1':min(x1,x2),'y1':min(y1,y2),'x2':max(x1,x2),'y2':max(y1,y2),'fill':'#dce8f2','outline':'#334455','width':2,'font':12,'text':'' if self.mode=='方塊／文字' else self.mode}
        self.current_floor().setdefault('shapes',[]).append(s)
        self.cancel_mode(); self.mark(); self.edit_shape(s)

    def shape_at(self,x,y):
        x=(x-self.offset[0])/self.scale; y=(y-self.offset[1])/self.scale
        for s in reversed(self.current_floor().get('shapes',[])):
            cx=(s['x1']+s['x2'])/2; cy=(s['y1']+s['y2'])/2; angle=math.radians(-s.get('angle',0))
            px=cx+(x-cx)*math.cos(angle)-(y-cy)*math.sin(angle); py=cy+(x-cx)*math.sin(angle)+(y-cy)*math.cos(angle)
            if s['x1']<=px<=s['x2'] and s['y1']<=py<=s['y2']: return s
        return None

    def edit_shape(self,s):
        win=tk.Toplevel(self.root); win.title('編輯圖形'); win.transient(self.root); win.grab_set()
        entries={}
        fields=[('文字','text'),('左上 X','x1'),('左上 Y','y1'),('寬度','w'),('高度','h'),('字體大小','font'),('邊框粗細','width'),('旋轉角度（度）','angle')]
        vals={'angle':0,**s,'w':s['x2']-s['x1'],'h':s['y2']-s['y1']}
        for row,(label,key) in enumerate(fields):
            ttk.Label(win,text=label).grid(row=row,column=0,sticky='w',padx=6,pady=3)
            entry=ttk.Entry(win); entry.insert(0,str(vals[key])); entry.grid(row=row,column=1,padx=6); entries[key]=entry
        fill=tk.StringVar(value=s['fill']); outline=tk.StringVar(value=s['outline'])
        transparent=tk.BooleanVar(value=not s['fill'])
        def toggle_fill():
            fill.set('' if transparent.get() else '#dce8f2')
        ttk.Checkbutton(win,text='透明填色',command=toggle_fill,variable=transparent).grid(row=8,column=0)
        ttk.Button(win,text='選擇填色',command=lambda:choose(fill)).grid(row=8,column=1)
        ttk.Button(win,text='選擇邊框顏色',command=lambda:choose(outline)).grid(row=9,column=1)
        ttk.Button(win,text='無邊框',command=lambda:outline.set('')).grid(row=9,column=0)
        def choose(var):
            color=colorchooser.askcolor(parent=win)[1]
            if color:
                var.set(color)
                if var is fill: transparent.set(False)
        def commit():
            try:
                x=float(entries['x1'].get()); y=float(entries['y1'].get()); w=float(entries['w'].get()); h=float(entries['h'].get()); font=int(entries['font'].get()); width=int(entries['width'].get()); angle=float(entries['angle'].get())
                if not all(math.isfinite(v) for v in (x,y,w,h,angle)) or w<=0 or h<=0 or not 1<=font<=200 or not 0<=width<=50: raise ValueError()
            except ValueError:
                messagebox.showerror('輸入錯誤','請輸入有效的座標、正寬高、字體大小 1–200 及邊框粗細 0–50。',parent=win); return
            s.update(x1=x,y1=y,x2=x+w,y2=y+h,angle=angle%360,font=font,width=width,text=entries['text'].get(),fill=fill.get(),outline=outline.get())
            self.mark(); self.refresh(); win.destroy()
        ttk.Button(win,text='確定',command=commit).grid(row=10,column=0,columnspan=2,pady=8)

    def delete_shape(self,s):
        if messagebox.askyesno('刪除圖形','確定刪除此圖形？'):
            self.current_floor()['shapes'].remove(s); self.mark(); self.refresh()

    def set_distance(self):
        if len(self.selected)!=2: messagebox.showinfo('提示','請先選取兩個錨點。'); return
        a,b=[self.anchor(i) for i in self.selected]; old=self.edge()
        scale=next((f.get('meters_per_unit') for f in self.data['floors'] if f['id']==a['floor']),None) if a['floor']==b['floor'] else None
        auto=math.hypot(a['x']-b['x'],a['y']-b['y'])*scale if scale else None
        win=tk.Toplevel(self.root); win.title('設定距離'); win.transient(self.root); win.grab_set()
        ttk.Label(win,text=f'{a["name"]}（{self.floor_name(a["floor"])}） ↔ {b["name"]}（{self.floor_name(b["floor"])}）').pack(padx=12,pady=6)
        forward_old=(old.get('reverse',old['distance']) if old and old['a']!=a['id'] else old['distance'] if old else '')
        backward_old=(old['distance'] if old and old['a']!=a['id'] else old.get('reverse',old['distance']) if old else '')
        value=tk.StringVar(value=str(forward_old))
        ttk.Label(win,text=f'{a["name"]} → {b["name"]}（公尺）').pack(); ttk.Entry(win,textvariable=value).pack(padx=10)
        directed=tk.BooleanVar(value=bool(old and 'reverse' in old))
        reverse_value=tk.StringVar(value=str(backward_old))
        ttk.Checkbutton(win,text='有方向（兩方向距離可不同）',variable=directed).pack()
        ttk.Label(win,text=f'{b["name"]} → {a["name"]}（有方向時填寫）').pack()
        ttk.Entry(win,textvariable=reverse_value).pack(padx=10)
        checked=tk.BooleanVar(value=False)
        def use_auto():
            if checked.get() and auto is not None: value.set(f'{auto:.6g}')
        ttk.Checkbutton(win,text='依此樓層比例尺填入直線距離' if auto is not None else '比例尺僅適用同樓層且需先設定',variable=checked,command=use_auto,state='normal' if auto is not None else 'disabled').pack(pady=5)
        def commit():
            try:
                d=float(value.get())
                if not math.isfinite(d) or d<=0: raise ValueError()
            except ValueError: messagebox.showerror('距離無效','請輸入有限的正數。',parent=win); return
            try:
                rev=float(reverse_value.get()) if directed.get() else d
                if not math.isfinite(rev) or rev<=0: raise ValueError()
            except ValueError: messagebox.showerror('距離無效','請輸入有效的反向距離。',parent=win); return
            if old:
                old.update(a=a['id'],b=b['id'],distance=d)
                old.pop('reverse',None)
                if directed.get(): old['reverse']=rev
            else:
                edge={'a':a['id'],'b':b['id'],'distance':d}
                if directed.get(): edge['reverse']=rev
                self.data['edges'].append(edge)
            self.route=[]; self.mark(); self.refresh(); win.destroy()
        ttk.Button(win,text='儲存距離',command=commit).pack(pady=8)

    def copy_anchors(self):
        self.clipboard_anchors = copy.deepcopy([a for a in self.data['anchors'] if a['id'] in self.multi])
        ids={a['id'] for a in self.clipboard_anchors}
        self.clipboard_edges=copy.deepcopy([e for e in self.data['edges'] if e['a'] in ids and e['b'] in ids])
        self.status.config(text=f'已複製 {len(self.clipboard_anchors)} 個錨點及 {len(self.clipboard_edges)} 條距離')

    def paste_anchors(self, x, y):
        if not self.clipboard_anchors or self.floor_id is None: return
        self.multi=[]
        mapping={}
        for original in self.clipboard_anchors:
            a=copy.deepcopy(original); a['id']=self.data['next_id']; self.data['next_id']+=1
            mapping[original['id']]=a['id']
            a['floor']=self.floor_id
            self.data['anchors'].append(a); self.multi.append(a['id'])
        for edge in self.clipboard_edges:
            e=copy.deepcopy(edge); e['a']=mapping[e['a']]; e['b']=mapping[e['b']]; self.data['edges'].append(e)
        self.mark(); self.refresh()

    def copy_scale(self):
        choices=[f for f in self.data['floors'] if f.get('meters_per_unit') and f['id']!=self.floor_id]
        if not choices or not self.current_floor():
            messagebox.showinfo('比例尺','沒有其他已設定比例尺的樓層。'); return
        win=tk.Toplevel(self.root); win.title('選擇比例尺'); win.transient(self.root)
        for f in choices:
            def apply(f=f):
                self.current_floor()['meters_per_unit']=f['meters_per_unit']; self.mark(); win.destroy()
                self.status.config(text='已套用 '+f['name']+' 的比例尺')
            ttk.Button(win,text=f['name'],command=apply).pack(fill='x',padx=10,pady=3)

    def export_floor(self):
        floor=self.current_floor()
        if not floor: return
        path=filedialog.asksaveasfilename(defaultextension='.floor',filetypes=[('樓層檔','*.floor')])
        if not path: return
        ids={a['id'] for a in self.data['anchors'] if a['floor']==floor['id']}
        try:
            with open(path,'w',encoding='utf-8') as f: json.dump({'floor':floor,'anchors':[a for a in self.data['anchors'] if a['id'] in ids],'edges':[e for e in self.data['edges'] if e['a'] in ids and e['b'] in ids]},f,ensure_ascii=False)
        except OSError as e: messagebox.showerror('匯出失敗',str(e))

    def import_floor(self):
        path=filedialog.askopenfilename(filetypes=[('樓層檔','*.floor')])
        if not path: return
        try:
            with open(path,encoding='utf-8') as f: data=json.load(f)
            floor=copy.deepcopy(data['floor']); floor['id']=max((f['id'] for f in self.data['floors']),default=0)+1; floor['name']+='（匯入）'
            anchors=[]; mapping={}; next_id=self.data['next_id']
            for old in data['anchors']:
                a=copy.deepcopy(old); mapping[a['id']]=next_id; a['id']=next_id; next_id+=1; a['floor']=floor['id']; anchors.append(a)
            edges=[{**e,'a':mapping[e['a']],'b':mapping[e['b']]} for e in data['edges']]
            self.data['floors'].append(floor); self.data['anchors'].extend(anchors); self.data['edges'].extend(edges); self.data['next_id']=next_id
            self.floor_id=floor['id']; self.panes[self.active]['floor']=floor['id']; self.mark(); self.refresh()
        except (OSError,ValueError,KeyError,TypeError) as e: messagebox.showerror('匯入失敗',str(e))

    def route_floor(self, step):
        floors = []
        for aid in self.route:
            fid = self.anchor(aid)['floor']
            if not floors or floors[-1] != fid: floors.append(fid)
        if not floors:
            messagebox.showinfo('路徑樓層', '請先計算最短路徑。'); return
        self.route_floor_index = max(0, min(len(floors)-1, self.route_floor_index + step))
        self.switch(floors[self.route_floor_index])
        self.status.config(text=f'路徑圖面 {self.route_floor_index+1}/{len(floors)}：{self.floor_name(floors[self.route_floor_index])}')

    def shortest(self):
        self.route_floor_index = 0
        if self.allow_elevator.get(): return super().shortest()
        # Only cross-floor links between two elevator anchors represent elevator travel.
        edges=self.data['edges']
        self.data['edges']=[e for e in edges if not (self.anchor(e['a'])['floor'] != self.anchor(e['b'])['floor'] and self.anchor(e['a']).get('kind')=='elevator' and self.anchor(e['b']).get('kind')=='elevator')]
        try: super().shortest()
        finally: self.data['edges']=edges; self.refresh()

    def new_project(self):
        if not self.confirm_discard(): return
        self.data={'floors':[],'anchors':[],'edges':[],'next_id':1}; self.path=None; self.floor_id=None
        self.selected=[]; self.route=[]; self.dirty=False
        for p in self.panes: p['floor']=None
        self.add_floor(); self.refresh()

    def open_project(self):
        super().open_project()
        ids=[f['id'] for f in self.data['floors']]
        self.panes[0]['floor']=self.floor_id
        self.panes[1]['floor']=next((i for i in ids if i!=self.floor_id),None)
        self.active=0; self.refresh()

if __name__=='__main__':
    root=tk.Tk(); EnhancedMap(root); root.mainloop()
