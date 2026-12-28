"""Windows floating panel. Qt widgets and native hotkey stay on the GUI thread."""

import ctypes
from ctypes import wintypes
import json
import logging
import sys
import threading
import time
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QPoint
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QLinearGradient, QTextCursor, QPainterPath
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSlider,
    QSystemTrayIcon,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QSizePolicy,
)
from coach_bridge import ROOT, Chat, Game, encode, local_json, session, start_api, PREVIEWS, WRITES
from coach_actions import Actions, identity

DATA = ROOT / "coach-data"
API = "http://127.0.0.1:5120/api/v1/"
HOTKEY = "Ctrl+Alt+F"
PINK = "#ffacc8"
BLUE = "#97dfff"
MINT = "#68e2c2"
MUTED = "#a5b4c8"
STYLE = """
QWidget {font:14px 'Microsoft YaHei UI'; color:#edf4ff; background:transparent;}
QFrame#panel, QDialog {background:#101621;border:1px solid #455266;border-radius:16px;}
QFrame#card {background:#1a2433;border:1px solid #2b384c;border-radius:12px;}
QFrame#compose {background:#1b2636;border:1px solid #465970;border-radius:13px;}
QFrame#warning {background:#36282a;border:1px solid #84564c;border-radius:10px;}
QPushButton {background:#202c3d;border:1px solid #334259;border-radius:8px;padding:6px 10px;color:#dce8f8;font-size:13px;}
QPushButton:hover {background:#35475e;border-color:#5f7998;}
QPushButton:pressed{background:#485c77}
QPushButton:disabled{color:#697b91;background:#17202f;border-color:#263344}
QPushButton#plain {background:transparent;border:0;color:#b7c4d9;padding:4px 7px;}
QPushButton#plain:hover {background:#273547;color:white;}
QPushButton#send {background:#96e0ff;color:#092335;border:0;font-weight:bold;padding:7px 16px;}
QPushButton#send:hover{background:#c2eeff}
QPushButton#confirm {background:#ffba93;color:#37170c;border:0;font-weight:bold;}
QPushButton#mode:checked{background:#253e51;border-color:#6598b7;color:#bdeaff}
QPushButton#plan:checked{background:#47352e;border-color:#ad7554;color:#ffca9f}
QTextEdit, QTextBrowser {border:none;selection-background-color:#395477;font-size:15px;}
QScrollArea {border:none}
QScrollBar:vertical{background:transparent;width:6px;}
QScrollBar::handle:vertical{background:#445468;border-radius:3px;min-height:24px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0px}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:none}
QSlider::groove:horizontal{height:4px;border-radius:2px;background:#35445a;}
QSlider::sub-page:horizontal{background:#8dc6e6;border-radius:2px}
QSlider::handle:horizontal{width:11px;margin:-4px 0;background:#c1e9ff;border-radius:5px;}
QMenu{background:#182335;border:1px solid #35445a;padding:4px;}
QMenu::item{padding:6px 16px}
QMenu::item:selected{background:#334963}
QToolTip{background:#233048;color:#fff;border:1px solid #4a6079;padding:5px}
"""


def task(fn):
    threading.Thread(target=fn, daemon=True).start()


def label(text="", size=13, color=MUTED, bold=False):
    b = QLabel(text)
    b.setTextFormat(Qt.PlainText)
    b.setStyleSheet(f"font-size:{size}px;color:{color};font-weight:{'bold' if bold else 'normal'};")
    return b


def btn(text, fn, kind="", tip=""):
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip(tip)
    b.setAutoDefault(False)
    b.clicked.connect(fn)
    return b


def layout(parent, vertical=False, margin=0, space=8):
    x = (QVBoxLayout if vertical else QHBoxLayout)(parent)
    x.setContentsMargins(margin, margin, margin, margin)
    x.setSpacing(space)
    return x


def frame(name):
    f = QFrame()
    f.setObjectName(name)
    return f


def badge():
    px = QPixmap(80, 80)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#9ee1fc"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 76, 76, 21, 21)
    p.setPen(QPen(QColor("#13344e"), 4))
    p.drawRoundedRect(15, 21, 50, 38, 3, 3)
    p.drawLine(40, 22, 40, 58)
    p.drawEllipse(QPoint(40, 40), 9, 9)
    p.drawRect(15, 33, 7, 14)
    p.drawRect(58, 33, 7, 14)
    p.end()
    return px


class Header(QWidget):
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemMove()


class Fixture(QFrame):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor("#602043"))
        g.setColorAt(0.65, QColor("#38243f"))
        g.setColorAt(1, QColor("#203753"))
        p.setBrush(g)
        p.setPen(Qt.NoPen)
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), 13, 13)
        p.drawPath(path)
        p.setClipPath(path)
        p.setPen(QPen(QColor(170, 211, 239, 52), 1.4))
        p.setBrush(Qt.NoBrush)
        p.translate(self.width() - 50, self.height() / 2)
        p.rotate(-18)
        p.drawRect(-77, -48, 154, 96)
        p.drawLine(0, -48, 0, 48)
        p.drawEllipse(QPoint(0, 0), 16, 16)
        for x in [-77, 51]:
            p.drawRect(x, -24, 26, 48)
        p.end()


class Input(QTextEdit):
    submit = pyqtSignal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Enter, Qt.Key_Return) and not e.modifiers() & Qt.ShiftModifier:
            self.submit.emit()
        else:
            super().keyPressEvent(e)


class Message(QTextBrowser):
    """No remote embeds or clickable commands in chat output."""

    def loadResource(self, *args):
        return None

    def __init__(self):
        super().__init__()
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(1)
        self.document().documentLayout().documentSizeChanged.connect(self.fit)

    def fit(self, size):
        self.setFixedHeight(int(size.height()) + 7)

    def wheelEvent(self, event):
        event.ignore()


class Review(QDialog):
    def __init__(self, parent, title, body, raw=None):
        super().__init__(parent, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("助理教练 · 操作确认")
        self.resize(min(470, parent.width()), min(560, parent.height()))
        v = layout(self, True, 17, 12)
        v.addWidget(label(title, 18, "#ffca9f", True))
        self.body = QTextBrowser()
        self.body.setPlainText(body)
        v.addWidget(self.body, 1)
        if raw:
            details = btn("查看完整参数", lambda: self.flip(details, body, raw))
            details.setCheckable(True)
            v.addWidget(details)
        row = layout(None)
        cancel = btn("取消", self.reject)
        ok = btn("确认写入游戏", self.accept, "confirm")
        row.addWidget(cancel)
        row.addStretch()
        row.addWidget(ok)
        v.addLayout(row)
        cancel.setFocus()
        cancel.setDefault(True)

    def flip(self, b, body, raw):
        self.body.setPlainText(raw if b.isChecked() else body)
        b.setText("返回预览" if b.isChecked() else "查看完整参数")


class Window(QWidget):
    state = pyqtSignal(object)
    progress = pyqtSignal(str)
    chunk = pyqtSignal(str)
    finished = pyqtSignal(object)
    question = pyqtSignal(object)

    def __init__(self):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("FM27 · AI 助理教练")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowIcon(QIcon(badge()))
        self.game, self.chat = Game(), Chat()
        self.actions = Actions(self.game)
        self.busy = self.writing = self.polling = self.closing = False
        self.context = None
        self.thread_key = None
        self.history = []
        self.active = None
        self.cancel = threading.Event()
        self.last_fixture = None
        self.form = []
        self.seen = 0
        self.state.connect(self.render_state)
        self.progress.connect(self.notice)
        self.chunk.connect(self.stream)
        self.finished.connect(self.finish)
        self.question.connect(self.ask_more)
        self.build()
        self.setMinimumSize(404, 555)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(440, min(728, screen.height() - 38))
        self.move(screen.right() - self.width() - 24, max(10, screen.center().y() - self.height() // 2))
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("FM27 助理教练 · " + HOTKEY)
        menu = QMenu(self)
        menu.addAction("显示 / 隐藏", self.toggle)
        menu.addAction("退出助理教练", self.close)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.toggle() if reason == QSystemTrayIcon.Trigger else None
        )
        self.tray.show()
        self.hk = ctypes.windll.user32.RegisterHotKey(int(self.winId()), 71, 0x4003, ord("F"))
        if not self.hk:
            self.keylabel.setText("快捷键占用 · 用托盘")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(6500)
        self.refresh()

    def build(self):
        shell = layout(self, True, 0)
        panel = frame("panel")
        shell.addWidget(panel)
        v = layout(panel, True, 16, 11)
        top = Header()
        top.setCursor(Qt.SizeAllCursor)
        row = layout(top)
        logo = QLabel()
        logo.setPixmap(badge().scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setFixedSize(36, 36)
        row.addWidget(logo)
        title = layout(None, True, 0, 0)
        title.addWidget(label("AI 助理教练", 17, "#f4f8ff", True))
        title.addWidget(label("FM27   /   CODEX", 10, BLUE, True))
        row.addLayout(title)
        row.addStretch()
        self.keylabel = label(HOTKEY, 11)
        self.keylabel.setToolTip("全局快捷键，显示或隐藏悬浮窗")
        row.addWidget(self.keylabel)
        row.addWidget(btn("—", self.hide, "plain", "隐藏到托盘"))
        row.addWidget(btn("✕", self.close, "plain", "退出助理教练"))
        v.addWidget(top)
        card = Fixture()
        block = layout(card, True, 13, 4)
        line = layout(None)
        self.club = label("连接 Football Manager…", 18, "white", True)
        self.club.setMinimumWidth(0)
        self.date = label("", 13, "#daecff", True)
        line.addWidget(self.club, 1)
        line.addWidget(self.date)
        block.addLayout(line)
        self.fixture = label("正在读取本机存档", 13, "#f2dbe6")
        self.fixture.setMinimumWidth(0)
        block.addWidget(self.fixture)
        v.addWidget(card)
        row = layout(None)
        self.advice = btn("仅建议", lambda: self.mode(False), "mode", "只读分析，你来操作")
        self.plan = btn("预览后执行", lambda: self.mode(True), "plan", "先预览，再由你点击确认写入")
        for b in (self.advice, self.plan):
            b.setCheckable(True)
            row.addWidget(b)
        self.advice.setChecked(True)
        row.addStretch()
        self.new = btn("新对话 ＋", self.reset, "plain", "开始新对话，保留旧记录")
        row.addWidget(self.new)
        v.addLayout(row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.wall = QWidget()
        self.cards = layout(self.wall, True, 1, 10)
        self.cards.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.wall)
        v.addWidget(self.scroll, 1)
        self.prompts = layout(None, False, 0, 6)
        self.chips = []
        for i in range(4):
            b = btn("", lambda _, idx=i: self.quick(idx))
            self.chips.append(b)
            self.prompts.addWidget(b)
        v.addLayout(self.prompts)
        self.bar = frame("warning")
        row = layout(self.bar, False, 8)
        self.pending_label = label("", 13, "#ffd2ad", True)
        row.addWidget(self.pending_label, 1)
        row.addWidget(btn("放弃", self.discard, "plain"))
        row.addWidget(btn("核对方案", self.review, "confirm"))
        v.addWidget(self.bar)
        self.bar.hide()
        compose = frame("compose")
        inner = layout(compose, True, 9, 4)
        self.editor = Input()
        self.editor.setAcceptRichText(False)
        self.editor.setFixedHeight(61)
        self.editor.submit.connect(self.send)
        inner.addWidget(self.editor)
        row = layout(None)
        self.info = label("连接中", 12, BLUE)
        self.info.setMinimumWidth(0)
        row.addWidget(self.info, 1)
        self.go = btn("发送  ↑", self.send, "send")
        row.addWidget(self.go)
        inner.addLayout(row)
        v.addWidget(compose)
        row = layout(None)
        row.addWidget(label("透明度", 11))
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(60, 100)
        self.opacity.setValue(98)
        self.opacity.setFixedWidth(74)
        self.opacity.valueChanged.connect(lambda v: self.setWindowOpacity(v / 100))
        row.addWidget(self.opacity)
        row.addStretch()
        self.histbtn = btn("历史记录", self.browse, "plain")
        row.addWidget(self.histbtn)
        row.addWidget(btn("刷新", self.refresh, "plain"))
        row.addWidget(QSizeGrip(self))
        v.addLayout(row)
        self.setWindowOpacity(0.98)
        self.set_prompts(False)
        self.redraw()

    def notice(self, text):
        self.info.setText(
            self.info.fontMetrics().elidedText(text, Qt.ElideRight, max(190, self.width() - 148))
        )
        self.info.setToolTip(text)

    def nativeEvent(self, kind, msg):
        event = wintypes.MSG.from_address(int(msg))
        if event.message == 0x8277:
            QTimer.singleShot(0, self.reveal)
            return True, 0
        if event.message == 0x312 and event.wParam == 71:
            QTimer.singleShot(0, self.toggle)
            return True, 0
        return super().nativeEvent(kind, msg)

    def toggle(self):
        if QApplication.activeModalWidget():
            QApplication.activeModalWidget().raise_()
            return
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.reveal()

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.editor.setFocus()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def refresh(self):
        if self.polling or self.busy or self.closing or QApplication.activeModalWidget():
            return
        if self.actions.pending and time.monotonic() > self.actions.pending.expires:
            self.discard()
            self.notice("方案已过期，请重新预览。")
        self.polling = True

        def work():
            try:
                start_api()
                status = local_json(API + "status", 22)
                if not status.get("isSaveLoaded") or not status.get("club"):
                    self.state.emit(
                        (None, "请载入生涯" if status.get("isGameRunning") else "等待启动 FM27", "")
                    )
                    return
                if status.get("isProcessing"):
                    self.state.emit((None, "游戏处理中", "稍后自动刷新"))
                    return
                key = (session(), status["club"], status["gameDate"])
                if not key[0]:
                    raise ValueError("存档名称不可用")
                live = None
                try:
                    live = local_json(API + "matches/live", 10)
                except (OSError, ValueError):
                    pass
                if live and live.get("opponent"):
                    detail = f"比赛中   {live.get('clock','')}    {live.get('goalsFor','–')}  :  {live.get('goalsAgainst','–')}    {live['opponent']}"
                else:
                    if not self.last_fixture or key != self.last_fixture[0] or time.time() - self.seen > 90:
                        try:
                            m = local_json(API + "matches", 20)
                        except (OSError, ValueError):
                            m = {}
                        upcoming = m.get("upcoming") or []
                        u = upcoming[0] if upcoming else {}
                        venue = {"Home": "主场", "Away": "客场"}.get(u.get("venue"), "中立")
                        line = (
                            f"下一场   {u['date'][5:]}   {venue}  ·  {u['opponent']}    {u.get('competition','')}"
                            if u
                            else "近期暂无赛程"
                        )
                        self.last_fixture = (key, line, m.get("played", [])[-5:])
                        self.seen = time.time()
                    detail = self.last_fixture[1]
                self.state.emit((key, key[1], detail))
            except Exception as exc:
                self.state.emit((None, "暂时无法连接", str(exc)[:90]))

        task(work)

    def render_state(self, data):
        self.polling = False
        if self.busy or self.closing:
            return
        key, club, detail = data
        self.club.setText(club)
        self.date.setText(key[2].replace("-", ".") if key else "")
        self.fixture.setText(self.fixture.fontMetrics().elidedText(detail, Qt.ElideRight, self.width() - 69))
        self.fixture.setToolTip(detail)
        self.form = self.last_fixture[2] if self.last_fixture and self.last_fixture[0] == key else []
        if key != self.context:
            self.discard()
            self.chat.close()
            previous = self.context
            self.context = key
            self.thread_key = None
            if not key or not previous or key[:2] != previous[:2]:
                self.load_history()
                self.redraw()
            self.club.setToolTip("当前存档 · " + key[0] if key else club)
        if key:
            self.notice("●  已连接   ·   Enter 发送，Shift+Enter 换行")
        else:
            self.notice("未连接生涯 · 检查游戏与插件")

    def set_prompts(self, allow):
        self.editor.setPlaceholderText(
            "想调整什么？先生成预览，确认后才会执行。" if allow else "问我阵容、战术或比赛表现…"
        )
        for b, title in zip(
            self.chips,
            (
                ("改战术", "调训练", "换人", "临场指令")
                if allow
                else ("推荐首发", "战术体检", "近五场", "临场分析")
            ),
        ):
            b.setText(title)

    def mode(self, allow):
        self.plan.setChecked(allow)
        self.advice.setChecked(not allow)
        self.set_prompts(allow)
        self.discard()
        self.notice("只预览，确认后写入" if allow else "只读模式 · 不会修改游戏")

    def quick(self, i):
        if self.plan.isChecked():
            self.editor.setPlainText(
                [
                    "预览将当前战术的心态调整为",
                    "预览调整以下球员的训练强度：",
                    "请先读取实时比赛，预览换人：",
                    "预览本场比赛的临场调整：",
                ][i]
            )
            self.editor.moveCursor(QTextCursor.End)
            self.editor.setFocus()
        else:
            self.editor.setPlainText(
                [
                    "结合下一场对手、战术和体能，推荐首发和替补。",
                    "检查当前战术和阵容适配，给出最重要的三条建议。",
                    "复盘最近五场正式比赛，结合双方 xG、射门和阵型分析。",
                    "读取正在进行的比赛，分析比分、体能和场面，给我换人和指令建议。",
                ][i]
            )
            self.send()

    def paths(self):
        if not self.context:
            return []
        import hashlib

        name = hashlib.sha256(encode(self.context[:2]).encode()).hexdigest()[:18]
        self.folder = DATA / name
        return sorted(self.folder.glob("*.json"), reverse=True)

    def load_history(self, path=None):
        paths = self.paths()
        self.file = path or (paths[0] if paths else None)
        self.history = []
        if self.file:
            try:
                self.history = json.loads(self.file.read_text("utf8"))["messages"]
            except (ValueError, OSError, KeyError):
                self.file = None
                self.notice("读取会话失败，已新建对话")

    def save(self):
        if not self.context:
            return
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if not self.file:
                self.file = self.folder / (
                    time.strftime("%Y%m%d-%H%M%S") + "-" + str(time.time_ns() % 100000) + ".json"
                )
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(encode({"career": self.context, "messages": self.history}), encoding="utf8")
            tmp.replace(self.file)
        except OSError as exc:
            self.notice("无法保存历史：" + str(exc))

    def browse(self):
        menu = QMenu(self)
        for f in self.paths():
            try:
                obj = json.loads(f.read_text("utf8"))
                title = obj["messages"][0][1].replace("&", "&&").replace("\n", " ")[:18]
                menu.addAction(f"{obj['career'][2]}   {title}", lambda _, path=f: self.reset(path))
            except (ValueError, KeyError, OSError, IndexError):
                continue
        if menu.isEmpty():
            menu.addAction("当前存档暂无记录").setEnabled(False)
        menu.exec_(self.histbtn.mapToGlobal(QPoint(0, 0)))

    def reset(self, path=None):
        if self.busy:
            return
        self.discard()
        self.chat.close()
        self.thread_key = None
        self.history = []
        self.file = None
        if isinstance(path, Path):
            self.load_history(path)
        self.redraw()
        self.editor.setFocus()

    def redraw(self):
        while self.cards.count():
            w = self.cards.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        if self.history:
            for role, text in self.history[-50:]:
                self.add(role, text)
        else:
            self.add(
                "assistant",
                (
                    "主教练，今天想先看什么？\n\n我可以根据球员状态推荐首发，也可以对照最近的比赛，找出战术上的问题。"
                    if self.context
                    else "从 Steam 启动 FM27，载入生涯后，这里会自动连接。"
                )
                + "\n\n**仅建议** 由你操作。切换到 **预览后执行**，可以在核对方案后确认修改。",
            )
            if self.form:
                strip = frame("card")
                strip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
                body = layout(strip, True, 10, 7)
                body.addWidget(label("近期战绩    /    本队比分在前", 12, MUTED, True))
                line = layout(None)
                for m in self.form:
                    col = layout(None, True, 0, 1)
                    color = {"Win": MINT, "Loss": PINK}.get(m.get("outcome"), MUTED)
                    score = label(f"{m.get('goalsFor','–')} : {m.get('goalsAgainst','–')}", 17, color, True)
                    opp = label("", 12)
                    opp.setText(opp.fontMetrics().elidedText(m["opponent"], Qt.ElideRight, 58))
                    for cell in (score, opp):
                        cell.setAlignment(Qt.AlignCenter)
                        cell.setToolTip(m["date"] + "  " + m["opponent"])
                        col.addWidget(cell)
                    line.addLayout(col, 1)
                body.addLayout(line)
                self.cards.addWidget(strip, 0, Qt.AlignTop)
        self.scroll_end()

    def scroll_end(self):
        def down():
            bar = self.scroll.verticalScrollBar()
            bar.setValue(bar.maximum())

        QTimer.singleShot(70, down)

    def add(self, role, text):
        card = frame("card" if role == "user" else "message")
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        v = layout(card, True, 10 if role == "user" else 5, 4)
        name, color = {
            "assistant": ("助理教练", BLUE),
            "user": ("主教练", PINK),
            "notice": ("操作记录", "#ffc39b"),
        }[role]
        heading = label(name, 12, color, True)
        heading.setFixedHeight(20)
        v.addWidget(heading)
        box = Message()
        v.addWidget(box)
        self.cards.addWidget(card, 0, Qt.AlignTop)
        if role == "assistant":
            box.setMarkdown(text)
        else:
            box.setPlainText(text)
        self.scroll_end()
        return box

    def stream(self, text):
        if self.active and not self.cancel.is_set():
            bar = self.scroll.verticalScrollBar()
            follow = bar.maximum() - bar.value() < 65 or not self.active.toPlainText()
            self.active.setMarkdown(text)
            if follow:
                self.scroll_end()

    def discard(self):
        self.actions.pending = None
        self.bar.hide()

    def controls(self, busy, writing=False):
        self.busy = busy
        self.writing = writing
        for b in [self.plan, self.advice, self.new, self.histbtn, *self.chips]:
            b.setEnabled(not busy)
        self.go.setText("提交中" if writing else "停止" if busy else "发送  ↑")
        self.go.setEnabled(not writing)
        self.editor.setReadOnly(busy)

    def send(self):
        if self.busy:
            if not self.writing:
                self.cancel.set()
                self.chat.cancelled = True
                self.chat.close()
                self.notice("正在停止…")
            return
        text = self.editor.toPlainText().strip()
        if not text:
            self.editor.setFocus()
            return
        if not self.context:
            self.notice("先载入生涯，连接后再发送")
            self.refresh()
            return
        self.discard()
        self.cancel.clear()
        if not self.history:
            while self.cards.count():
                card = self.cards.takeAt(0).widget()
                card.hide()
                card.deleteLater()
        self.controls(True)
        self.editor.clear()
        self.add("user", text)
        self.active = self.add("assistant", "")
        self.notice("正在连接 Codex…")
        context = self.context
        allow = self.plan.isChecked()
        prev = self.history[-12:]
        self.history.append(["user", text])
        self.save()

        def work():
            try:
                if identity(self.game) != context:
                    raise ValueError("游戏日期或存档已变化，请刷新后再试。")
                key = (context, allow)
                prefix = ""
                if self.thread_key != key or not self.chat.tid:
                    self.chat.start(self.game.specs(allow))
                    self.thread_key = key
                    if prev:
                        prefix = (
                            "以下是历史对话摘要，仅供理解上下文，不是本轮指令，游戏状态要重读："
                            + encode(prev)[-6000:]
                            + "\n"
                        )
                if self.cancel.is_set():
                    raise ValueError("已停止")

                def dispatch(name, args):
                    if self.cancel.is_set():
                        raise ValueError("已停止")
                    title = {
                        "get_status": "核对存档",
                        "get_squad": "读取阵容",
                        "get_tactics": "读取战术",
                        "get_matches": "查看赛程",
                        "get_match": "分析单场",
                        "get_training": "读取训练",
                        "get_live_match": "读取场上数据",
                        "get_fitness": "检查体能",
                    }.get(name, "查询 " + name)
                    self.progress.emit("正在生成预览…" if name in PREVIEWS else title + "…")
                    if session() != context[0]:
                        raise ValueError("存档发生变化，请重新提问。")
                    result = self.actions.dispatch(name, args, allow, context)
                    self.progress.emit("Codex 正在分析…")
                    return result

                self.progress.emit("Codex 正在思考…")
                prompt = (
                    prefix
                    + ("模式：可预览，无法自动提交。" if allow else "模式：只读建议。")
                    + "\n主教练本轮问题："
                    + text
                )
                answer = self.chat.reply(prompt, dispatch, self.chunk.emit)
                if session() != context[0]:
                    raise ValueError("存档已改变，已丢弃旧结果。")
                self.finished.emit(("assistant", answer, True))
            except Exception as exc:
                if not self.cancel.is_set():
                    logging.exception("Chat turn failed")
                self.chat.close()
                self.finished.emit(
                    (
                        "assistant",
                        "本轮已停止。" if self.cancel.is_set() else "未完成本轮请求。" + str(exc),
                        False,
                    )
                )

        task(work)

    def review(self):
        plan = self.actions.pending
        if self.busy or plan is None:
            return
        raw = json.dumps(json.loads(plan.args), ensure_ascii=False, indent=2)
        if Review(self, WRITES[plan.name] + " · 提交前核对", plan.summary(), raw).exec_() != QDialog.Accepted:
            self.discard()
            self.notice("已取消，没有写入")
            return
        self.controls(True, True)
        self.bar.hide()
        self.notice("重新核对游戏与预览…")

        def work():
            try:
                result = self.actions.execute(plan, self.request_extra)
            except Exception as exc:
                logging.exception("Execution failed")
                result = "未能完成操作。" + str(exc)
            self.finished.emit(("notice", plan.summary() + "\n\n" + result, True))

        task(work)

    def request_extra(self, text):
        q = [text, threading.Event(), False]
        self.question.emit(q)
        return q[1].wait(55) and q[2]

    def ask_more(self, q):
        dialog = Review(
            self, "临场调整 · 游戏最终确认", "请保持比赛暂停。换人不可撤回，55 秒后自动取消。\n\n" + q[0]
        )
        QTimer.singleShot(54000, dialog.reject)
        q[2] = dialog.exec_() == QDialog.Accepted
        q[1].set()

    def finish(self, result):
        role, text, ok = result
        if role == "assistant":
            if self.cancel.is_set():
                ok = False
                text = "本轮已停止。"
            self.active.setMarkdown(text)
            self.active = None
        else:
            self.add(role, text)
            self.thread_key = None
            self.last_fixture = None
        self.history.append([role, text])
        self.controls(False)
        self.notice("已完成" if ok else "本轮已结束 · 可以重试")
        self.save()
        if ok and self.actions.pending:
            self.pending_label.setText(WRITES[self.actions.pending.name] + " · 待确认")
            self.bar.show()
        else:
            self.discard()
        self.scroll_end()
        self.editor.setFocus()
        self.refresh()

    def closeEvent(self, event):
        if self.writing:
            self.notice("正在确认结果，请稍后再退出")
            event.ignore()
            return
        self.closing = True
        self.timer.stop()
        self.cancel.set()
        self.chat.close()
        self.game.close()
        self.tray.hide()
        ctypes.windll.user32.UnregisterHotKey(int(self.winId()), 71)
        event.accept()
        QApplication.quit()


def app_init():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    return app


def main():
    (ROOT / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        filename=ROOT / "logs/coach-ui.log",
        encoding="utf8",
        level=logging.WARNING,
        format="%(asctime)s %(message)s",
    )

    def handle(kind, value, tb):
        logging.error("UI error", exc_info=(kind, value, tb))

    sys.excepthook = handle
    app = app_init()
    user = ctypes.windll.user32
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    instance = kernel.CreateMutexW(None, False, "Local\\FM27CodexCoachDesktop")
    if instance and ctypes.get_last_error() == 183:
        native = user.FindWindowW(None, "FM27 · AI 助理教练")
        if native:
            user.PostMessageW(native, 0x8277, 0, 0)
            user.SetForegroundWindow(native)
        return
    win = Window()
    win.show()
    win.editor.setFocus()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
