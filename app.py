import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image
import sqlite3, hashlib, base64, re
from cryptography.fernet import Fernet
from datetime import datetime

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

conn = sqlite3.connect("users.db")
cursor = conn.cursor()

cursor.execute("""CREATE TABLE IF NOT EXISTS users(
username TEXT PRIMARY KEY,
password TEXT,
name TEXT,
email TEXT,
mobile TEXT)""")

cursor.execute("""CREATE TABLE IF NOT EXISTS history(
id INTEGER PRIMARY KEY AUTOINCREMENT,
username TEXT,
action TEXT,
timestamp TEXT)""")

conn.commit()

def hash_password(p): return hashlib.sha256(p.encode()).hexdigest()
def generate_key(k): return base64.urlsafe_b64encode(hashlib.sha256(k.encode()).digest())
def is_valid_email(e): return re.match(r"[^@]+@[^@]+\.[^@]+", e)
def is_valid_mobile(m): return m.isdigit() and len(m) == 10


def encode_image(path, data, out):
    img = Image.open(path)
    encoded = img.copy()
    binary = ''.join(format(ord(i), '08b') for i in data)
    idx = 0
    for r in range(img.height):
        for c in range(img.width):
            pixel = list(img.getpixel((c, r)))
            for n in range(3):
                if idx < len(binary):
                    pixel[n] = pixel[n] & ~1 | int(binary[idx])
                    idx += 1
            encoded.putpixel((c, r), tuple(pixel))
            if idx >= len(binary):
                encoded.save(out)
                return True
    return False

def decode_image(path):
    img = Image.open(path)
    binary = ""
    for r in range(img.height):
        for c in range(img.width):
            pixel = img.getpixel((c, r))
            for n in range(3):
                binary += str(pixel[n] & 1)
    bytes_data = [binary[i:i+8] for i in range(0, len(binary), 8)]
    decoded = ""
    for b in bytes_data:
        decoded += chr(int(b, 2))
        if decoded.endswith("###"):
            break
    return decoded[:-3]


# ── Design Tokens ─────────────────────────────────────────────────────────────
BG            = "#EEF2FF"
CARD_BG       = "#FFFFFF"
CARD_BORDER   = "#E2E8F0"
GLASS_BG      = "#F8FAFF"
ACCENT        = "#6366F1"
ACCENT_HOVER  = "#4F46E5"
TEXT_PRI      = "#1E293B"
TEXT_SEC      = "#64748B"
TEXT_HINT     = "#94A3B8"
BTN_FG        = "#FFFFFF"
ENTRY_BG      = "#F1F5F9"
ENTRY_BORDER  = "#CBD5E1"
SUCCESS_BG    = "#F0FDF4"
SUCCESS_BOR   = "#BBF7D0"
SUCCESS_TEXT  = "#166534"
ERROR_BG      = "#FFF1F2"
ERROR_BOR     = "#FECDD3"
ERROR_TEXT    = "#9F1239"

FH1   = ("Georgia", 26, "bold")
FH2   = ("Georgia", 20, "bold")
FBODY = ("Helvetica Neue", 13)
FSML  = ("Helvetica Neue", 11)
FMONO = ("Courier New", 11)


# ── Widget factories ──────────────────────────────────────────────────────────
def mk_entry(parent, placeholder="", show=""):
    return ctk.CTkEntry(
        parent, placeholder_text=placeholder, show=show,
        justify="center", font=FBODY,
        fg_color=ENTRY_BG, border_color=ENTRY_BORDER,
        text_color=TEXT_PRI, placeholder_text_color=TEXT_HINT,
        border_width=1, corner_radius=10, height=42,
    )

def mk_btn(parent, text, cmd, color=ACCENT, hover=ACCENT_HOVER, height=44):
    return ctk.CTkButton(
        parent, text=text, command=cmd, height=height,
        fg_color=color, hover_color=hover, text_color=BTN_FG,
        font=("Helvetica Neue", 13, "bold"), corner_radius=12,
    )

def mk_ghost(parent, text, cmd, height=40):
    return ctk.CTkButton(
        parent, text=text, command=cmd, height=height,
        fg_color="transparent", hover_color="#F1F5F9",
        text_color=TEXT_SEC, font=FBODY,
        corner_radius=10, border_width=1, border_color=CARD_BORDER,
    )

def mk_card(parent):
    return ctk.CTkFrame(parent, fg_color=CARD_BG,
                        corner_radius=18, border_width=1, border_color=CARD_BORDER)

def mk_divider(parent):
    ctk.CTkFrame(parent, height=1, fg_color=CARD_BORDER).pack(fill="x", padx=20, pady=6)


# ── Scrollable page factory ───────────────────────────────────────────────────
def scrollable_page(root):
    sf = ctk.CTkScrollableFrame(
        root, fg_color=BG, corner_radius=0,
        scrollbar_button_color="#C7D2FE",
        scrollbar_button_hover_color=ACCENT,
    )
    sf.pack(fill="both", expand=True)
    sf.grid_columnconfigure(0, weight=1)
    return sf


# ── App ───────────────────────────────────────────────────────────────────────
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Stegano Pro")
        self.geometry("700x780")
        self.minsize(420, 500)
        self.resizable(True, True)
        self.configure(fg_color=BG)
        self.current_user = None
        self.file_path = None
        self.show_login()

    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def log(self, action):
        cursor.execute("INSERT INTO history VALUES(NULL,?,?,?)",
                       (self.current_user, action,
                        datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()

    def _padded_card(self, parent, padx=40, pady=(8, 16)):
        card = mk_card(parent)
        card.pack(fill="x", padx=padx, pady=pady)
        return card

    # ── Header ────────────────────────────────────────────────────────────────
    def _header(self, parent, title, subtitle="", back_cmd=None, compact=False):
        """
        compact=True  → fixed 46px topbar (encode / decode / profile / history)
        compact=False → tall hero header (login)
        """
        if compact:
            # ── Slim fixed-height bar, packed OUTSIDE the scrollable frame ──
            # We pack into self (the root window) so it never scrolls and
            # pack_propagate(False) + height=46 locks the height absolutely.
            bar = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=0,
                               border_width=0, height=46)
            bar.pack(fill="x")
            bar.pack_propagate(False)          # ← prevents children from stretching bar

            # 3-column grid: [back btn] [title] [mirror spacer]
            bar.grid_columnconfigure(0, minsize=90)
            bar.grid_columnconfigure(1, weight=1)
            bar.grid_columnconfigure(2, minsize=90)
            bar.grid_rowconfigure(0, weight=1)

            if back_cmd:
                ctk.CTkButton(
                    bar, text="← Back", command=back_cmd,
                    width=80, height=30, anchor="w",
                    fg_color="transparent", hover_color="#E2E8F0",
                    text_color=TEXT_SEC, font=FSML, corner_radius=8,
                ).grid(row=0, column=0, sticky="w", padx=(10, 0))
            # else column 0 stays empty — mirror spacer keeps title centred

            ctk.CTkLabel(bar, text=title,
                         font=("Georgia", 15, "bold"),
                         text_color=TEXT_PRI, anchor="center",
                         ).grid(row=0, column=1, sticky="ew")

            # thin separator line
            ctk.CTkFrame(parent, height=1, fg_color=CARD_BORDER).pack(fill="x")
            return

        # ── Full hero header (login screen only) ──────────────────────────────
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=30, pady=(20, 4))
        hdr.grid_columnconfigure(1, weight=1)

        if back_cmd:
            ctk.CTkButton(
                hdr, text="← Back", command=back_cmd,
                width=80, height=32, anchor="w",
                fg_color="transparent", hover_color="#E2E8F0",
                text_color=TEXT_SEC, font=FSML, corner_radius=8,
            ).grid(row=0, column=0, sticky="w")
        else:
            ctk.CTkFrame(hdr, width=80, fg_color="transparent").grid(row=0, column=0)

        center = ctk.CTkFrame(hdr, fg_color="transparent")
        center.grid(row=0, column=1, sticky="ew")
        ctk.CTkLabel(center, text=title, font=FH1, text_color=TEXT_PRI).pack()
        if subtitle:
            ctk.CTkLabel(center, text=subtitle, font=FSML,
                         text_color=TEXT_SEC).pack(pady=(2, 0))

        ctk.CTkFrame(hdr, width=80, fg_color="transparent").grid(row=0, column=2)

    # ── Login ─────────────────────────────────────────────────────────────────
    def show_login(self):
        self.clear()
        page = scrollable_page(self)

        logo = ctk.CTkFrame(page, fg_color="transparent")
        logo.pack(pady=(50, 8))
        ctk.CTkLabel(logo, text="🔒", font=("Arial", 48)).pack()
        ctk.CTkLabel(logo, text="Stegano Pro", font=FH1, text_color=ACCENT).pack()
        ctk.CTkLabel(logo, text="Hide messages inside images",
                     font=FSML, text_color=TEXT_SEC).pack(pady=(2, 0))

        card = self._padded_card(page, padx=60, pady=(16, 50))
        ctk.CTkLabel(card, text="Welcome back", font=FH2,
                     text_color=TEXT_PRI).pack(pady=(24, 4))
        ctk.CTkLabel(card, text="Sign in to your account",
                     font=FSML, text_color=TEXT_SEC).pack(pady=(0, 16))

        self.username = mk_entry(card, "Username")
        self.username.pack(fill="x", padx=30, pady=6)

        self.password = mk_entry(card, "Password", show="*")
        self.password.pack(fill="x", padx=30, pady=6)

        mk_btn(card, "Sign In", self.login).pack(fill="x", padx=30, pady=(14, 6))
        mk_ghost(card, "Create an account →",
                 self.show_register).pack(fill="x", padx=30, pady=(0, 24))

    def login(self):
        cursor.execute("SELECT * FROM users WHERE username=? AND password=?",
                       (self.username.get(), hash_password(self.password.get())))
        user = cursor.fetchone()
        if user:
            self.current_user = user[0]
            self.dashboard()
        else:
            messagebox.showerror("Error", "Invalid credentials")

    # ── Register ──────────────────────────────────────────────────────────────
    def show_register(self):
        self.clear()
        # header packed directly into self (root), scroll below it
        self._header(self, "Create Account", back_cmd=self.show_login, compact=True)
        page = scrollable_page(self)

        card = self._padded_card(page, padx=60, pady=(12, 50))
        fields = [
            ("Full Name",          "name",     ""),
            ("Email Address",      "email",    ""),
            ("Mobile (10 digits)", "mobile",   ""),
            ("Username",           "new_user", ""),
            ("Password",           "new_pass", "*"),
            ("Confirm Password",   "confirm",  "*"),
        ]
        for label, attr, show in fields:
            e = mk_entry(card, label, show=show)
            setattr(self, attr, e)
            e.pack(fill="x", padx=30, pady=5)

        mk_btn(card, "Register", self.register).pack(fill="x", padx=30, pady=(14, 6))
        mk_ghost(card, "Already have an account? Sign in",
                 self.show_login).pack(fill="x", padx=30, pady=(0, 24))

    def register(self):
        if not is_valid_email(self.email.get()):
            return messagebox.showerror("Error", "Invalid Email")
        if not is_valid_mobile(self.mobile.get()):
            return messagebox.showerror("Error", "Invalid Mobile (10 digits)")
        if self.new_pass.get() != self.confirm.get():
            return messagebox.showerror("Error", "Passwords do not match")
        try:
            cursor.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                           (self.new_user.get(), hash_password(self.new_pass.get()),
                            self.name.get(), self.email.get(), self.mobile.get()))
            conn.commit()
            messagebox.showinfo("Success", "Account created! Please sign in.")
            self.show_login()
        except Exception:
            messagebox.showerror("Error", "Username already exists")

    # ── Dashboard ─────────────────────────────────────────────────────────────
    def dashboard(self):
        self.clear()

        topbar = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=0,
                              border_width=0, height=52)
        topbar.pack(fill="x")
        topbar.pack_propagate(False)
        ctk.CTkLabel(topbar, text="🔒  Stegano Pro",
                     font=("Georgia", 15, "bold"), text_color=ACCENT,
                     ).pack(side="left", padx=20)
        ctk.CTkButton(topbar, text="📜 History", command=self.show_history,
                      width=100, height=32, fg_color="transparent",
                      hover_color="#EEF2FF", text_color=TEXT_SEC,
                      font=FSML, corner_radius=8).pack(side="right", padx=6)
        ctk.CTkButton(topbar, text="👤 Profile", command=self.show_profile,
                      width=100, height=32, fg_color="transparent",
                      hover_color="#EEF2FF", text_color=TEXT_SEC,
                      font=FSML, corner_radius=8).pack(side="right", padx=2)

        page = scrollable_page(self)

        greet = ctk.CTkFrame(page, fg_color="transparent")
        greet.pack(pady=(36, 10))
        ctk.CTkLabel(greet, text=f"Hello, {self.current_user} 👋",
                     font=FH1, text_color=TEXT_PRI).pack()
        ctk.CTkLabel(greet, text="What would you like to do today?",
                     font=FSML, text_color=TEXT_SEC).pack(pady=(4, 0))

        cards_frame = ctk.CTkFrame(page, fg_color="transparent")
        cards_frame.pack(fill="x", padx=40, pady=10)
        cards_frame.grid_columnconfigure(0, weight=1)
        cards_frame.grid_columnconfigure(1, weight=1)

        self._action_card(cards_frame, "🖼️", "Encode",
                          "Hide a secret message\ninside an image",
                          self.encode_ui, col=0)
        self._action_card(cards_frame, "🔍", "Decode",
                          "Reveal a hidden message\nfrom an image",
                          self.decode_ui, col=1)

        mk_ghost(page, "Sign out", self.show_login).pack(
            fill="x", padx=100, pady=(16, 50))

    def _action_card(self, parent, icon, title, desc, cmd, col=0):
        padx = (0, 8) if col == 0 else (8, 0)
        card = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=18,
                            border_width=1, border_color=CARD_BORDER)
        card.grid(row=0, column=col, sticky="nsew", padx=padx, pady=4)
        ctk.CTkLabel(card, text=icon, font=("Arial", 38)).pack(pady=(28, 6))
        ctk.CTkLabel(card, text=title, font=("Georgia", 16, "bold"),
                     text_color=TEXT_PRI).pack()
        ctk.CTkLabel(card, text=desc, font=FSML,
                     text_color=TEXT_SEC, justify="center").pack(pady=6)
        mk_btn(card, f"Open {title}", cmd, height=38).pack(
            fill="x", padx=24, pady=(4, 24))

    # ── Profile ───────────────────────────────────────────────────────────────
    def show_profile(self):
        self.clear()
        self._header(self, "My Profile", back_cmd=self.dashboard, compact=True)
        page = scrollable_page(self)

        card = self._padded_card(page, padx=60, pady=(12, 50))
        user = cursor.execute(
            "SELECT name,email,mobile FROM users WHERE username=?",
            (self.current_user,)).fetchone()

        ctk.CTkLabel(card, text="👤", font=("Arial", 48)).pack(pady=(24, 4))
        ctk.CTkLabel(card, text=self.current_user, font=FH2,
                     text_color=ACCENT).pack()
        mk_divider(card)

        for lbl, val in [("Full Name", user[0]), ("Email", user[1]), ("Mobile", user[2])]:
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=30, pady=4)
            ctk.CTkLabel(row, text=lbl, font=FSML, text_color=TEXT_SEC,
                         width=80, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=val, font=FBODY,
                         text_color=TEXT_PRI, anchor="w").pack(side="left", padx=10)

        mk_ghost(card, "← Back to Dashboard", self.dashboard).pack(
            fill="x", padx=30, pady=(20, 24))

    # ── History ───────────────────────────────────────────────────────────────
    def show_history(self):
        self.clear()
        self._header(self, "Activity History", back_cmd=self.dashboard, compact=True)
        page = scrollable_page(self)

        rows = cursor.execute(
            "SELECT action,timestamp FROM history WHERE username=?",
            (self.current_user,)).fetchall()

        content = ctk.CTkFrame(page, fg_color="transparent")
        content.pack(fill="x", padx=40, pady=8)

        if not rows:
            ctk.CTkLabel(content, text="No activity yet.",
                         font=FBODY, text_color=TEXT_SEC).pack(pady=30)
        else:
            for action, ts in reversed(rows):
                item = ctk.CTkFrame(content, fg_color=CARD_BG, corner_radius=12,
                                    border_width=1, border_color=CARD_BORDER)
                item.pack(fill="x", pady=5)
                icon = "🔏" if action == "Encoded" else "🔓"
                ctk.CTkLabel(item, text=f"{icon}  {action}",
                             font=("Helvetica Neue", 13, "bold"),
                             text_color=ACCENT).pack(side="left", padx=16, pady=12)
                ctk.CTkLabel(item, text=ts, font=FSML,
                             text_color=TEXT_SEC).pack(side="right", padx=16)

        mk_ghost(page, "← Back to Dashboard", self.dashboard).pack(
            fill="x", padx=100, pady=(12, 50))

    # ── Image loader ──────────────────────────────────────────────────────────
    def load_image(self):
        path = filedialog.askopenfilename(
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp")])
        if not path:
            return
        self.file_path = path
        img = Image.open(path)
        self.tk_img = ctk.CTkImage(light_image=img, size=(220, 160))
        self.preview.configure(image=self.tk_img, text="")

    # ── Encode UI ─────────────────────────────────────────────────────────────
    def encode_ui(self):
        self.clear()
        self.file_path = None
        # header packed into self (root window) — fixed height, never scrolls
        self._header(self, "Encode Message", back_cmd=self.dashboard, compact=True)
        page = scrollable_page(self)

        card = self._padded_card(page, padx=40, pady=(12, 50))

        self.preview = ctk.CTkLabel(
            card, text="Click below to select an image",
            height=160, corner_radius=12,
            fg_color=GLASS_BG, text_color=TEXT_HINT, font=FSML,
        )
        self.preview.pack(fill="x", padx=30, pady=(16, 8))

        mk_btn(card, "🖼️  Select Image", self.load_image,
               color="#8B5CF6", hover="#7C3AED", height=38).pack(
            fill="x", padx=30, pady=4)

        mk_divider(card)

        ctk.CTkLabel(card, text="Secret Message", font=FSML,
                     text_color=TEXT_SEC, anchor="w").pack(anchor="w", padx=30)
        self.msg = ctk.CTkTextbox(
            card, height=110, corner_radius=10,
            fg_color=ENTRY_BG, border_color=ENTRY_BORDER, border_width=1,
            font=FMONO, text_color=TEXT_PRI,
        )
        self.msg.pack(fill="x", padx=30, pady=(4, 8))

        self.key = mk_entry(card, "🔑  Encryption Key (passphrase)", show="*")
        self.key.pack(fill="x", padx=30, pady=6)

        mk_btn(card, "🔏  Encode & Save Image",
               self.encode_action).pack(fill="x", padx=30, pady=(14, 24))

    def encode_action(self):
        if not self.file_path:
            return messagebox.showwarning("No Image", "Please select an image first.")
        save = filedialog.asksaveasfilename(
            defaultextension=".png", filetypes=[("PNG Image", "*.png")])
        if not save:
            return
        msg = self.msg.get("1.0", "end").strip()
        enc = Fernet(generate_key(self.key.get())).encrypt(msg.encode()).decode() + "###"
        if encode_image(self.file_path, enc, save):
            self.log("Encoded")
            messagebox.showinfo("✅ Success", "Message encoded and image saved!")

    # ── Decode UI ─────────────────────────────────────────────────────────────
    def decode_ui(self):
        self.clear()
        self.file_path = None
        # header packed into self (root window) — fixed height, never scrolls
        self._header(self, "Decode Message", back_cmd=self.dashboard, compact=True)
        page = scrollable_page(self)

        card = self._padded_card(page, padx=40, pady=(12, 50))

        self.preview = ctk.CTkLabel(
            card, text="Click below to select an image",
            height=160, corner_radius=12,
            fg_color=GLASS_BG, text_color=TEXT_HINT, font=FSML,
        )
        self.preview.pack(fill="x", padx=30, pady=(16, 8))

        mk_btn(card, "🖼️  Select Image", self.load_image,
               color="#8B5CF6", hover="#7C3AED", height=38).pack(
            fill="x", padx=30, pady=4)

        mk_divider(card)

        self.key = mk_entry(card, "🔑  Decryption Key (passphrase)", show="*")
        self.key.pack(fill="x", padx=30, pady=10)

        mk_btn(card, "🔓  Decode Message",
               self.decode_action).pack(fill="x", padx=30, pady=(8, 12))

        mk_divider(card)

        ctk.CTkLabel(card, text="Decoded Message", font=FSML,
                     text_color=TEXT_SEC, anchor="w").pack(
            anchor="w", padx=30, pady=(8, 2))

        self.result_frame = ctk.CTkFrame(
            card, fg_color=GLASS_BG, corner_radius=12,
            border_width=1, border_color=ENTRY_BORDER,
        )
        self.result_frame.pack(fill="x", padx=30, pady=(0, 24))

        self.result_box = ctk.CTkTextbox(
            self.result_frame, height=120, corner_radius=10,
            fg_color="transparent", border_width=0,
            font=FMONO, text_color=TEXT_HINT, wrap="word", state="disabled",
        )
        self.result_box.pack(fill="x", padx=4, pady=4)
        self._set_result("Decoded message will appear here…", success=None)

    def _set_result(self, text, success):
        self.result_box.configure(state="normal")
        self.result_box.delete("1.0", "end")
        self.result_box.insert("1.0", text)
        self.result_box.configure(state="disabled")
        if success is True:
            self.result_frame.configure(fg_color=SUCCESS_BG, border_color=SUCCESS_BOR)
            self.result_box.configure(text_color=SUCCESS_TEXT)
        elif success is False:
            self.result_frame.configure(fg_color=ERROR_BG, border_color=ERROR_BOR)
            self.result_box.configure(text_color=ERROR_TEXT)
        else:
            self.result_frame.configure(fg_color=GLASS_BG, border_color=ENTRY_BORDER)
            self.result_box.configure(text_color=TEXT_HINT)

    def decode_action(self):
        if not self.file_path:
            return messagebox.showwarning("No Image", "Please select an image first.")
        hidden = decode_image(self.file_path)
        try:
            msg = Fernet(generate_key(self.key.get())).decrypt(hidden.encode()).decode()
            self.log("Decoded")
            self._set_result(msg, success=True)
        except Exception:
            self._set_result("⚠️  Wrong key or no hidden data found.", success=False)


if __name__ == "__main__":
    app = App()
    app.mainloop()
