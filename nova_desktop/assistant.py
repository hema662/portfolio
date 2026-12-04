# -*- coding: utf-8 -*-
"""NOVA - Arabic-friendly Windows desktop assistant."""
from __future__ import annotations
import ast, math, os, re, subprocess, tempfile, threading, wave, webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

try:
    import keyring
    from openai import OpenAI
    import sounddevice as sd
except Exception:
    keyring = OpenAI = sd = None

APP = "NOVA Desktop Assistant"
SERVICE = "NOVA Desktop Assistant"
USERNAME = "openai_api_key"
MODEL = "gpt-6.2-sol"
TRANSCRIBE_MODEL = "gpt-transcribe"
TTS_MODEL = "gpt-4o-mini-tts"
RATE = 16000
MAX_RECORD_SECONDS = 25
SITES = {
    "youtube": "https://youtube.com", "يوتيوب": "https://youtube.com",
    "google": "https://google.com", "جوجل": "https://google.com",
    "chatgpt": "https://chatgpt.com", "شات جي بي تي": "https://chatgpt.com",
    "gmail": "https://mail.google.com", "جيميل": "https://mail.google.com",
    "roblox": "https://roblox.com", "روبلوكس": "https://roblox.com",
}
APPS = {
    "calculator": "calculator", "calc": "calculator", "الحاسبة": "calculator", "الآلة الحاسبة": "calculator",
    "notepad": "notepad", "المفكرة": "notepad", "نوت باد": "notepad",
    "paint": "paint", "الرسام": "paint", "task manager": "taskmgr", "مدير المهام": "taskmgr",
    "explorer": "explorer", "file explorer": "explorer", "الملفات": "explorer", "مستكشف الملفات": "explorer",
    "settings": "settings", "الإعدادات": "settings", "الاعدادات": "settings",
    "control panel": "control", "لوحة التحكم": "control",
    "brave": "brave", "بريف": "brave", "chrome": "chrome", "كروم": "chrome", "جوجل كروم": "chrome",
    "edge": "edge", "ايدج": "edge", "إيدج": "edge", "steam": "steam", "ستيم": "steam",
    "word": "word", "مايكروسوفت وورد": "word", "excel": "excel", "اكسل": "excel",
    "powerpoint": "powerpoint", "باوربوينت": "powerpoint",
}
SYSTEM = """You are NOVA, a helpful desktop assistant. Reply in the user's language; if the user uses Egyptian Arabic, reply naturally in Egyptian Arabic. Be clear and concise. For current events, sports results, news, schedules, weather, or anything that may have changed, use web_search and include dates and source citations. Never invent results, sources, or actions. You do not directly control the computer: local Windows actions are handled separately. Do not claim that an action succeeded unless the application confirms it."""

def norm(s: str) -> str:
    s = s.strip().lower().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    s = re.sub(r"[ًٌٍَُِّْـ]", "", s)
    return re.sub(r"\s+", " ", s).strip().rstrip("؟?!،,:;")

def calculate(text: str) -> str | None:
    t = norm(text)
    t = re.sub(r"\b(?:كام|كم|يساوي|الناتج|احسبلي|احسب|calculate|what is)\b", " ", t)
    m = re.search(r"[0-9(][0-9\s()+\-*/×÷xX%^٫.,]*", t)
    if not m: return None
    expr = m.group().strip().rstrip(".,").replace("×", "*").replace("÷", "/").replace("^", "**").replace(",", ".")
    if not re.search(r"[+*/×÷%^]|(?<!^)-", expr): return None
    try:
        tree = ast.parse(expr, mode="eval")
        ops = {ast.Add: lambda a,b:a+b, ast.Sub: lambda a,b:a-b, ast.Mult:lambda a,b:a*b,
               ast.Div:lambda a,b:a/b, ast.FloorDiv:lambda a,b:a//b, ast.Mod:lambda a,b:a%b,
               ast.Pow:lambda a,b:a**b}
        def visit(n: ast.AST, depth: int = 0) -> float:
            if depth > 20: raise ValueError("التعبير معقد جدًا")
            if isinstance(n, ast.Expression): return visit(n.body, depth+1)
            if isinstance(n, ast.Constant) and type(n.value) in (int,float): return float(n.value)
            if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd,ast.USub)):
                v=visit(n.operand,depth+1); return v if isinstance(n.op,ast.UAdd) else -v
            if isinstance(n, ast.BinOp) and type(n.op) in ops:
                a,b=visit(n.left,depth+1),visit(n.right,depth+1)
                if isinstance(n.op,ast.Pow) and (abs(b)>8 or abs(a)>1_000_000): raise ValueError("قوة كبيرة جدًا")
                r=ops[type(n.op)](a,b)
                if not math.isfinite(r) or abs(r)>1e100: raise ValueError("الناتج خارج النطاق")
                return r
            raise ValueError("اكتب عملية حسابية عادية مثل 5+5")
        value=visit(tree)
        return str(int(value)) if value.is_integer() else str(value)
    except Exception as e:
        return f"مش قادر أحسب التعبير ده: {e}"

def launch_app(name: str) -> str:
    if os.name != "nt": return "فتح تطبيقات ويندوز متاح على Windows فقط."
    n = norm(name)
    for alias, target in sorted(APPS.items(), key=lambda x: len(x[0]), reverse=True):
        if n == norm(alias):
            if target == "calculator": subprocess.Popen(["calc.exe"])
            elif target == "notepad": subprocess.Popen(["notepad.exe"])
            elif target == "paint": subprocess.Popen(["mspaint.exe"])
            elif target == "taskmgr": subprocess.Popen(["taskmgr.exe"])
            elif target == "explorer": subprocess.Popen(["explorer.exe"])
            elif target == "settings": os.startfile("ms-settings:")
            elif target == "control": subprocess.Popen(["control.exe"])
            elif target == "edge": webbrowser.open("https://www.microsoft.com/edge")
            elif target in {"brave", "chrome", "steam", "word", "excel", "powerpoint"}:
                candidates = {
                    "brave": [Path(os.getenv("PROGRAMFILES", r"C:\Program Files"))/"BraveSoftware/Brave-Browser/Application/brave.exe", Path(os.getenv("LOCALAPPDATA", ""))/"BraveSoftware/Brave-Browser/Application/brave.exe"],
                    "chrome": [Path(os.getenv("PROGRAMFILES", r"C:\Program Files"))/"Google/Chrome/Application/chrome.exe", Path(os.getenv("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))/"Google/Chrome/Application/chrome.exe"],
                    "steam": [Path(os.getenv("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))/"Steam/steam.exe", Path(os.getenv("PROGRAMFILES", r"C:\Program Files"))/"Steam/steam.exe"],
                    "word": [Path(os.getenv("PROGRAMFILES", r"C:\Program Files"))/"Microsoft Office/root/Office16/WINWORD.EXE", Path(os.getenv("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))/"Microsoft Office/root/Office16/WINWORD.EXE"],
                    "excel": [Path(os.getenv("PROGRAMFILES", r"C:\Program Files"))/"Microsoft Office/root/Office16/EXCEL.EXE"],
                    "powerpoint": [Path(os.getenv("PROGRAMFILES", r"C:\Program Files"))/"Microsoft Office/root/Office16/POWERPNT.EXE"],
                }[target]
                path = next((p for p in candidates if p.is_file()), None)
                if path: subprocess.Popen([str(path)])
                else: return f"ملقتش {name} في مسارات التثبيت المعتادة."
            return "تم فتح التطبيق."
    roots = [Path(os.getenv("PROGRAMDATA", r"C:\ProgramData"))/"Microsoft/Windows/Start Menu/Programs",
             Path(os.getenv("APPDATA", str(Path.home()/"AppData/Roaming")))/"Microsoft/Windows/Start Menu/Programs"]
    shortcuts=[]
    for root in roots:
        if root.is_dir():
            try: shortcuts.extend(root.rglob("*.lnk"))
            except OSError: pass
    exact=[p for p in shortcuts if norm(p.stem)==n]
    matches=exact or [p for p in shortcuts if n and n in norm(p.stem)]
    if len(matches)==1:
        os.startfile(str(matches[0])); return f"تم فتح {matches[0].stem}."
    if len(matches)>1: return f"لقيت أكثر من تطبيق باسم قريب من {name}. اكتب الاسم كاملًا زي ما ظاهر في Start."
    return f"ملقتش تطبيقًا واضحًا باسم {name} في قائمة Start. اتأكد إنه متثبت واكتب اسمه كما يظهر هناك."

class Nova(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("NOVA | مساعد الكمبيوتر")
        self.geometry("980x700"); self.minsize(760,540); self.configure(bg="#0b1220")
        self.client=None; self.history=[]; self.last_answer=""; self.busy=False
        self.recording=False; self.stream=None; self.chunks=[]; self.lock=threading.Lock(); self.timer=None
        self.style(); self.interface(); self.load_key(); self.protocol("WM_DELETE_WINDOW",self.close)

    def style(self):
        st=ttk.Style(self)
        try: st.theme_use("clam")
        except tk.TclError: pass
        st.configure("TButton",font=("Segoe UI",10),padding=(12,8),background="#20334a",foreground="#eaf2f8",borderwidth=0)
        st.map("TButton",background=[("active","#2c4663"),("disabled","#34475a")])
        st.configure("Accent.TButton",font=("Segoe UI",10,"bold"),padding=(14,9),background="#16b8c8",foreground="#06111d",borderwidth=0)
        st.map("Accent.TButton",background=[("active","#31d1de"),("disabled","#35505a")])

    def interface(self):
        header=tk.Frame(self,bg="#0b1220"); header.pack(fill="x",padx=24,pady=(18,10))
        tk.Label(header,text="NOVA",bg="#0b1220",fg="#40d9e8",font=("Segoe UI",25,"bold")).pack(side="left")
        self.api_label=tk.Label(header,text="● المفتاح غير مضاف",bg="#0b1220",fg="#f0b35a",font=("Segoe UI",9)); self.api_label.pack(side="right",padx=10)
        ttk.Button(header,text="الإعدادات",command=self.settings).pack(side="right")
        card=tk.Frame(self,bg="#111c2e",highlightbackground="#23364d",highlightthickness=1); card.pack(fill="both",expand=True,padx=24,pady=(0,12))
        self.chat=scrolledtext.ScrolledText(card,wrap="word",bg="#0d1726",fg="#eaf2f8",insertbackground="white",relief="flat",borderwidth=0,padx=16,pady=14,font=("Segoe UI",11),state="disabled")
        self.chat.pack(fill="both",expand=True,padx=12,pady=12)
        self.chat.tag_configure("user",foreground="#76e5ec",justify="right",spacing1=8,spacing3=5)
        self.chat.tag_configure("assistant",foreground="#eaf2f8",justify="right",spacing1=8,spacing3=7)
        self.chat.tag_configure("heading",foreground="#40d9e8",font=("Segoe UI",10,"bold"))
        self.add("NOVA","أهلًا! اكتب أو اتكلم. أقدر أفتح التطبيقات المثبتة، أحسب، وأجاوب عن الأسئلة مع البحث عن المعلومات الحالية.\n\nجرّب: «افتح الحاسبة» أو «5+5 كام؟» أو «ريال مدريد عمل إيه النهارده؟»","assistant")
        footer=tk.Frame(self,bg="#0b1220"); footer.pack(fill="x",padx=24,pady=(0,16))
        row=tk.Frame(footer,bg="#111c2e",highlightbackground="#23364d",highlightthickness=1); row.pack(fill="x")
        self.entry=tk.Entry(row,bg="#111c2e",fg="white",insertbackground="white",relief="flat",font=("Segoe UI",12),justify="right")
        self.entry.pack(side="right",fill="x",expand=True,padx=10,pady=14); self.entry.bind("<Return>",lambda e:self.send())
        ttk.Button(row,text="إرسال",style="Accent.TButton",command=self.send).pack(side="right",padx=5,pady=6)
        self.mic=ttk.Button(row,text="🎙 اتكلم",command=self.toggle_record); self.mic.pack(side="left",padx=5,pady=6)
        ttk.Button(row,text="🔊 اقرأ الرد",command=self.speak).pack(side="left",padx=(0,7),pady=6)
        self.status=tk.StringVar(value="جاهز"); tk.Label(footer,textvariable=self.status,bg="#0b1220",fg="#91a8be",font=("Segoe UI",9),anchor="e").pack(fill="x",pady=(7,0))

    def add(self,who,text,kind):
        self.chat.configure(state="normal"); self.chat.insert("end",who+"\n","heading"); self.chat.insert("end",text.strip()+"\n\n",kind); self.chat.configure(state="disabled"); self.chat.see("end")

    def load_key(self):
        if keyring is None or OpenAI is None:
            self.api_label.configure(text="● مكونات الذكاء غير جاهزة",fg="#f0b35a"); return
        try:
            k=keyring.get_password(SERVICE,USERNAME)
            if k: self.client=OpenAI(api_key=k); self.api_label.configure(text="● API متصل",fg="#6ee7a8")
        except Exception: self.api_label.configure(text="● أضف مفتاح API",fg="#f0b35a")

    def settings(self):
        if keyring is None or OpenAI is None:
            messagebox.showerror("تعذر فتح الإعدادات","مكتبات البرنامج الأساسية غير جاهزة."); return
        w=tk.Toplevel(self); w.title("إعداد NOVA"); w.geometry("560x280"); w.resizable(False,False); w.configure(bg="#0b1220"); w.transient(self); w.grab_set()
        tk.Label(w,text="مفتاح OpenAI API",bg="#0b1220",fg="#40d9e8",font=("Segoe UI",15,"bold")).pack(anchor="e",padx=22,pady=(20,8))
        tk.Label(w,text="أدخل المفتاح مرة واحدة. سيتم حفظه في مخزن بيانات اعتماد Windows.",bg="#0b1220",fg="#d7e3ef",font=("Segoe UI",9)).pack(anchor="e",padx=22,pady=(0,12))
        v=tk.StringVar(); e=tk.Entry(w,textvariable=v,show="•",bg="#111c2e",fg="white",insertbackground="white",relief="flat",font=("Consolas",10)); e.pack(fill="x",padx=22,ipady=9)
        tk.Label(w,text="استخدام API منفصل عن اشتراك ChatGPT. إنشاء المفتاح والفوترة يجب أن يديرهما ولي أمرك بموافقته.",bg="#0b1220",fg="#f0b35a",font=("Segoe UI",9),wraplength=510,justify="right").pack(fill="x",padx=22,pady=12)
        def save():
            k=v.get().strip()
            if len(k)<20: messagebox.showwarning("مفتاح غير صحيح","راجع المفتاح والصقه كاملًا.",parent=w); return
            try:
                keyring.set_password(SERVICE,USERNAME,k); self.client=OpenAI(api_key=k); self.api_label.configure(text="● API متصل",fg="#6ee7a8"); w.destroy(); self.status.set("تم حفظ المفتاح")
            except Exception as ex: messagebox.showerror("فشل الحفظ",str(ex),parent=w)
        ttk.Button(w,text="حفظ",style="Accent.TButton",command=save).pack(side="right",padx=22,pady=8); ttk.Button(w,text="إغلاق",command=w.destroy).pack(side="right",pady=8)

    def set_busy(self,value,status=""):
        self.busy=value; self.status.set(status or ("جاهز" if not value else "جاري العمل..."))
        self.entry.configure(state="disabled" if value else "normal")

    def send(self):
        if self.busy:return
        text=self.entry.get().strip()
        if text:self.entry.delete(0,"end"); self.handle(text)

    def handle(self,text):
        self.add("أنت",text,"user")
        result=calculate(text)
        if result is not None:
            self.last_answer=result; self.add("NOVA","الناتج: "+result,"assistant"); self.status.set("تم الحساب على الجهاز"); return
        n=norm(text)
        prefixes=("افتح ","افتحلي ","شغل ","شغلي ","open ","launch ","start ")
        for prefix in prefixes:
            if n.startswith(prefix):
                target=n[len(prefix):].strip()
                for p in ("تطبيق ","برنامج "):
                    if target.startswith(p): target=target[len(p):]
                if target in SITES:
                    webbrowser.open(SITES[target]); ans="فتحت الموقع في المتصفح الافتراضي."
                elif target.startswith("http://") or target.startswith("https://"):
                    webbrowser.open(target); ans="فتحت الرابط في المتصفح الافتراضي."
                else: ans=launch_app(target)
                self.last_answer=ans; self.add("NOVA",ans,"assistant"); self.status.set("انتهى تنفيذ الأمر"); return
        if self.client is None:
            self.add("NOVA","لإجابة الأسئلة والبحث عن النتائج الحديثة والتعرف على الصوت، أضف مفتاح API من الإعدادات. فتح التطبيقات والحسابات البسيطة يعملان دون مفتاح.","assistant"); return
        self.history.append({"role":"user","content":text}); self.history=self.history[-12:]
        self.set_busy(True,"جاري التفكير والبحث عند الحاجة..."); threading.Thread(target=self.ask,daemon=True).start()

    def ask(self):
        try:
            r=self.client.responses.create(model=MODEL,instructions=SYSTEM,tools=[{"type":"web_search"}],input=self.history,max_output_tokens=1000)
            answer=(r.output_text or "").strip() or "وصلني رد فارغ. جرّب مرة أخرى."
            self.history.append({"role":"assistant","content":answer}); self.history=self.history[-12:]
            self.after(0,lambda:self.done(answer))
        except Exception as e:self.after(0,lambda err=str(e):self.fail(err))

    def done(self,answer):self.last_answer=answer; self.add("NOVA",answer,"assistant"); self.set_busy(False,"تم الرد")
    def fail(self,error):self.add("NOVA","حصل خطأ في الاتصال: "+error+"\nراجع الإنترنت ومفتاح API وحدود استخدام الحساب.","assistant"); self.set_busy(False,"تعذر الاتصال")

    def toggle_record(self):
        if self.busy:return
        if sd is None:
            messagebox.showerror("الميكروفون","مكتبة الصوت غير متاحة في هذه النسخة."); return
        if self.client is None:
            messagebox.showinfo("مفتاح API","التعرف على الصوت يحتاج مفتاح API. أضفه من الإعدادات."); return
        if self.recording:self.stop_record(); return
        self.chunks=[]; self.recording=True; self.mic.configure(text="■ إيقاف التسجيل"); self.status.set("اتكلم الآن، ثم اضغط إيقاف التسجيل")
        def callback(indata,frames,time_info,status):
            with self.lock:self.chunks.append(bytes(indata))
        try:
            self.stream=sd.RawInputStream(samplerate=RATE,channels=1,dtype="int16",callback=callback); self.stream.start()
            self.timer=self.after(MAX_RECORD_SECONDS*1000,lambda:self.stop_record() if self.recording else None)
        except Exception as e:self.recording=False; self.mic.configure(text="🎙 اتكلم"); messagebox.showerror("الميكروفون",str(e))

    def stop_record(self):
        if not self.recording:return
        self.recording=False
        if self.timer:
            try:self.after_cancel(self.timer)
            except Exception:pass
            self.timer=None
        try:self.stream.stop(); self.stream.close(); self.stream=None
        except Exception as e:messagebox.showerror("الصوت",str(e)); return
        with self.lock:data=b"".join(self.chunks)
        self.chunks=[]; self.mic.configure(text="🎙 اتكلم")
        if len(data)<RATE:return self.status.set("التسجيل قصير جدًا")
        self.set_busy(True,"جاري تحويل كلامك إلى نص..."); threading.Thread(target=self.transcribe,args=(data,),daemon=True).start()

    def transcribe(self,data):
        path=None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav",delete=False) as f:path=f.name
            with wave.open(path,"wb") as w:w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(data)
            with open(path,"rb") as f:r=self.client.audio.transcriptions.create(model=TRANSCRIBE_MODEL,file=f,prompt="Egyptian Arabic; app names; English computer terms; football teams.")
            text=(r.text or "").strip()
            if not text:self.after(0,lambda:self.fail("لم أسمع كلامًا واضحًا."))
            else:self.after(0,lambda:self.voice_text(text))
        except Exception as e:self.after(0,lambda err=str(e):self.fail(err))
        finally:
            if path:
                try:os.unlink(path)
                except OSError:pass

    def voice_text(self,text):self.set_busy(False,"تم فهم كلامك"); self.entry.delete(0,"end"); self.handle(text)

    def speak(self):
        if self.busy:return
        if not self.last_answer:return self.status.set("لا يوجد رد سابق")
        if self.client is None:messagebox.showinfo("مفتاح API","قراءة الرد بصوت تحتاج مفتاح API."); return
        self.set_busy(True,"جاري تجهيز الصوت..."); threading.Thread(target=self.speak_worker,args=(self.last_answer[:1200],),daemon=True).start()

    def speak_worker(self,text):
        path=None
        try:
            audio=self.client.audio.speech.create(model=TTS_MODEL,voice="coral",input=text,instructions="Speak clearly and naturally in Egyptian Arabic when the input is Arabic.",response_format="wav")
            with tempfile.NamedTemporaryFile(suffix=".wav",delete=False) as f:path=f.name; f.write(audio.read())
            import winsound; winsound.PlaySound(path,winsound.SND_FILENAME)
            self.after(0,lambda:self.set_busy(False,"انتهت قراءة الرد"))
        except Exception as e:self.after(0,lambda err=str(e):self.fail(err))
        finally:
            if path:
                try:os.unlink(path)
                except OSError:pass

    def close(self):
        if self.recording:
            try:self.stop_record()
            except Exception:pass
        self.destroy()

def main():
    if os.name!="nt": raise SystemExit("NOVA is a Windows desktop application.")
    Nova().mainloop()

if __name__=="__main__":main()
