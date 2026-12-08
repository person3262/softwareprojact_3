"""
view/dialogs/result.py  —  ResultDialog: 인생 성적표 (FR-02-09, 상세 설계 14장 그림 7)
  탭 세 개 (그래프·칭호 데이터가 없으면 '순위'만)
  - 순위: 상위 3명 시상대 (1위 왕관) + 표: 순위 · 이름 · 직업 · 돈 · 행복 × 10 · 총점 (점수 내림차순)
  - 인생 그래프: 라운드가 끝날 때마다 잰 총점을 사람마다 꺾은선으로 (색 = 말 색, 끝에 이름과 점수)
  - 인생 칭호: 게임 동안의 기록으로 붙인 칭호 (예: 파란만장, 재수의 아이콘)
  - 버튼: 끝내기 / 한 판 더!  → play_again = True / False
"""
from __future__ import annotations

from PyQt5.QtCore import Qt, QRectF, QPointF
from PyQt5.QtGui import QPainter, QColor, QPen, QBrush, QPainterPath, QFontMetrics
from PyQt5.QtWidgets import (QWidget, QLabel, QGridLayout, QSizePolicy, QStackedWidget, QPushButton, QVBoxLayout,
                             QHBoxLayout)

from common.adapter import pick, to_int
from common.constants import HAPPINESS_WEIGHT
from view import style
from view.painter_kit import draw_face, draw_crown, draw_sticker
from view.widgets import button, hbox, quiet, chip
from view.dialogs.base import BaseDialog

PODIUM_COLORS = {1: "#FFD43B", 2: "#DCE2F0", 3: "#F4B07A"}


def read_ranking(ranking) -> list:
    """Model이 넘겨준 순위 목록을 [{name, job, money, happiness, score, character, is_npc, order}]로"""
    rows = []
    for i, r in enumerate(ranking):
        money = to_int(pick(r, ("money", "player_money"), 0))
        happiness = to_int(pick(r, ("happiness", "player_happiness"), 0))
        rows.append({
            "name": str(pick(r, ("name", "player_name"), "?")),
            "job": str(pick(r, ("job", "player_job"), "") or "-"),
            "money": money,
            "happiness": happiness,
            "score": to_int(pick(r, ("score",), money + happiness * HAPPINESS_WEIGHT)),
            "character": str(pick(r, ("character", "player_character"), "") or ""),
            "is_npc": bool(pick(r, ("is_npc",), False)),
            "order": to_int(pick(r, ("order",), i)),
        })
    rows.sort(key=lambda x: (x["score"], x["money"]), reverse=True)
    return rows


class Podium(QWidget):
    """시상대 그림: 가운데 1위, 왼쪽 2위, 오른쪽 3위"""

    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.rows = rows[:3]
        self.setFixedHeight(300)       # 1위 왕관까지 들어가는 높이
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        block = min(190, w / 3.4)
        heights = {1: 140, 2: 110, 3: 90}
        centers = {1: w / 2, 2: w / 2 - block * 1.08, 3: w / 2 + block * 1.08}
        base = self.height() - 6
        for rank, row in enumerate(self.rows, start=1):
            cx, h = centers[rank], heights[rank]
            rect = QRectF(cx - block / 2, base - h, block, h - 5)
            draw_sticker(p, rect, PODIUM_COLORS[rank], radius=14, outline=3.5, shadow=5,
                         lip=style.darker(PODIUM_COLORS[rank], 112))
            p.setPen(QColor(style.INK))
            p.setFont(style.title_font(46))
            p.drawText(QRectF(rect.left(), rect.top() + 4, rect.width(), 56), Qt.AlignCenter, str(rank))
            p.setFont(style.title_font(17))
            p.drawText(QRectF(rect.left(), rect.top() + 60, rect.width(), 26), Qt.AlignCenter, f"{row['score']:,}점")
            color = style.player_color_hex(row["order"])
            face = 62 if rank == 1 else 54
            face_rect = QRectF(cx - face / 2, rect.top() - face - 34, face, face)
            draw_face(p, face_rect, row["character"], color, row["is_npc"])
            p.setPen(QColor(style.INK))
            p.setFont(style.title_font(17))
            p.drawText(QRectF(cx - 110, rect.top() - 30, 220, 24), Qt.AlignCenter, f"{row['name']}  {row['job']}")
            if rank == 1:
                draw_crown(p, QRectF(cx - 20, face_rect.top() - 34, 40, 28), style.SUN)
        p.end()


class ResultDialog(BaseDialog):
    """게임 종료: 점수 내림차순 순위 표 + 시상대 (FR-02-09), 인생 그래프, 인생 칭호"""

    TABS = ("순위", "인생 그래프", "인생 칭호")

    def __init__(self, ranking, parent=None, graph=None, titles=None):
        super().__init__(parent, 820, "인생 성적표")
        rows = read_ranking(ranking)
        self.play_again = False

        logo = QLabel("".join(f"<span style='color:{c}'>{ch}</span>"
                              for ch, c in zip("인생 성적표", [style.CHERRY, style.GOLD, "#000", style.LEAF, style.POOL,
                                                           style.STORM])))
        logo.setFont(style.title_font(42))
        logo.setAlignment(Qt.AlignCenter)
        self.body.addWidget(logo)
        self.after_show = "confetti"
        note = quiet("모두 노년기까지 마쳤어요! 총점 = 돈(만원) + 행복 × 10", 13)
        note.setAlignment(Qt.AlignCenter)
        self.body.addWidget(note)
        rank_page = QWidget()
        rank_box = QVBoxLayout(rank_page)
        rank_box.setContentsMargins(0, 0, 0, 0)
        rank_box.addWidget(Podium(rows))

        table = QGridLayout()
        table.setHorizontalSpacing(18)
        table.setVerticalSpacing(4)
        heads = ["순위", "이름", "직업", "돈", "행복 × 10", "총점"]
        for col, text in enumerate(heads):
            head = QLabel(text)
            head.setStyleSheet(f"color: {style.TEXT_QUIET}; font-size: 12px;")
            table.addWidget(head, 0, col)
        for i, r in enumerate(rows, start=1):
            cells = [f"{i}위", r["name"], r["job"], style.format_money(r["money"]),
                     f"{r['happiness'] * HAPPINESS_WEIGHT:,}", f"{r['score']:,}"]
            for col, text in enumerate(cells):
                label = QLabel(text)
                label.setFont(style.title_font(15))
                if col == 1:
                    label.setStyleSheet(f"color: {style.player_color_hex(r['order'])};")
                table.addWidget(label, i, col)
        rank_box.addLayout(table)

        self.pages = QStackedWidget()
        self.pages.addWidget(rank_page)
        self.tab_buttons = []
        if graph and len(graph.get("rounds", [])) >= 2:
            graph_page = QWidget()
            graph_box = QVBoxLayout(graph_page)
            graph_box.setContentsMargins(0, 6, 0, 0)
            graph_box.addWidget(quiet("가로는 라운드, 세로는 라운드가 끝날 때마다 잰 총점이에요. "
                                      "그래프 위에 마우스를 올리면 그 라운드 점수가 보여요.", 13))
            self.graph = LifeGraph(graph)
            graph_box.addWidget(self.graph, 1)
            self.pages.addWidget(graph_page)
        if titles:
            self.pages.addWidget(TitlesPage(rows, titles))
        if self.pages.count() > 1:
            names = [self.TABS[0]] + ([self.TABS[1]] if graph and len(graph.get("rounds", [])) >= 2 else []) \
                + ([self.TABS[2]] if titles else [])
            tabs = QHBoxLayout()
            tabs.setSpacing(8)
            tabs.addStretch(1)
            for index, name in enumerate(names):
                b = QPushButton(name)
                b.setCheckable(True)
                b.setMinimumHeight(34)
                b.clicked.connect(lambda _, i=index: self.show_page(i))
                tabs.addWidget(b)
                self.tab_buttons.append(b)
            tabs.addStretch(1)
            self.body.addLayout(tabs)
        self.body.addWidget(self.pages)
        self.show_page(0)

        finish = button("끝내기")
        finish.clicked.connect(self.reject)
        again = button("한 판 더!", role="primary", min_height=46)
        again.clicked.connect(self._again)
        self.body.addLayout(hbox("stretch", finish, again, spacing=10))

    def show_page(self, index: int) -> None:
        """탭 바꾸기: 0 순위, 1 인생 그래프, 2 인생 칭호 (데이터가 없는 탭은 빠진다)"""
        self.pages.setCurrentIndex(index)
        for i, b in enumerate(self.tab_buttons):
            b.setChecked(i == index)
            selected = i == index
            b.setStyleSheet(
                f"QPushButton {{ background: {style.INK if selected else 'white'}; color: {'white' if selected else style.INK};"
                f" border: 3px solid {style.INK}; border-radius: 17px; padding: 2px 18px;"
                f" font-family: '{style.title_family()}'; font-size: 16px; }}")

    def _again(self) -> None:
        self.play_again = True
        self.accept()


# ════════════════════════════════════════════════════════════════
# 인생 그래프 (꺾은선): 2px 선, 끝점 8px + 흰 테두리, 가는 가로 눈금선, 끝에 이름·점수(글씨는 잉크색),
# 위에 범례, 마우스를 올리면 세로선이 가까운 라운드에 붙고 모두의 점수를 보여 준다.
# ════════════════════════════════════════════════════════════════
GRID = "#E9ECF4"           # 눈금선 (바탕보다 한 단계 진한 회색, 실선)
ZERO = "#C3C8DA"           # 0점 선 (빚이 있을 때)
CROSS = "#A9AFC6"          # 마우스 세로선
LABEL_GAP = 17             # 끝 이름표 사이 최소 간격(px)
LABEL_ROOM = (150, 240)    # 오른쪽 끝 이름표 자리(px): 이름이 길면 넓히고, 그래도 모자라면 이름만 '…'으로 줄인다
HOVER_BOX = (170, 300)     # 마우스 상자 폭(px): 점수·이름 길이에 맞춘다


def nice_ticks(low: int, high: int, count: int = 5) -> list:
    """보기 좋은 눈금 (1·2·5 × 10ⁿ 간격). 예) 0~18,437 → [0, 5000, 10000, 15000, 20000]"""
    if high <= low:
        high = low + 1
    raw = (high - low) / max(1, count - 1)
    power = 10 ** max(0, len(str(int(raw))) - 1)
    step = next(m * power for m in (1, 2, 5, 10) if m * power >= raw)
    start = (low // step) * step
    ticks = []
    value = start
    while value < high + step:
        ticks.append(int(value))
        value += step
    return ticks


class LifeGraph(QWidget):
    """graph: {"names": [차례 순서], "rounds": [0, 1, ...], "scores": [[이름별 총점], ...]}"""

    def __init__(self, graph: dict, parent=None):
        super().__init__(parent)
        self.names = list(graph["names"])
        self.rounds = list(graph["rounds"])
        self.scores = [list(row) for row in graph["scores"]]
        self.hover = None                       # 마우스가 가리키는 라운드 번호(목록의 위치)
        fm = QFontMetrics(style.body_font(12, bold=True))
        widest = max((fm.horizontalAdvance(self._end_text(k)) for k in range(len(self.names))), default=0)
        self.label_room = min(max(LABEL_ROOM[0], 18 + widest + 8), LABEL_ROOM[1])
        self.setMouseTracking(True)
        self.setMinimumSize(740, 320)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def _end_text(self, k: int) -> str:
        """선 끝 이름표: '정민 13,877'"""
        return f"{self.names[k]} {self.scores[-1][k]:,}" if self.scores else self.names[k]

    def _fit_end_text(self, fm: QFontMetrics, k: int, room: float) -> str:
        """자리가 모자라면 점수는 그대로 두고 이름만 '…'으로 줄인다"""
        score = f" {self.scores[-1][k]:,}"
        return fm.elidedText(self.names[k], Qt.ElideRight, max(1, int(room) - fm.horizontalAdvance(score))) + score

    # 좌표 ─────────────────────────────────────────────────────
    def _plot_rect(self) -> QRectF:
        return QRectF(58, 36, self.width() - 58 - self.label_room, self.height() - 36 - 30)

    def _range(self) -> tuple:
        """(아래 끝, 위 끝, 눈금). 위 끝은 보기 좋은 눈금까지, 아래는 0 (빚이 있으면 가장 낮은 점수보다 조금 아래)"""
        values = [v for row in self.scores for v in row] or [0]
        low, high = min(values + [0]), max(values + [0])
        ticks = nice_ticks(min(0, low), high)
        top = ticks[-1]
        bottom = 0 if low >= 0 else low - (top - low) * 4 // 100
        return bottom, top, [t for t in ticks if bottom <= t <= top]

    def _x(self, i: int, rect: QRectF) -> float:
        first, last = self.rounds[0], self.rounds[-1]
        return rect.left() + (self.rounds[i] - first) / max(1, last - first) * rect.width()

    def _y(self, value: int, rect: QRectF, low: int, high: int) -> float:
        return rect.bottom() - (value - low) / max(1, high - low) * rect.height()

    def _round_label(self, i: int) -> str:
        return "시작" if self.rounds[i] == 0 else f"{self.rounds[i]}라운드"

    # 그리기 ───────────────────────────────────────────────────
    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = self._plot_rect()
        low, high, ticks = self._range()
        colors = [style.player_color(i) for i in range(len(self.names))]

        # 범례 (2명 이상이면 항상): 짧은 색 선 + 이름(잉크색)
        p.setFont(style.body_font(13, bold=True))
        fm = QFontMetrics(p.font())
        x = rect.left()
        room = self.width() - rect.left() - 4
        fits = sum(24 + fm.horizontalAdvance(n) + 22 for n in self.names) <= room
        name_max = None if fits else max(30, room // max(1, len(self.names)) - 46)   # 모자라면 이름을 똑같이 줄인다
        for name, color in zip(self.names, colors):
            if name_max is not None:
                name = fm.elidedText(name, Qt.ElideRight, name_max)
            p.setPen(QPen(color, 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, 14), QPointF(x + 18, 14))
            p.setPen(QColor(style.INK))
            p.drawText(QRectF(x + 24, 4, fm.horizontalAdvance(name) + 4, 20), Qt.AlignLeft | Qt.AlignVCenter, name)
            x += 24 + fm.horizontalAdvance(name) + 22

        # 가로 눈금선과 세로축 숫자
        p.setFont(style.body_font(11))
        for t in ticks:
            y = self._y(t, rect, low, high)
            p.setPen(QPen(QColor(ZERO if t == 0 and low < 0 else GRID), 1))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(QColor(style.TEXT_QUIET))
            p.drawText(QRectF(0, y - 9, rect.left() - 8, 18), Qt.AlignRight | Qt.AlignVCenter, f"{t:,}")

        # 가로축 라운드 (많으면 건너뛰며, 마지막 라운드는 늘 쓰고 너무 가까운 눈금은 뺀다)
        span = max(1, self.rounds[-1] - self.rounds[0])
        step = next(s for s in (1, 2, 5, 10, 20) if span / s <= 8)
        last_x = self._x(len(self.rounds) - 1, rect)
        for i, r in enumerate(self.rounds):
            xr = self._x(i, rect)
            is_last = i == len(self.rounds) - 1
            if is_last or (r % step == 0 and last_x - xr >= 30):
                text = "시작" if r == 0 else str(r)
                p.drawText(QRectF(xr - 24, rect.bottom() + 6, 48, 16), Qt.AlignCenter, text)

        # 꺾은선
        for k, color in enumerate(colors):
            path = QPainterPath()
            for i in range(len(self.rounds)):
                pt = QPointF(self._x(i, rect), self._y(self.scores[i][k], rect, low, high))
                path.moveTo(pt) if i == 0 else path.lineTo(pt)
            p.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

        # 끝점 + 끝 이름표 (겹치면 이름표만 아래로 밀고 가는 연결선으로 잇는다)
        last = len(self.rounds) - 1
        ends = sorted(((self._y(self.scores[last][k], rect, low, high), k) for k in range(len(self.names))))
        label_ys, floor = [], rect.top() - 6
        for y, _ in ends:
            floor = max(y, floor + LABEL_GAP)
            label_ys.append(floor)
        overflow = label_ys[-1] - (rect.bottom() + 8) if label_ys else 0
        if overflow > 0:
            label_ys = [y - overflow for y in label_ys]
        end_x = self._x(last, rect)
        p.setFont(style.body_font(12, bold=True))
        fm = QFontMetrics(p.font())
        room = self.width() - (end_x + 18) - 4
        for (y, k), ly in zip(ends, label_ys):
            self._dot(p, QPointF(end_x, y), colors[k])
            if abs(ly - y) > 2:
                p.setPen(QPen(QColor(CROSS), 1))
                p.drawLine(QPointF(end_x + 7, y), QPointF(end_x + 16, ly))
            p.setPen(QColor(style.INK))
            p.drawText(QRectF(end_x + 18, ly - 9, room, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       self._fit_end_text(fm, k, room))

        if self.hover is not None:
            self._draw_hover(p, rect, low, high, colors)
        p.end()

    def _dot(self, p: QPainter, center: QPointF, color: QColor) -> None:
        """끝점: 8px 색 점 + 2px 흰 테두리 (선이 겹쳐도 보이게)"""
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor("white")))
        p.drawEllipse(center, 6, 6)
        p.setBrush(QBrush(color))
        p.drawEllipse(center, 4, 4)

    def _draw_hover(self, p: QPainter, rect: QRectF, low: int, high: int, colors) -> None:
        i = self.hover
        x = self._x(i, rect)
        p.setPen(QPen(QColor(CROSS), 1))
        p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
        for k, color in enumerate(colors):
            self._dot(p, QPointF(x, self._y(self.scores[i][k], rect, low, high)), color)

        rows = sorted(range(len(self.names)), key=lambda k: self.scores[i][k], reverse=True)
        bold, plain = QFontMetrics(style.body_font(12, bold=True)), QFontMetrics(style.body_font(12))
        score_w = max(bold.horizontalAdvance(f"{self.scores[i][k]:,}") for k in rows)
        name_w = max(plain.horizontalAdvance(self.names[k]) for k in rows)
        name_x = 34 + score_w + 12                                   # 이름 칸이 시작하는 곳 (상자 왼쪽 기준)
        box_w = min(max(HOVER_BOX[0], name_x + name_w + 14), HOVER_BOX[1])
        box_h = 30 + 20 * len(rows)
        bx = x + 14 if x + 14 + box_w < self.width() - 4 else x - 14 - box_w
        box = QRectF(bx, rect.top() + 4, box_w, box_h)
        p.setPen(QPen(QColor(style.INK), 2))
        p.setBrush(QBrush(QColor("white")))
        p.drawRoundedRect(box, 10, 10)
        p.setPen(QColor(style.TEXT_QUIET))
        p.setFont(style.body_font(12, bold=True))
        p.drawText(QRectF(box.left() + 12, box.top() + 6, box_w - 24, 18), Qt.AlignLeft, self._round_label(i))
        for n, k in enumerate(rows):
            y = box.top() + 30 + n * 20
            p.setPen(QPen(colors[k], 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(box.left() + 12, y + 9), QPointF(box.left() + 26, y + 9))
            p.setPen(QColor(style.INK))
            p.setFont(style.body_font(12, bold=True))
            p.drawText(QRectF(box.left() + 34, y, score_w + 4, 18), Qt.AlignLeft | Qt.AlignVCenter, f"{self.scores[i][k]:,}")
            p.setFont(style.body_font(12))
            name_room = box_w - name_x - 10
            p.drawText(QRectF(box.left() + name_x, y, name_room, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       plain.elidedText(self.names[k], Qt.ElideRight, int(name_room)))

    # 마우스 ───────────────────────────────────────────────────
    def mouseMoveEvent(self, event) -> None:
        rect = self._plot_rect()
        if not rect.adjusted(-10, -10, 10, 10).contains(QPointF(event.pos())):
            self._set_hover(None)
            return
        xs = [self._x(i, rect) for i in range(len(self.rounds))]
        nearest = min(range(len(xs)), key=lambda i: abs(xs[i] - event.pos().x()))
        self._set_hover(nearest)

    def leaveEvent(self, event) -> None:
        self._set_hover(None)

    def _set_hover(self, index) -> None:
        if index != self.hover:
            self.hover = index
            self.update()


# ════════════════════════════════════════════════════════════════
# 인생 칭호: 순위대로 한 줄씩 — 이름, 칭호 배지(최대 2개)와 이유
# ════════════════════════════════════════════════════════════════
class ColorDot(QWidget):
    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self.color = color
        self.setFixedSize(16, 16)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(style.INK), 2))
        p.setBrush(QBrush(QColor(self.color)))
        p.drawEllipse(QRectF(2, 2, 12, 12))
        p.end()


class TitlesPage(QWidget):
    """titles: {이름: [(칭호, 이유), ...]} (Model의 life_titles). rows는 순위 순서"""

    def __init__(self, rows, titles: dict, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(10, 14, 10, 4)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)
        for r, row in enumerate(rows):
            grid.addWidget(ColorDot(style.player_color_hex(row["order"])), r, 0, Qt.AlignVCenter)
            name = QLabel(f"{r + 1}위  {row['name']}")
            name.setFont(style.title_font(18))
            name.setStyleSheet(f"color: {style.INK};")
            grid.addWidget(name, r, 1, Qt.AlignVCenter)
            line = QHBoxLayout()
            line.setSpacing(8)
            for title, reason in titles.get(row["name"], [])[:2]:
                line.addWidget(chip(title, "#FFF1C2", "#6B4A00", bold=True, size=14))
                line.addWidget(quiet(reason, 13))
                line.addSpacing(10)
            line.addStretch(1)
            grid.addLayout(line, r, 2)
        grid.setColumnStretch(2, 1)
        grid.setRowStretch(len(rows), 1)
