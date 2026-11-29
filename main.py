# -*- coding: utf-8 -*-
"""Central de Organização Mobile - adaptação Android offline da versão PC."""
import os, sqlite3, json, calendar, shutil, csv
from datetime import date, datetime, timedelta
from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup
from kivy.uix.widget import Widget
from kivy.graphics import Color, RoundedRectangle, Rectangle
from kivy.core.image import Image as CoreImage
from kivy.uix.filechooser import FileChooserListView
try:
    from plyer import filechooser as android_filechooser
except Exception:
    android_filechooser = None
try:
    from plyer import notification as android_notification
except Exception:
    android_notification = None

BG='#F5F6FB'; CARD='#FFFFFF'; INK='#24263A'; MUTED='#777B91'; PURPLE='#6256D9'; PALE='#EFEDFF'; LINE='#E6E8F0'
THEMES = {
 'Padrão': {'BG':'#F4F6FA','CARD':'#FFFFFF','INK':'#202638','MUTED':'#687386','PURPLE':'#536DFE','PALE':'#E9EDFF','LINE':'#E3E7EF','GREEN':'#238B65','AMBER':'#B7791F','RED':'#D9534F','BLUE':'#3977C8','SOFT':'#F0F2F8'},
 'Anime': {'BG':'#F2F0FF','CARD':'#FFFFFF','INK':'#252343','MUTED':'#77739B','PURPLE':'#7655D9','PALE':'#EEE8FF','LINE':'#DED8F5','GREEN':'#279B83','AMBER':'#D28A35','RED':'#D65B83','BLUE':'#4D7EDB','SOFT':'#F0ECFF'},
 'Hello Kitty': {'BG':'#FFF1F6','CARD':'#FFFFFF','INK':'#4A2638','MUTED':'#9A7185','PURPLE':'#E85B91','PALE':'#FFE1ED','LINE':'#F7D2E1','GREEN':'#399B78','AMBER':'#D18A45','RED':'#D94D70','BLUE':'#7198D5','SOFT':'#FFF0F5'},
 'Escuro': {'BG':'#171824','CARD':'#242638','INK':'#F1F0FA','MUTED':'#B0AEC5','PURPLE':'#A99AFB','PALE':'#34304D','LINE':'#3A3C50','GREEN':'#69C6A2','AMBER':'#E8B96B','RED':'#F08A9D','BLUE':'#83AEEF','SOFT':'#303246'}
}
GREEN='#218765'; AMBER='#B7791F'; RED='#C65365'; BLUE='#3977C8'; SOFT='#F0F2F8'
STATUS_TASK=['Pendente','Em andamento','Concluída','Cancelada']
STATUS_EVENT=['Pendente','Em Progresso','Concluído','Não Realizado']
PRIORIDADES=['Baixa','Média','Alta','Urgente']
CATEGORIAS=['Pessoal','Estudos','Trabalho','Saúde','Lazer','Família','Outro']
MESES=['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro']
DIAS=['Seg','Ter','Qua','Qui','Sex','Sáb','Dom']

def rgba(v): return get_color_from_hex(v)
def stamp(): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def dbr(s):
    if not s: return ''
    try: return date.fromisoformat(str(s)[:10]).strftime('%d/%m/%Y')
    except Exception: return str(s)

class AgendaAndroid(App):
    def build(self):
        self.title='Central de Organização'
        Window.clearcolor=rgba(BG)
        self.data_dir=self.user_data_dir
        self.settings_path=os.path.join(self.data_dir,'personalizacao.json')
        self.settings=self.load_settings()
        self.apply_palette(self.settings.get('theme','Padrão'))
        self.db_path=os.path.join(self.data_dir,'agenda.db')
        self.db=sqlite3.connect(self.db_path); self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.create_schema()
        self._reminder_event = Clock.schedule_interval(self.check_event_reminders, 1)
        self.page='Início'; self.selected=date.today(); self.month=date.today().replace(day=1); self.folder_filter=None
        self.rootbox=BoxLayout(orientation='vertical',padding=(dp(12),dp(8),dp(12),dp(6)),spacing=dp(7))
        with self.rootbox.canvas.before:
            self.root_bg_color=Color(*rgba(BG))
            self.root_bg=Rectangle(pos=self.rootbox.pos,size=self.rootbox.size)
            self.wallpaper_color=Color(1,1,1,0)
            self.wallpaper_rect=Rectangle(pos=self.rootbox.pos,size=self.rootbox.size)
        self.rootbox.bind(pos=self._sync_background,size=self._sync_background)
        self.load_wallpaper()
        self.maincol=BoxLayout(orientation='vertical',spacing=dp(7))
        self.top=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(8),padding=(dp(2),0))
        self.brand=Label(text='Central de Organização',font_size=dp(18),bold=True,color=rgba(INK),halign='left',valign='middle')
        self.brand.bind(size=lambda w,s:setattr(w,'text_size',s)); self.top.add_widget(self.brand)
        self.top.add_widget(self.button('⌕ Buscar',self.page_search,height=38))
        self.maincol.add_widget(self.top)
        self.content=BoxLayout(orientation='vertical',spacing=dp(6)); self.maincol.add_widget(self.content)
        self.nav=GridLayout(cols=5,size_hint_y=None,height=dp(52),spacing=dp(4))
        for name,ico in [('Início','⌂'),('Pastas','▣'),('Demandas','✓'),('Agenda','▦'),('Mais','•••')]:
            self.nav.add_widget(self.nav_button(ico+'\n'+name,name))
        self._landscape=False
        self._adapt_layout()
        Window.bind(size=lambda *_: Clock.schedule_once(lambda __: self._adapt_layout(), 0))
        self.show_page('Início')
        return self.rootbox

    def create_schema(self):
        # Compatibilidade com o banco da primeira versão mobile (events com colunas diferentes).
        cols=[r[1] for r in self.db.execute('PRAGMA table_info(events)').fetchall()]
        if cols and 'event_date' not in cols and 'day' in cols:
            self.db.execute('ALTER TABLE events RENAME TO events_mobile_old')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS folders(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,description TEXT DEFAULT '',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT,folder_id INTEGER,title TEXT NOT NULL,content TEXT DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,FOREIGN KEY(folder_id) REFERENCES folders(id) ON DELETE SET NULL);
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,folder_id INTEGER,title TEXT NOT NULL,description TEXT DEFAULT '',due_date TEXT,status TEXT NOT NULL DEFAULT 'Pendente',priority TEXT NOT NULL DEFAULT 'Média',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,FOREIGN KEY(folder_id) REFERENCES folders(id) ON DELETE SET NULL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,folder_id INTEGER,title TEXT NOT NULL,description TEXT DEFAULT '',event_date TEXT NOT NULL,event_time TEXT DEFAULT '',location TEXT DEFAULT '',created_at TEXT NOT NULL,FOREIGN KEY(folder_id) REFERENCES folders(id) ON DELETE SET NULL);
        CREATE TABLE IF NOT EXISTS attachments(id INTEGER PRIMARY KEY AUTOINCREMENT,folder_id INTEGER,file_name TEXT NOT NULL,stored_path TEXT DEFAULT '',added_at TEXT NOT NULL,FOREIGN KEY(folder_id) REFERENCES folders(id) ON DELETE SET NULL);
        ''')
        event_cols={r[1] for r in self.db.execute('PRAGMA table_info(events)').fetchall()}
        if 'reminder_minutes' not in event_cols: self.db.execute('ALTER TABLE events ADD COLUMN reminder_minutes INTEGER NOT NULL DEFAULT 0')
        if 'reminder_sent_for' not in event_cols: self.db.execute('ALTER TABLE events ADD COLUMN reminder_sent_for TEXT DEFAULT NULL')
        if 'exact_alarm' not in event_cols: self.db.execute('ALTER TABLE events ADD COLUMN exact_alarm INTEGER NOT NULL DEFAULT 0')
        if 'exact_alarm_sent_for' not in event_cols: self.db.execute('ALTER TABLE events ADD COLUMN exact_alarm_sent_for TEXT DEFAULT NULL')
        old=self.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='events_mobile_old'").fetchone()
        if old:
            for r in self.db.execute('SELECT * FROM events_mobile_old').fetchall():
                self.db.execute('INSERT INTO events(title,description,event_date,event_time,location,created_at) VALUES(?,?,?,?,?,?)',
                    (r['title'],r['description'],r['day'],r['time'],r['place'],stamp()))
            self.db.execute('DROP TABLE events_mobile_old')
        self.db.commit()

    def _adapt_layout(self):
        if not hasattr(self,'maincol') or not hasattr(self,'nav'): return
        landscape = Window.width > Window.height
        self.rootbox.clear_widgets()
        if landscape:
            self.rootbox.orientation='horizontal'
            self.rootbox.padding=(dp(8),dp(6),dp(8),dp(6))
            self.maincol.size_hint=(1,1)
            self.nav.cols=1; self.nav.size_hint=(None,1); self.nav.width=dp(78); self.nav.height=None
            self.nav.spacing=dp(4)
            for child in self.nav.children: child.height=dp(58); child.size_hint_y=None; child.font_size=dp(9)
            self.rootbox.add_widget(self.nav); self.rootbox.add_widget(self.maincol)
        else:
            self.rootbox.orientation='vertical'
            self.rootbox.padding=(dp(10),dp(6),dp(10),dp(5))
            self.maincol.size_hint=(1,1)
            self.nav.cols=5; self.nav.size_hint=(1,None); self.nav.height=dp(52); self.nav.width=None
            self.nav.spacing=dp(4)
            for child in self.nav.children: child.size_hint_y=1; child.height=None; child.font_size=dp(10)
            self.rootbox.add_widget(self.maincol); self.rootbox.add_widget(self.nav)

    def nav_button(self,text,page):
        b=Button(text=text,background_normal='',background_down='',background_color=rgba(PALE if self.page==page else CARD),color=rgba(PURPLE if self.page==page else MUTED),font_size=dp(10),bold=self.page==page)
        b.bind(on_release=lambda *_:self.show_page(page)); return b
    def label(self,text,size=13,color=INK,bold=False,**kw):
        w=Label(text=str(text),font_size=dp(size),color=rgba(color),bold=bold,halign=kw.get('halign','left'),valign=kw.get('valign','middle'),size_hint_y=None,height=dp(kw.get('height',max(24,size*1.65))))
        w.bind(size=lambda x,s:setattr(x,'text_size',(s[0],None)))
        return w
    def button(self,text,fn,primary=False,height=42):
        b=Button(text=text,size_hint_y=None,height=dp(height),background_normal='',background_down='',background_color=rgba(PURPLE if primary else SOFT),color=rgba('#FFFFFF' if primary else INK),font_size=dp(12),bold=primary)
        b.bind(on_release=lambda *_:fn()); return b
    def card(self,vertical=True,pad=11):
        b=BoxLayout(orientation='vertical' if vertical else 'horizontal',size_hint_y=None,padding=dp(pad),spacing=dp(5))
        b.bind(minimum_height=b.setter('height'))
        with b.canvas.before:
            Color(*rgba(CARD)); b._bg=RoundedRectangle(pos=b.pos,size=b.size,radius=[dp(13)])
        b.bind(pos=lambda w,v:setattr(w._bg,'pos',v),size=lambda w,v:setattr(w._bg,'size',v))
        return b
    def scroll(self):
        box=GridLayout(cols=1,spacing=dp(8),size_hint_y=None,padding=(0,dp(2)))
        box.bind(minimum_height=box.setter('height'))
        sc=ScrollView(do_scroll_x=False); sc.add_widget(box); self.content.add_widget(sc); return box
    def heading(self,text,sub=None):
        self.content.add_widget(self.label(text,19,INK,True,height=31))
        if sub: self.content.add_widget(self.label(sub,11,MUTED,height=22))
    def show_page(self,page):
        self.folder_filter=None
        self.page=page; self.content.clear_widgets(); self.nav.clear_widgets()
        for name,ico in [('Início','⌂'),('Pastas','▣'),('Demandas','✓'),('Agenda','▦'),('Mais','•••')]: self.nav.add_widget(self.nav_button(ico+'\n'+name,name))
        self.brand.text='✦  '+('Central de Organização' if page=='Início' else page)
        self._adapt_layout()
        {'Início':self.page_home,'Pastas':self.page_folders,'Demandas':self.page_tasks,'Agenda':self.page_events,'Mais':self.page_more}.get(page,self.page_home)()

    def page_home(self):
        today=date.today()
        total=self.db.execute("SELECT COUNT(*) FROM tasks WHERE status NOT IN ('Concluída','Cancelada')").fetchone()[0]
        overdue_count=self.db.execute("SELECT COUNT(*) FROM tasks WHERE due_date<? AND status NOT IN ('Concluída','Cancelada')",(today.isoformat(),)).fetchone()[0]
        ev=self.db.execute('SELECT COUNT(*) FROM events WHERE event_date>=?',(today.isoformat(),)).fetchone()[0]
        notes=self.db.execute('SELECT COUNT(*) FROM notes').fetchone()[0]
        folders=self.db.execute('SELECT COUNT(*) FROM folders').fetchone()[0]
        self.heading('Central de Organização',f'{DIAS[today.weekday()]}, {today.strftime("%d/%m/%Y")}  •  Tudo organizado em um só lugar')
        quick=GridLayout(cols=2,size_hint_y=None,height=dp(94),spacing=dp(8))
        quick.add_widget(self.button('+ Demanda',lambda:self.task_form(),True,46))
        quick.add_widget(self.button('+ Compromisso',lambda:self.event_form(),False,46))
        self.content.add_widget(quick)
        stats=GridLayout(cols=2,size_hint_y=None,height=dp(142),spacing=dp(8))
        for n,t,c in [(str(total),'Demandas abertas',PURPLE),(str(ev),'Próximos compromissos',BLUE),(str(notes),'Anotações',GREEN),(str(folders),'Pastas',AMBER)]:
            x=self.card(pad=13); x.add_widget(self.label(n,23,c,True)); x.add_widget(self.label(t,10,MUTED)); stats.add_widget(x)
        self.content.add_widget(stats)
        self.content.add_widget(self.label('Visão geral',15,INK,True,height=28))
        box=self.scroll()
        if overdue_count:
            c=self.card(); c.add_widget(self.label(f'⚠  {overdue_count} demanda(s) precisam de atenção',13,RED,True))
            for r in self.db.execute("SELECT title,due_date FROM tasks WHERE due_date<? AND status NOT IN ('Concluída','Cancelada') ORDER BY due_date LIMIT 4",(today.isoformat(),)).fetchall():
                c.add_widget(self.label(f'• {r["title"]}  —  prazo {dbr(r["due_date"])}',11,INK))
            box.add_widget(c)
        upcoming=self.db.execute("SELECT * FROM events WHERE event_date>=? ORDER BY event_date,event_time LIMIT 6",(today.isoformat(),)).fetchall()
        if upcoming:
            c=self.card(); c.add_widget(self.label('PRÓXIMOS COMPROMISSOS',10,MUTED,True))
            for r in upcoming:
                c.add_widget(self.label(f'{dbr(r["event_date"])}  {r["event_time"] or ""}  •  {r["title"]}',12,INK,True))
                if r['location']: c.add_widget(self.label(r['location'],10,MUTED))
            box.add_widget(c)
        tasks=self.db.execute("SELECT * FROM tasks WHERE status NOT IN ('Concluída','Cancelada') ORDER BY CASE priority WHEN 'Urgente' THEN 0 WHEN 'Alta' THEN 1 ELSE 2 END,due_date LIMIT 5").fetchall()
        if tasks:
            c=self.card(); c.add_widget(self.label('DEMANDAS EM ABERTO',10,MUTED,True))
            for r in tasks:c.add_widget(self.label(f'• {r["title"]}  ·  {r["priority"]}  ·  {dbr(r["due_date"]) or "Sem prazo"}',11,INK))
            box.add_widget(c)
        if not upcoming and not tasks and not overdue_count:
            box.add_widget(self.empty('Tudo em dia. Use os atalhos acima para adicionar algo novo.'))
        c=self.card(); c.add_widget(self.label('Acesso rápido',13,INK,True))
        a=GridLayout(cols=2,size_hint_y=None,height=dp(82),spacing=dp(6))
        a.add_widget(self.button('Pastas',lambda:self.show_page('Pastas'))); a.add_widget(self.button('Anotações',self.page_notes))
        a.add_widget(self.button('Buscar em tudo',self.page_search)); a.add_widget(self.button('Backup',self.page_backup))
        c.add_widget(a); box.add_widget(c)

    def folder_rows(self): return self.db.execute('SELECT * FROM folders ORDER BY name COLLATE NOCASE').fetchall()
    def folder_choices(self): return ['Sem pasta']+[f'{r["id"]} - {r["name"]}' for r in self.folder_rows()]
    def folder_choice(self,fid):
        if not fid:return 'Sem pasta'
        r=self.db.execute('SELECT id,name FROM folders WHERE id=?',(fid,)).fetchone()
        return f'{r["id"]} - {r["name"]}' if r else 'Sem pasta'
    def folder_id(self,value):
        try: return int(value.split(' - ',1)[0]) if value and value!='Sem pasta' else None
        except: return None
    def folder_name(self,fid):
        if not fid:return 'Sem pasta'
        r=self.db.execute('SELECT name FROM folders WHERE id=?',(fid,)).fetchone(); return r['name'] if r else 'Sem pasta'
    def page_folders(self):
        self.heading('Pastas','Separe seus projetos, estudos e assuntos em espaços próprios.')
        self.content.add_widget(self.button('+ Criar pasta',lambda:self.folder_form(),True))
        box=self.scroll(); rows=self.folder_rows()
        if not rows: box.add_widget(self.empty('Nenhuma pasta criada ainda.'))
        for r in rows:
            c=self.card(); c.add_widget(self.label(r['name'],15,INK,True))
            if r['description']: c.add_widget(self.label(r['description'],11,MUTED))
            counts=[]
            for table in ('notes','tasks','events','attachments'):
                counts.append(self.db.execute(f'SELECT COUNT(*) FROM {table} WHERE folder_id=?',(r['id'],)).fetchone()[0])
            c.add_widget(self.label(f'{counts[1]} demandas  •  {counts[0]} anotações  •  {counts[2]} compromissos  •  {counts[3]} anexos',10,MUTED))
            actions=GridLayout(cols=3,size_hint_y=None,height=dp(36),spacing=dp(5))
            actions.add_widget(self.button('Abrir',lambda x=r:self.open_folder(x['id']))); actions.add_widget(self.button('Editar',lambda x=r:self.folder_form(x))); actions.add_widget(self.button('Excluir',lambda x=r:self.confirm_delete('folders',x['id'],x['name'])))
            c.add_widget(actions); box.add_widget(c)
    def open_folder(self,fid):
        self.show_page('Mais'); self.folder_filter=fid; self.page_folder_detail(fid)
    def page_folder_detail(self,fid):
        self.content.clear_widgets(); r=self.db.execute('SELECT * FROM folders WHERE id=?',(fid,)).fetchone()
        if not r: self.show_page('Pastas'); return
        self.heading(r['name'],r['description'] or 'Espaço de trabalho desta pasta')
        self.content.add_widget(self.button('‹ Voltar às pastas',lambda:self.show_page('Pastas')))
        actions=GridLayout(cols=2,size_hint_y=None,height=dp(92),spacing=dp(7))
        actions.add_widget(self.button('+ Demanda',lambda:self.task_form(folder_id=fid),True))
        actions.add_widget(self.button('+ Anotação',lambda:self.note_form(folder_id=fid)))
        actions.add_widget(self.button('+ Compromisso',lambda:self.event_form(folder_id=fid)))
        actions.add_widget(self.button('+ Anexo',lambda:self.pick_attachment_file(folder_id)))
        self.content.add_widget(actions)
        self.content.add_widget(self.button('Registrar caminho de anexo manualmente',lambda:self.attachment_form(folder_id)))
        box=self.scroll()
        sections=[('tasks','Demandas'),('notes','Anotações'),('events','Compromissos'),('attachments','Anexos')]
        for table,title in sections:
            rows=self.db.execute(f'SELECT * FROM {table} WHERE folder_id=? ORDER BY id DESC LIMIT 100',(fid,)).fetchall()
            head=BoxLayout(size_hint_y=None,height=dp(32),spacing=dp(6))
            head.add_widget(self.label(f'{title}  ({len(rows)})',14,PURPLE,True))
            box.add_widget(head)
            if not rows:
                box.add_widget(self.label(f'Nenhum item em {title.lower()}.',10,MUTED,height=24)); continue
            for item in rows:
                c=self.card(pad=10)
                name=item['title'] if table!='attachments' else item['file_name']
                c.add_widget(self.label(name,13,INK,True))
                if table=='tasks': detail=f'{item["status"]}  •  {item["priority"]}  •  Prazo: {dbr(item["due_date"]) or "Sem prazo"}'
                elif table=='events': detail=f'{dbr(item["event_date"])}  •  {item["event_time"] or "Sem horário"}  •  {item["location"] or "Sem local"}'
                elif table=='notes': detail=(item['content'] or '')[:150]
                else: detail=item['stored_path'] or 'Caminho não informado'
                c.add_widget(self.label(detail,10,MUTED))
                if table=='tasks':
                    a=GridLayout(cols=3,size_hint_y=None,height=dp(34),spacing=dp(5))
                    a.add_widget(self.button('Editar',lambda x=item:self.task_form(x)))
                    a.add_widget(self.button('Concluir',lambda x=item:self.complete_task_from_folder(x['id'],fid)))
                    a.add_widget(self.button('Excluir',lambda x=item:self.delete_from_folder('tasks',x['id'],x['title'],fid)))
                elif table=='notes':
                    a=GridLayout(cols=2,size_hint_y=None,height=dp(34),spacing=dp(5))
                    a.add_widget(self.button('Editar',lambda x=item:self.note_form(x,folder_id=fid)))
                    a.add_widget(self.button('Excluir',lambda x=item:self.delete_from_folder('notes',x['id'],x['title'],fid)))
                elif table=='events':
                    a=GridLayout(cols=2,size_hint_y=None,height=dp(34),spacing=dp(5))
                    a.add_widget(self.button('Editar',lambda x=item:self.event_form(x,folder_id=fid)))
                    a.add_widget(self.button('Excluir',lambda x=item:self.delete_from_folder('events',x['id'],x['title'],fid)))
                else:
                    a=GridLayout(cols=1,size_hint_y=None,height=dp(34),spacing=dp(5))
                    a.add_widget(self.button('Excluir registro',lambda x=item:self.delete_from_folder('attachments',x['id'],x['file_name'],fid)))
                c.add_widget(a); box.add_widget(c)

    def complete_task_from_folder(self,tid,fid):
        self.db.execute("UPDATE tasks SET status='Concluída',updated_at=? WHERE id=?",(stamp(),tid)); self.db.commit(); self.page_folder_detail(fid)

    def delete_from_folder(self,table,rid,name,fid):
        wrap=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(10)); wrap.add_widget(self.label(f'Excluir "{name}"?',13,INK,True))
        a=GridLayout(cols=2,size_hint_y=None,height=dp(42),spacing=dp(8)); wrap.add_widget(a)
        pop=Popup(title='Confirmar exclusão',content=wrap,size_hint=(.86,.28)); a.add_widget(self.button('Cancelar',pop.dismiss))
        def yes():
            self.db.execute(f'DELETE FROM {table} WHERE id=?',(rid,)); self.db.commit(); pop.dismiss(); self.page_folder_detail(fid)
        a.add_widget(self.button('Excluir',yes,True)); pop.open()

    def page_search(self):
        self.folder_filter=None
        self.page='Busca'; self.brand.text='Busca inteligente'; self.content.clear_widgets(); self.heading('Busca inteligente','Encontre pastas, demandas, anotações e compromissos em um só lugar.')
        field=TextInput(hint_text='Ex.: prova de história, amanhã, reunião...',multiline=False,size_hint_y=None,height=dp(46),background_color=rgba(CARD),foreground_color=rgba(INK),padding=dp(11),font_size=dp(14))
        self.content.add_widget(field)
        self.content.add_widget(self.label('Dica: tente buscar por título, conteúdo, pasta, local, status ou data (hoje, amanhã e DD/MM/AAAA).',10,MUTED,height=38))
        box=self.scroll(); self.search_results=box
        field.bind(text=lambda *_:self.render_global_search(field.text,box))
        self.render_global_search('',box)

    def render_global_search(self,query,box):
        box.clear_widgets(); q=(query or '').strip().lower()
        if not q:
            box.add_widget(self.empty('Comece digitando para pesquisar em toda a Central.'))
            return
        today=date.today(); date_terms=[]
        if 'hoje' in q: date_terms.append(today.isoformat())
        if 'amanha' in q or 'amanhã' in q: date_terms.append((today+timedelta(days=1)).isoformat())
        if 'ontem' in q: date_terms.append((today-timedelta(days=1)).isoformat())
        import re
        for m in re.findall(r'\b(\d{2})/(\d{2})/(\d{4})\b',q):
            try:date_terms.append(date(int(m[2]),int(m[1]),int(m[0])).isoformat())
            except ValueError:pass
        terms=[x for x in re.split(r'[^\wáàâãéêíóôõúç]+',q) if x and x not in ('hoje','amanha','amanhã','ontem','de','da','do','das','dos','em','para','com')]
        results=[]
        for r in self.db.execute('SELECT * FROM folders').fetchall():
            hay=(r['name']+' '+(r['description'] or '')+' pasta').lower()
            if terms and all(t in hay for t in terms):results.append(('Pasta',r['name'],r['description'] or 'Abrir pasta',lambda x=r:self.open_folder(x['id'])))
        for r in self.db.execute('SELECT * FROM tasks').fetchall():
            hay=(r['title']+' '+(r['description'] or '')+' '+self.folder_name(r['folder_id'])+' '+r['status']+' '+r['priority']).lower()
            date_ok=not date_terms or r['due_date'] in date_terms
            if date_ok and all(t in hay or t in (r['due_date'] or '') for t in terms):results.append(('Demanda',r['title'],f'{r["status"]} • {r["priority"]} • {dbr(r["due_date"]) or "Sem prazo"} • {self.folder_name(r["folder_id"])}',lambda x=r:self.task_form(x)))
        for r in self.db.execute('SELECT * FROM notes').fetchall():
            hay=(r['title']+' '+(r['content'] or '')+' '+self.folder_name(r['folder_id'])).lower()
            if terms and all(t in hay for t in terms):results.append(('Anotação',r['title'],(r['content'] or '')[:120]+' • '+self.folder_name(r['folder_id']),lambda x=r:self.note_form(x)))
        for r in self.db.execute('SELECT * FROM events').fetchall():
            hay=(r['title']+' '+(r['description'] or '')+' '+(r['location'] or '')+' '+self.folder_name(r['folder_id'])).lower()
            date_ok=not date_terms or r['event_date'] in date_terms
            if date_ok and all(t in hay or t in r['event_date'] for t in terms):results.append(('Compromisso',r['title'],f'{dbr(r["event_date"])} • {r["event_time"] or "Sem horário"} • {r["location"] or "Sem local"}',lambda x=r:self.event_form(x)))
        if not results:box.add_widget(self.empty('Nenhum resultado. Tente outro termo ou uma data diferente.'))
        else:
            box.add_widget(self.label(f'{len(results)} resultado(s)',11,MUTED,True,height=24))
            for typ,title,detail,fn in results[:100]:
                c=self.card(pad=10); c.add_widget(self.label(f'{typ.upper()}  ·  {title}',12,PURPLE,True)); c.add_widget(self.label(detail,10,MUTED)); c.add_widget(self.button('Abrir',fn)); box.add_widget(c)

    def page_tasks(self):
        self.heading('Demandas','Acompanhe prazos, prioridades e o que falta concluir.')
        self.content.add_widget(self.button('+ Nova demanda',lambda:self.task_form(),True))
        self.search=TextInput(hint_text='Buscar demanda...',multiline=False,size_hint_y=None,height=dp(42),background_color=rgba(CARD),foreground_color=rgba(INK),padding=dp(10)); self.content.add_widget(self.search)
        self.task_filter=Spinner(text='Todos os status',values=['Todos os status']+STATUS_TASK,size_hint_y=None,height=dp(40),background_color=rgba(PALE),color=rgba(INK)); self.content.add_widget(self.task_filter)
        box=self.scroll(); self.task_list=box; self.search.bind(text=lambda *_:self.render_tasks()); self.task_filter.bind(text=lambda *_:self.render_tasks()); self.render_tasks()
    def render_tasks(self):
        if not hasattr(self,'task_list'):return
        box=self.task_list; box.clear_widgets(); q=self.search.text.lower()
        rows=self.db.execute('SELECT * FROM tasks ORDER BY CASE status WHEN "Concluída" THEN 2 WHEN "Cancelada" THEN 3 ELSE 0 END, CASE priority WHEN "Urgente" THEN 0 WHEN "Alta" THEN 1 WHEN "Média" THEN 2 ELSE 3 END, due_date').fetchall()
        rows=[r for r in rows if q in (r['title']+' '+r['description']+' '+self.folder_name(r['folder_id'])).lower() and (self.task_filter.text=='Todos os status' or r['status']==self.task_filter.text)]
        if not rows:box.add_widget(self.empty('Nenhuma demanda encontrada.'))
        for r in rows:
            color=GREEN if r['status']=='Concluída' else RED if r['due_date'] and r['due_date']<date.today().isoformat() and r['status'] not in ('Cancelada',) else AMBER if r['priority'] in ('Alta','Urgente') else BLUE
            c=self.card(); c.add_widget(self.label(r['title'],14,INK,True)); c.add_widget(self.label(f'{r["status"]}  •  {r["priority"]}  •  Prazo: {dbr(r["due_date"]) or "Sem prazo"}',10,color,True)); c.add_widget(self.label(f'Pasta: {self.folder_name(r["folder_id"])}',10,MUTED))
            if r['description']:c.add_widget(self.label(r['description'],11,MUTED))
            a=GridLayout(cols=3,size_hint_y=None,height=dp(36),spacing=dp(5)); a.add_widget(self.button('Editar',lambda x=r:self.task_form(x))); a.add_widget(self.button('Concluir',lambda x=r:self.complete_task(x['id']))); a.add_widget(self.button('Excluir',lambda x=r:self.confirm_delete('tasks',x['id'],x['title']))); c.add_widget(a); box.add_widget(c)

    def page_events(self):
        self.heading('Agenda','Calendário e compromissos, organizados por dia.')
        self.content.add_widget(self.button('+ Novo compromisso',lambda:self.event_form(),True))
        nav=GridLayout(cols=4,size_hint_y=None,height=dp(40),spacing=dp(5)); nav.add_widget(self.button('‹',lambda:self.month_shift(-1))); self.month_lbl=self.label('',13,PURPLE,True); nav.add_widget(self.month_lbl); nav.add_widget(self.button('›',lambda:self.month_shift(1))); nav.add_widget(self.button('Hoje',self.today)); self.content.add_widget(nav)
        self.cal=GridLayout(cols=7,size_hint_y=None,spacing=dp(3)); self.cal.bind(minimum_height=self.cal.setter('height')); self.content.add_widget(self.cal); self.draw_calendar()
        self.day_title=self.label('',14,INK,True,height=30); self.content.add_widget(self.day_title)
        self.event_list=self.scroll(); self.render_events()
    def month_shift(self,n):
        m=self.month.month-1+n; self.month=date(self.month.year+m//12,m%12+1,1); self.draw_calendar()
    def today(self):self.selected=date.today();self.month=self.selected.replace(day=1);self.draw_calendar();self.render_events()
    def draw_calendar(self):
        self.cal.clear_widgets(); self.month_lbl.text=f'{MESES[self.month.month-1].capitalize()} {self.month.year}'
        for d in DIAS:self.cal.add_widget(self.label(d,9,MUTED,True,height=22))
        for week in calendar.monthcalendar(self.month.year,self.month.month):
            for n in week:
                if not n:self.cal.add_widget(Widget(size_hint_y=None,height=dp(36)));continue
                dt=date(self.month.year,self.month.month,n); exists=self.db.execute('SELECT 1 FROM events WHERE event_date=? LIMIT 1',(dt.isoformat(),)).fetchone()
                b=Button(text=str(n)+(' •' if exists else ''),size_hint_y=None,height=dp(36),background_normal='',background_color=rgba(PURPLE if dt==self.selected else PALE if exists else CARD),color=rgba('#FFFFFF' if dt==self.selected else INK),font_size=dp(11),bold=bool(exists)); b.bind(on_release=lambda _,x=dt:self.select_date(x)); self.cal.add_widget(b)
    def select_date(self,dt):self.selected=dt;self.draw_calendar();self.render_events()
    def render_events(self):
        if not hasattr(self,'event_list'):return
        self.event_list.clear_widgets(); self.day_title.text=f'Compromissos de {dbr(self.selected.isoformat())}'
        rows=self.db.execute('SELECT * FROM events WHERE event_date=? ORDER BY event_time',(self.selected.isoformat(),)).fetchall()
        if not rows:self.event_list.add_widget(self.empty('Nenhum compromisso neste dia.'))
        for r in rows:
            c=self.card(); c.add_widget(self.label(f'{r["event_time"] or "Sem horário"}  •  {r["title"]}',13,INK,True)); c.add_widget(self.label(f'{r["location"] or "Sem local"}  •  {self.folder_name(r["folder_id"])}',10,MUTED));
            if r['description']:c.add_widget(self.label(r['description'],11,MUTED))
            alarm_bits=[]
            if r['exact_alarm']: alarm_bits.append('no horário exato')
            if r['reminder_minutes']: alarm_bits.append(f'{r["reminder_minutes"]} min antes')
            if alarm_bits: c.add_widget(self.label('⏰ '+ ' + '.join(alarm_bits),10,PURPLE,True))
            a=GridLayout(cols=2,size_hint_y=None,height=dp(36),spacing=dp(5)); a.add_widget(self.button('Editar',lambda x=r:self.event_form(x))); a.add_widget(self.button('Excluir',lambda x=r:self.confirm_delete('events',x['id'],x['title']))); c.add_widget(a); self.event_list.add_widget(c)

    def page_more(self):
        self.heading('Mais ferramentas','Anotações, histórico, anexos e cópias de segurança.')
        box=self.scroll()
        for title,desc,fn in [('Busca inteligente','Pesquise em todos os registros da Central',self.page_search),('Anotações','Ideias, lembretes e textos importantes',self.page_notes),('Histórico','Atividades recentes da sua organização',self.page_history),('Anexos','Registrar arquivos relacionados às pastas',self.page_attachments),('Personalização','Temas, wallpaper e aparência do aplicativo',self.page_settings),('Backup e restauração','Exporte, proteja e recupere seus dados offline',self.page_backup)]:
            c=self.card(); c.add_widget(self.label(title,14,INK,True)); c.add_widget(self.label(desc,10,MUTED)); c.add_widget(self.button('Abrir',fn)); box.add_widget(c)
    def page_notes(self):
        self.content.clear_widgets(); self.heading('Anotações','Guarde informações e consulte quando precisar.'); self.content.add_widget(self.button('+ Nova anotação',lambda:self.note_form(),True)); box=self.scroll()
        for r in self.db.execute('SELECT * FROM notes ORDER BY updated_at DESC').fetchall():
            c=self.card(); c.add_widget(self.label(r['title'],14,INK,True)); c.add_widget(self.label('Pasta: '+self.folder_name(r['folder_id']),10,MUTED)); c.add_widget(self.label(r['content'][:180],11,MUTED)); a=GridLayout(cols=2,size_hint_y=None,height=dp(36),spacing=dp(5)); a.add_widget(self.button('Editar',lambda x=r:self.note_form(x))); a.add_widget(self.button('Excluir',lambda x=r:self.confirm_delete('notes',x['id'],x['title']))); c.add_widget(a); box.add_widget(c)
    def page_history(self):
        self.content.clear_widgets(); self.heading('Histórico','Registros recentes de demandas, anotações e eventos.'); box=self.scroll(); rows=[]
        for table,typ,dtcol in [('tasks','Demanda','updated_at'),('notes','Anotação','updated_at'),('events','Compromisso','event_date')]:
            for r in self.db.execute(f'SELECT title,{dtcol} AS dt FROM {table}').fetchall():rows.append((r['dt'] or '',typ,r['title']))
        for dt,typ,title in sorted(rows,reverse=True)[:100]:
            c=self.card(); c.add_widget(self.label(title,13,INK,True)); c.add_widget(self.label(f'{typ}  •  {dbr(dt)}',10,MUTED)); box.add_widget(c)
        if not rows:box.add_widget(self.empty('Seu histórico aparecerá aqui.'))
    def page_attachments(self):
        self.content.clear_widgets(); self.heading('Anexos','Registre arquivos e seus caminhos para encontrá-los depois.'); self.content.add_widget(self.button('+ Selecionar arquivo do aparelho',lambda:self.pick_attachment_file(),True)); self.content.add_widget(self.button('Registrar caminho manualmente',lambda:self.attachment_form())); box=self.scroll()
        for r in self.db.execute('SELECT * FROM attachments ORDER BY added_at DESC').fetchall():
            c=self.card(); c.add_widget(self.label(r['file_name'],13,INK,True)); c.add_widget(self.label(r['stored_path'] or 'Sem caminho informado',10,MUTED)); c.add_widget(self.label('Pasta: '+self.folder_name(r['folder_id']),10,MUTED)); c.add_widget(self.button('Excluir registro',lambda x=r:self.confirm_delete('attachments',x['id'],x['file_name']))); box.add_widget(c)
        self.content.add_widget(self.label('Os arquivos selecionados são copiados para a área privada da Central e vinculados à pasta escolhida.',10,MUTED,height=34))
    def load_settings(self):
        try:
            with open(self.settings_path,'r',encoding='utf-8') as f: return json.load(f)
        except Exception: return {'theme':'Padrão','wallpaper':''}

    def save_settings(self):
        tmp=self.settings_path+'.tmp'
        with open(tmp,'w',encoding='utf-8') as f: json.dump(self.settings,f,ensure_ascii=False,indent=2)
        os.replace(tmp,self.settings_path)

    def apply_palette(self,name):
        global BG,CARD,INK,MUTED,PURPLE,PALE,LINE,GREEN,AMBER,RED,BLUE,SOFT
        p=THEMES.get(name,THEMES['Padrão'])
        BG,CARD,INK,MUTED,PURPLE,PALE,LINE,GREEN,AMBER,RED,BLUE,SOFT=[p[k] for k in ('BG','CARD','INK','MUTED','PURPLE','PALE','LINE','GREEN','AMBER','RED','BLUE','SOFT')]

    def _sync_background(self,*_):
        if hasattr(self,'root_bg'):
            self.root_bg.pos=self.rootbox.pos; self.root_bg.size=self.rootbox.size
            self.wallpaper_rect.pos=self.rootbox.pos; self.wallpaper_rect.size=self.rootbox.size

    def load_wallpaper(self):
        path=self.settings.get('wallpaper','')
        if path and os.path.isfile(path):
            try:
                self.wallpaper_rect.texture=CoreImage(path).texture
                self.wallpaper_color.rgba=(1,1,1,0.22)
            except Exception:
                self.settings['wallpaper']=''; self.wallpaper_color.rgba=(1,1,1,0)
        else:
            self.wallpaper_color.rgba=(1,1,1,0)

    def page_settings(self):
        self.content.clear_widgets()
        self.heading('Personalização','Deixe sua Central com a sua cara. As escolhas ficam salvas neste aparelho.')
        box=self.scroll()
        c=self.card(); c.add_widget(self.label('TEMAS ESPECIAIS',11,MUTED,True))
        theme=Spinner(text=self.settings.get('theme','Padrão'),values=list(THEMES.keys()),size_hint_y=None,height=dp(46),background_color=rgba(PALE),color=rgba(INK))
        c.add_widget(theme)
        c.add_widget(self.button('Aplicar tema selecionado',lambda:self.set_theme(theme.text),True))
        c.add_widget(self.label('Você pode trocar de tema quando quiser. A mudança é salva automaticamente.',10,MUTED,height=30))
        box.add_widget(c)
        for name,desc in [('Anime','✦ Lavanda, violeta e azul, com uma atmosfera inspirada em anime.'),('Hello Kitty','🎀 Rosa pastel, detalhes delicados e clima kawaii.'),('Escuro','Uma aparência escura para ambientes com pouca luz.'),('Padrão','Visual clean em azul-violeta, como na primeira versão mobile.')]:
            c=self.card(); c.add_widget(self.label(name,14,INK,True)); c.add_widget(self.label(desc,10,MUTED)); c.add_widget(self.button('Ativar '+name,lambda n=name:self.set_theme(n))); box.add_widget(c)
        c=self.card(); c.add_widget(self.label('PAPEL DE PAREDE',13,INK,True))
        c.add_widget(self.label('Escolha uma foto da galeria ou um arquivo de imagem. Wallpapers suaves deixam os textos mais fáceis de ler.',10,MUTED))
        c.add_widget(self.button('Escolher foto / wallpaper',self.choose_wallpaper,True))
        c.add_widget(self.button('Exportar wallpaper para Fotos',self.export_wallpaper))
        c.add_widget(self.button('Remover wallpaper',self.remove_wallpaper))
        box.add_widget(c)
        c=self.card(); c.add_widget(self.label('PERSONALIZAÇÃO OFFLINE',12,PURPLE,True))
        c.add_widget(self.label('Tema e wallpaper são guardados no armazenamento privado do aplicativo. Não precisa de conta nem internet.',10,MUTED))
        c.add_widget(self.button('Voltar',lambda:self.show_page('Mais'))); box.add_widget(c)

    def set_theme(self,name):
        if name not in THEMES:return
        self.settings['theme']=name; self.save_settings(); self.apply_palette(name)
        Window.clearcolor=rgba(BG); self.root_bg_color.rgba=rgba(BG); self.show_page('Mais'); self.page_settings()

    def choose_wallpaper(self):
        if android_filechooser:
            try:
                android_filechooser.open_file(on_selection=self.wallpaper_selected, filters=['*.png','*.jpg','*.jpeg','*.webp'])
                return
            except Exception: pass
        chooser=FileChooserListView(filters=['*.png','*.jpg','*.jpeg','*.webp'],path=self.data_dir)
        wrap=BoxLayout(orientation='vertical',spacing=dp(6),padding=dp(8)); wrap.add_widget(chooser)
        actions=GridLayout(cols=2,size_hint_y=None,height=dp(42),spacing=dp(6)); wrap.add_widget(actions)
        pop=Popup(title='Escolher imagem',content=wrap,size_hint=(.96,.88)); actions.add_widget(self.button('Cancelar',pop.dismiss))
        def pick():
            if chooser.selection:self.wallpaper_selected(chooser.selection); pop.dismiss()
            else:self.message('Selecione uma imagem primeiro.')
        actions.add_widget(self.button('Usar imagem',pick,True)); pop.open()

    def _copy_from_android_uri(self,uri,dest):
        """Copia um content:// do seletor Android para a área privada do app."""
        if not str(uri).startswith('content://'):
            if not os.path.isfile(str(uri)): raise FileNotFoundError('Arquivo não encontrado.')
            shutil.copy2(str(uri),dest); return dest
        try:
            from jnius import autoclass, jarray
            activity=autoclass('org.kivy.android.PythonActivity').mActivity
            parsed=autoclass('android.net.Uri').parse(str(uri))
            stream=activity.getContentResolver().openInputStream(parsed)
            if stream is None: raise IOError('O Android não liberou acesso à imagem.')
            buf=jarray('b')([0]*65536)
            with open(dest,'wb') as out:
                while True:
                    n=stream.read(buf)
                    if n is None or int(n)<0: break
                    out.write(bytes((int(v)&255 for v in buf[:int(n)])))
            stream.close()
            return dest
        except Exception as exc:
            raise IOError('Não consegui importar esse arquivo pelo seletor Android: '+str(exc))

    def _copy_to_android_uri(self,src,uri):
        if not str(uri).startswith('content://'):
            shutil.copy2(src,str(uri)); return str(uri)
        try:
            from jnius import autoclass, jarray
            activity=autoclass('org.kivy.android.PythonActivity').mActivity
            parsed=autoclass('android.net.Uri').parse(str(uri))
            stream=activity.getContentResolver().openOutputStream(parsed)
            if stream is None: raise IOError('O Android não liberou gravação nesse local.')
            with open(src,'rb') as inp:
                while True:
                    chunk=inp.read(65536)
                    if not chunk: break
                    arr=jarray('b')([b if b<128 else b-256 for b in chunk])
                    stream.write(arr)
            stream.flush(); stream.close()
            return str(uri)
        except Exception as exc:
            raise IOError('Não consegui gravar no destino escolhido: '+str(exc))

    def wallpaper_selected(self,selection):
        if not selection:return
        path=selection[0] if isinstance(selection,(list,tuple)) else str(selection)
        if not path:
            self.message('Nenhuma imagem foi selecionada.','Wallpaper'); return
        try:
            ext=os.path.splitext(path.split('?')[0])[1].lower()
            if ext not in ('.png','.jpg','.jpeg','.webp'): ext='.jpg'
            dest=os.path.join(self.data_dir,'wallpaper'+ext)
            if str(path).startswith('content://') or os.path.abspath(str(path))!=os.path.abspath(dest):
                self._copy_from_android_uri(path,dest)
            self.settings['wallpaper']=dest; self.save_settings(); self.load_wallpaper()
            self.message('Wallpaper aplicado e salvo no aparelho.','Personalização')
        except Exception as e:self.message(str(e),'Não foi possível aplicar')

    def remove_wallpaper(self):
        self.settings['wallpaper']=''; self.save_settings(); self.wallpaper_rect.texture=None; self.wallpaper_color.rgba=(1,1,1,0); self.message('Wallpaper removido.')

    def page_backup(self):
        self.content.clear_widgets(); self.heading('Backup e restauração','Cópias locais em JSON para proteger seus registros.')
        self.content.add_widget(self.button('Criar backup JSON',self.backup,True)); self.content.add_widget(self.button('Exportar backup para outro local',self.export_backup)); self.content.add_widget(self.button('Restaurar backup JSON',self.restore)); self.content.add_widget(self.label('O backup pode ser exportado para a pasta que você escolher. Guarde uma cópia fora do celular para não perder seus registros.',11,MUTED,height=58))

    def form_popup(self,title,fields,initial,save_fn):
        wrap=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(7)); sc=ScrollView(); body=GridLayout(cols=1,spacing=dp(6),size_hint_y=None); body.bind(minimum_height=body.setter('height')); sc.add_widget(body); wrap.add_widget(sc); widgets={}
        for key,label,kind,opts in fields:
            body.add_widget(self.label(label,10,MUTED,True,height=20))
            val=initial.get(key,'')
            if kind=='choice':w=Spinner(text=str(val or opts[0]),values=opts,size_hint_y=None,height=dp(42),background_color=rgba(PALE),color=rgba(INK))
            else:w=TextInput(text=str(val or ''),hint_text=label,multiline=(kind=='text'),size_hint_y=None,height=dp(88 if kind=='text' else 42),background_color=rgba(SOFT),foreground_color=rgba(INK),cursor_color=rgba(PURPLE),padding=dp(9))
            widgets[key]=w; body.add_widget(w)
        actions=GridLayout(cols=2,size_hint_y=None,height=dp(44),spacing=dp(8)); wrap.add_widget(actions); pop=Popup(title=title,content=wrap,size_hint=(.94,.88),auto_dismiss=False)
        actions.add_widget(self.button('Cancelar',pop.dismiss));
        def save():
            data={k:(w.text.strip()) for k,w in widgets.items()}
            try:save_fn(data);pop.dismiss()
            except Exception as e:self.message(str(e),'Confira os dados')
        actions.add_widget(self.button('Salvar',save,True)); pop.open()
    def folder_form(self,row=None):
        self.form_popup('Editar pasta' if row else 'Nova pasta',[('name','Nome da pasta','entry',None),('description','Descrição','text',None)],dict(row) if row else {},lambda d:self.save_folder(d,row))
    def save_folder(self,d,row):
        if not d['name']:raise ValueError('Informe o nome da pasta.')
        if row:self.db.execute('UPDATE folders SET name=?,description=? WHERE id=?',(d['name'],d['description'],row['id']))
        else:self.db.execute('INSERT INTO folders(name,description,created_at) VALUES(?,?,?)',(d['name'],d['description'],stamp()))
        self.db.commit();self.show_page('Pastas')
    def task_form(self,row=None,folder_id=None):
        init=dict(row) if row else {'due_date':'','status':'Pendente','priority':'Média','folder_id':folder_id}
        init['folder']=self.folder_choice(init.get('folder_id'))
        fields=[('title','Título','entry',None),('description','Descrição','text',None),('due_date','Prazo (AAAA-MM-DD, opcional)','entry',None),('folder','Pasta','choice',self.folder_choices()),('status','Status','choice',STATUS_TASK),('priority','Prioridade','choice',PRIORIDADES)]
        self.form_popup('Editar demanda' if row else 'Nova demanda',fields,init,lambda d:self.save_task(d,row))
    def save_task(self,d,row):
        if not d['title']:raise ValueError('Informe o título.')
        due=date.fromisoformat(d['due_date']).isoformat() if d['due_date'] else None; vals=(self.folder_id(d['folder']),d['title'],d['description'],due,d['status'],d['priority'],stamp())
        if row:self.db.execute('UPDATE tasks SET folder_id=?,title=?,description=?,due_date=?,status=?,priority=?,updated_at=? WHERE id=?',vals+(row['id'],))
        else:self.db.execute('INSERT INTO tasks(folder_id,title,description,due_date,status,priority,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',vals[:6]+(stamp(),stamp()))
        self.db.commit(); self.page_folder_detail(self.folder_id(d['folder'])) if self.folder_filter and self.folder_id(d['folder'])==self.folder_filter else self.show_page('Demandas')
    def event_form(self,row=None,folder_id=None):
        init=dict(row) if row else {'event_date':self.selected.isoformat(),'event_time':'','location':'','folder_id':folder_id,'reminder_minutes':0,'exact_alarm':0}
        init['date']=init.get('event_date',self.selected.isoformat());init['time']=init.get('event_time','');init['folder']=self.folder_choice(init.get('folder_id'))
        fields=[('title','Título','entry',None),('date','Data (AAAA-MM-DD)','entry',None),('time','Horário (HH:MM)','entry',None),('location','Local','entry',None),('description','Descrição','text',None),('exact_alarm','Alarme no horário exato','choice',['Desativado','Ativado']),('reminder','Aviso antecipado','choice',['Desativado','5 minutos antes','10 minutos antes','15 minutos antes','30 minutos antes','1 hora antes','1 dia antes']),('folder','Pasta','choice',self.folder_choices())]
        mins={'Desativado':0,'5 minutos antes':5,'10 minutos antes':10,'15 minutos antes':15,'30 minutos antes':30,'1 hora antes':60,'1 dia antes':1440}
        init['reminder']=next((k for k,v in mins.items() if v==int(init.get('reminder_minutes') or 0)),'Desativado')
        init['exact_alarm']='Ativado' if int(init.get('exact_alarm') or 0) else 'Desativado'
        self.form_popup('Editar compromisso' if row else 'Novo compromisso',fields,init,lambda d:self.save_event(d,row))
    def save_event(self,d,row):
        if not d['title']:raise ValueError('Informe o título.')
        dt=date.fromisoformat(d['date']).isoformat(); tm=d['time']
        if tm:datetime.strptime(tm,'%H:%M')
        reminder_map={'Desativado':0,'5 minutos antes':5,'10 minutos antes':10,'15 minutos antes':15,'30 minutos antes':30,'1 hora antes':60,'1 dia antes':1440}
        reminder=reminder_map.get(d.get('reminder','Desativado'),0)
        exact=1 if d.get('exact_alarm')=='Ativado' else 0
        if (reminder or exact) and not tm: raise ValueError('Defina o horário do compromisso para ativar o alarme.')
        vals=(self.folder_id(d['folder']),d['title'],d['description'],dt,tm,d['location'],reminder,exact)
        if row:self.db.execute('UPDATE events SET folder_id=?,title=?,description=?,event_date=?,event_time=?,location=?,reminder_minutes=?,exact_alarm=?,reminder_sent_for=NULL,exact_alarm_sent_for=NULL WHERE id=?',vals+(row['id'],))
        else:self.db.execute('INSERT INTO events(folder_id,title,description,event_date,event_time,location,reminder_minutes,exact_alarm,created_at) VALUES(?,?,?,?,?,?,?,?,?)',vals+(stamp(),))
        self.db.commit();self.selected=dt_date=dt and date.fromisoformat(dt);self.month=dt_date.replace(day=1); self.page_folder_detail(self.folder_id(d['folder'])) if self.folder_filter and self.folder_id(d['folder'])==self.folder_filter else self.show_page('Agenda')
    def note_form(self,row=None,folder_id=None):
        init=dict(row) if row else {'folder_id':folder_id};init['folder']=self.folder_choice(init.get('folder_id'))
        self.form_popup('Editar anotação' if row else 'Nova anotação',[('title','Título','entry',None),('content','Conteúdo','text',None),('folder','Pasta','choice',self.folder_choices())],init,lambda d:self.save_note(d,row))
    def save_note(self,d,row):
        if not d['title']:raise ValueError('Informe o título.')
        vals=(self.folder_id(d['folder']),d['title'],d['content'])
        if row:self.db.execute('UPDATE notes SET folder_id=?,title=?,content=?,updated_at=? WHERE id=?',vals+(stamp(),row['id']))
        else:self.db.execute('INSERT INTO notes(folder_id,title,content,created_at,updated_at) VALUES(?,?,?,?,?)',vals+(stamp(),stamp()))
        self.db.commit(); self.page_folder_detail(self.folder_id(d['folder'])) if self.folder_filter and self.folder_id(d['folder'])==self.folder_filter else (self.show_page('Mais'),self.page_notes())
    def pick_attachment_file(self,folder_id=None):
        if not android_filechooser:
            self.message('O seletor de arquivos não está disponível neste dispositivo. Use o registro manual de caminho.','Anexos')
            return
        try:
            android_filechooser.open_file(on_selection=lambda result:self.attachment_selected(result,folder_id))
        except Exception as exc:
            self.message('Não foi possível abrir o seletor: '+str(exc),'Anexos')

    def attachment_selected(self,selection,folder_id=None):
        if not selection:return
        uri=selection[0] if isinstance(selection,(list,tuple)) else str(selection)
        try:
            name=os.path.basename(str(uri).split('?')[0].rstrip('/'))
            if str(uri).startswith('content://'):
                try:
                    from jnius import autoclass
                    activity=autoclass('org.kivy.android.PythonActivity').mActivity
                    parsed=autoclass('android.net.Uri').parse(str(uri))
                    columns=autoclass('android.provider.OpenableColumns')
                    cursor=activity.getContentResolver().query(parsed,None,None,None,None)
                    if cursor and cursor.moveToFirst():
                        idx=cursor.getColumnIndex(columns.DISPLAY_NAME)
                        if idx>=0:name=cursor.getString(idx)
                        cursor.close()
                except Exception:pass
            if not name or name in ('document','raw'):name='anexo_'+datetime.now().strftime('%Y%m%d_%H%M%S')
            folder=os.path.join(self.data_dir,'anexos'); os.makedirs(folder,exist_ok=True)
            safe=''.join(ch if ch.isalnum() or ch in '._- ' else '_' for ch in name).strip() or 'anexo'
            dest=os.path.join(folder,datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'_'+safe)
            self._copy_from_android_uri(uri,dest)
            self.db.execute('INSERT INTO attachments(folder_id,file_name,stored_path,added_at) VALUES(?,?,?,?)',(folder_id,name,dest,stamp()))
            self.db.commit()
            if folder_id:self.folder_filter=folder_id; self.page_folder_detail(folder_id)
            else:self.page_attachments()
        except Exception as exc:self.message(str(exc),'Não foi possível adicionar o anexo')

    def attachment_form(self,folder_id=None):
        self.form_popup('Registrar anexo',[('file_name','Nome do arquivo','entry',None),('stored_path','Caminho (opcional)','entry',None),('folder','Pasta','choice',self.folder_choices())],{'folder':self.folder_choice(folder_id)},lambda d:self.save_attachment(d,folder_id))
    def save_attachment(self,d,return_folder=None):
        if not d['file_name']:raise ValueError('Informe o nome do arquivo.')
        self.db.execute('INSERT INTO attachments(folder_id,file_name,stored_path,added_at) VALUES(?,?,?,?)',(self.folder_id(d['folder']),d['file_name'],d['stored_path'],stamp()));self.db.commit(); self.page_folder_detail(return_folder) if return_folder else self.page_attachments()
    def complete_task(self,tid):self.db.execute("UPDATE tasks SET status='Concluída',updated_at=? WHERE id=?",(stamp(),tid));self.db.commit();self.show_page('Demandas')
    def confirm_delete(self,table,rid,name):
        wrap=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(10));wrap.add_widget(self.label(f'Excluir "{name}"?',13,INK,True));a=GridLayout(cols=2,size_hint_y=None,height=dp(42),spacing=dp(8));wrap.add_widget(a);p=Popup(title='Confirmar exclusão',content=wrap,size_hint=(.86,.28));a.add_widget(self.button('Cancelar',p.dismiss))
        def yes():self.db.execute(f'DELETE FROM {table} WHERE id=?',(rid,));self.db.commit();p.dismiss();self.show_page('Pastas' if table=='folders' else 'Demandas' if table=='tasks' else 'Agenda' if table=='events' else 'Mais');
        a.add_widget(self.button('Excluir',yes,True));p.open()
    def empty(self,text):
        c=self.card();c.add_widget(self.label(text,12,MUTED));return c
    def message(self,msg,title='Central'):Popup(title=title,content=self.label(msg,12,INK),size_hint=(.86,.3)).open()
    def backup(self):
        self.db.commit();dest=os.path.join(self.data_dir,'central_backup.json');data={}
        for t in ('folders','notes','tasks','events','attachments'):data[t]=[dict(r) for r in self.db.execute(f'SELECT * FROM {t}').fetchall()]
        with open(dest,'w',encoding='utf-8') as f:json.dump({'format':'central-mobile-v2','created_at':stamp(),'data':data},f,ensure_ascii=False,indent=2)
        self.message('Backup salvo na área privada do app:\n'+dest+'\nCopie-o para outro local antes de desinstalar.','Backup concluído')
    def _save_dialog(self, filename, callback, file_filter=None):
        if android_filechooser and hasattr(android_filechooser, 'save_file'):
            try:
                kwargs={'on_selection':callback, 'filename':filename}
                if file_filter: kwargs['filters']=[file_filter]
                android_filechooser.save_file(**kwargs)
                return
            except Exception:
                pass
        self.message('O seletor de salvamento não está disponível nesta versão do Android. O arquivo continua salvo na área privada do app. Use o gerenciador de arquivos para copiá-lo.','Exportação')

    def _export_android_media(self,src,filename,mime_type,kind='downloads'):
        """Exporta para Fotos/Downloads usando MediaStore (Android 10+)."""
        try:
            from jnius import autoclass
            version=autoclass('android.os.Build$VERSION')
            if int(version.SDK_INT)<29:return False
            activity=autoclass('org.kivy.android.PythonActivity').mActivity
            resolver=activity.getContentResolver()
            values=autoclass('android.content.ContentValues')()
            if kind=='images':
                collection=autoclass('android.provider.MediaStore$Images$Media').EXTERNAL_CONTENT_URI
                relative='Pictures/Central de Organização'
            else:
                collection=autoclass('android.provider.MediaStore$Downloads').EXTERNAL_CONTENT_URI
                relative='Download/Central de Organização'
            columns=autoclass('android.provider.MediaStore$MediaColumns')
            values.put(columns.DISPLAY_NAME,filename)
            values.put(columns.MIME_TYPE,mime_type)
            values.put(columns.RELATIVE_PATH,relative)
            uri=resolver.insert(collection,values)
            if uri is None:raise IOError('O Android não criou o arquivo de destino.')
            self._copy_to_android_uri(src,uri.toString())
            return True
        except Exception:
            return False

    def export_wallpaper(self):
        src=self.settings.get('wallpaper','')
        if not src or not os.path.isfile(src):
            self.message('Escolha e aplique um wallpaper antes de exportar.','Wallpaper')
            return
        ext=os.path.splitext(src)[1].lower() or '.png'
        mime={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp'}.get(ext,'image/png')
        filename='Central_wallpaper_'+datetime.now().strftime('%Y%m%d_%H%M%S')+ext
        if self._export_android_media(src,filename,mime,'images'):
            self.message('Wallpaper exportado para Fotos > Pictures > Central de Organização.','Exportação concluída'); return
        def selected(result):
            try:
                if not result: return
                dest=result[0] if isinstance(result,(list,tuple)) else str(result)
                if not dest: return
                if not os.path.splitext(dest)[1]: dest+=ext
                self._copy_to_android_uri(src,dest)
                self.message('Wallpaper exportado com sucesso para o local escolhido.','Exportação concluída')
            except Exception as e:self.message(str(e),'Falha ao exportar wallpaper')
        self._save_dialog('central_wallpaper'+ext,selected,'*'+ext)

    def export_backup(self):
        self.db.commit()
        temp=os.path.join(self.data_dir,'central_backup_export.json')
        data={t:[dict(r) for r in self.db.execute(f'SELECT * FROM {t}').fetchall()] for t in ('folders','notes','tasks','events','attachments')}
        with open(temp,'w',encoding='utf-8') as f:json.dump({'format':'central-mobile-v3','created_at':stamp(),'data':data},f,ensure_ascii=False,indent=2)
        filename='central_backup_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.json'
        if self._export_android_media(temp,filename,'application/json','downloads'):
            self.message('Backup exportado para Downloads/Central de Organização.','Exportação concluída'); return
        def selected(result):
            try:
                if not result:return
                dest=result[0] if isinstance(result,(list,tuple)) else str(result)
                if not dest:return
                if not dest.lower().endswith('.json'):dest+='.json'
                self._copy_to_android_uri(temp,dest)
                self.message('Backup exportado com sucesso para o local escolhido.','Exportação concluída')
            except Exception as e:self.message(str(e),'Falha ao exportar backup')
        self._save_dialog('central_backup.json',selected,'*.json')

    def export_csv(self):
        """Exporta tabelas úteis em CSV separado por vírgula e UTF-8 com BOM."""
        path=os.path.join(self.data_dir,'central_exportacao.csv')
        tables=[('Demandas','tasks'),('Anotacoes','notes'),('Compromissos','events'),('Pastas','folders')]
        with open(path,'w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f,delimiter=';')
            for title,table in tables:
                writer.writerow([title])
                rows=self.db.execute(f'SELECT * FROM {table} ORDER BY id').fetchall()
                if rows:
                    writer.writerow(rows[0].keys())
                    for row in rows: writer.writerow([row[k] for k in row.keys()])
                writer.writerow([])
        filename='central_exportacao_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.csv'
        if self._export_android_media(path,filename,'text/csv','downloads'):
            self.message('CSV exportado para Downloads/Central de Organização.','Exportação concluída'); return
        def selected(result):
            try:
                if not result:return
                dest=result[0] if isinstance(result,(list,tuple)) else str(result)
                if not dest:return
                if not dest.lower().endswith('.csv'):dest+='.csv'
                self._copy_to_android_uri(path,dest)
                self.message('Arquivo CSV exportado para o local escolhido.','Exportação concluída')
            except Exception as e:self.message(str(e),'Falha ao exportar CSV')
        self._save_dialog('central_exportacao.csv',selected,'*.csv')

    def restore(self):
        if android_filechooser:
            try:
                android_filechooser.open_file(on_selection=self.restore_selected,filters=['*.json'])
                return
            except Exception:pass
        self.form_popup('Restaurar backup',[('path','Caminho completo do arquivo JSON','entry',None)],{},self.restore_from_path)

    def restore_selected(self,selection):
        if not selection:return
        uri=selection[0] if isinstance(selection,(list,tuple)) else str(selection)
        try:
            temp=os.path.join(self.data_dir,'backup_importado.json')
            self._copy_from_android_uri(uri,temp)
            self.restore_from_path({'path':temp})
        except Exception as exc:self.message(str(exc),'Falha ao abrir backup')
    def restore_from_path(self,data):
        path=data.get('path','').strip()
        if not path or not os.path.isfile(path): raise ValueError('Arquivo não encontrado. Informe o caminho completo do backup JSON.')
        with open(path,'r',encoding='utf-8') as f: payload=json.load(f)
        tables=payload.get('data') if isinstance(payload,dict) else None
        if not isinstance(tables,dict): raise ValueError('Este arquivo não parece ser um backup válido da Central.')
        allowed={'folders','notes','tasks','events','attachments'}
        if not any(k in tables for k in allowed): raise ValueError('O backup não contém tabelas reconhecidas.')
        self.db.execute('PRAGMA foreign_keys=OFF')
        try:
            self.db.execute('BEGIN')
            for table in ('attachments','events','tasks','notes','folders'):
                if table not in tables: continue
                self.db.execute(f'DELETE FROM {table}')
                rows=tables[table]
                if not isinstance(rows,list): raise ValueError(f'Dados inválidos na tabela {table}.')
                for item in rows:
                    if not isinstance(item,dict): continue
                    cols=[k for k in item if k in {r[1] for r in self.db.execute(f'PRAGMA table_info({table})')}]
                    if cols:
                        marks=','.join('?' for _ in cols)
                        self.db.execute(f'INSERT INTO {table} ({",".join(cols)}) VALUES ({marks})',[item[k] for k in cols])
            self.db.commit()
        except Exception:
            self.db.rollback(); raise
        finally:self.db.execute('PRAGMA foreign_keys=ON')
        self.show_page('Início'); self.message('Seus dados foram restaurados com sucesso.','Restauração concluída')
    def check_event_reminders(self, _dt):
        """Verifica alarmes com o app aberto; o Android pode suspender verificações em segundo plano."""
        try:
            now=datetime.now()
            rows=self.db.execute("SELECT * FROM events WHERE event_time!='' AND (reminder_minutes>0 OR exact_alarm=1)").fetchall()
            for row in rows:
                try:
                    start=datetime.strptime(row['event_date']+' '+row['event_time'],'%Y-%m-%d %H:%M')
                    alert_key=start.strftime('%Y-%m-%d %H:%M')
                    if row['exact_alarm'] and now >= start and now <= start+timedelta(seconds=60) and row['exact_alarm_sent_for'] != alert_key:
                        self._send_alarm_notification(row, 'Compromisso começando agora')
                        self.db.execute('UPDATE events SET exact_alarm_sent_for=? WHERE id=?',(alert_key,row['id']))
                    if row['reminder_minutes']:
                        fire_at=start-timedelta(minutes=int(row['reminder_minutes']))
                        if fire_at <= now < start and row['reminder_sent_for'] != alert_key:
                            self._send_alarm_notification(row, f"Lembrete — começa às {row['event_time']}")
                            self.db.execute('UPDATE events SET reminder_sent_for=? WHERE id=?',(alert_key,row['id']))
                except (ValueError,TypeError):
                    continue
            self.db.commit()
        except Exception:
            pass

    def _send_alarm_notification(self,row,subtitle):
        message=f"{row['title']} — {subtitle}"
        if android_notification:
            android_notification.notify(title='Central de Organização',message=message,app_name='Central de Organização',timeout=30)
        else:
            self.message(message,'Alarme de compromisso')

    def on_stop(self):
        try:self.db.commit();self.db.close()
        except:pass

if __name__=='__main__':AgendaAndroid().run()
