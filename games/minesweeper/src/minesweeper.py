"""Run with PySide6. Pass a board seed as the first argument."""

import random
import sys

SIZE = 9
MINES = 10
CENTER = SIZE * SIZE // 2
CELLS = set(range(SIZE * SIZE))


def neighbors(cell):
    row, col = divmod(cell, SIZE)
    return {
        y * SIZE + x
        for y in range(max(0, row - 1), min(SIZE, row + 2))
        for x in range(max(0, col - 1), min(SIZE, col + 2))
        if (y, x) != (row, col)
    }


class Board:
    def __init__(self, seed):
        candidates = sorted(CELLS - neighbors(CENTER) - {CENTER})
        self.mines = set(random.Random(seed).sample(candidates, MINES))
        self.visible = {}
        self.flags = set()
        self.status = "playing"

    def play(self, cell, flag=False):
        if self.status != "playing" or cell not in CELLS or cell in self.visible:
            return
        if flag:
            self.flags.symmetric_difference_update({cell})
            return
        if cell in self.flags:
            return
        if cell in self.mines:
            self.status = "lost"
            return
        pending = {cell}
        while pending:
            current = pending.pop()
            around = neighbors(current)
            self.visible[current] = len(around & self.mines)
            if self.visible[current] == 0:
                pending.update(around - self.visible.keys() - self.flags)
        if len(self.visible) == len(CELLS) - MINES:
            self.status = "won"


def main(seed):
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QFont, QPainter
    from PySide6.QtWidgets import (
        QApplication,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QVBoxLayout,
        QWidget,
    )

    tile = 40
    number_colors = [
        "",
        "#2165be",
        "#14744c",
        "#c44237",
        "#6543a1",
        "#933844",
        "#157487",
        "#172638",
        "#64748b",
    ]

    class BoardWidget(QWidget):
        def __init__(self, click):
            super().__init__()
            self.board = None
            self.click = click
            self.setFixedSize(SIZE * tile, SIZE * tile)

        def paintEvent(self, event):
            painter = QPainter(self)
            board = self.board
            painter.setFont(QFont("Helvetica", 18, QFont.Weight.Bold))
            for cell in sorted(CELLS):
                row, col = divmod(cell, SIZE)
                x, y = col * tile, row * tile
                bg, fg, label = "#435c78", "white", ""
                if cell in board.visible:
                    count = board.visible[cell]
                    bg, fg, label = "#e3eaf1", number_colors[count] or bg, str(count or "")
                elif board.status == "lost" and cell in board.mines:
                    bg, label = "#c44237", "*"
                elif cell in board.flags:
                    fg, label = "#ffdc84", "F"
                elif cell == CENTER and not board.visible:
                    bg, label = "#187568", "+"
                painter.fillRect(x, y, tile, tile, QColor(bg))
                painter.setPen(QColor("#f6f8fa"))
                painter.drawRect(x, y, tile - 1, tile - 1)
                if label:
                    painter.setPen(QColor(fg))
                    painter.drawText(
                        QRect(x, y, tile, tile),
                        Qt.AlignmentFlag.AlignCenter,
                        label,
                    )
            painter.end()

        def mousePressEvent(self, event):
            if self.board is None:
                return
            x, y = int(event.position().x()), int(event.position().y())
            if not (0 <= x < SIZE * tile and 0 <= y < SIZE * tile):
                return
            button = event.button()
            flag = button == Qt.MouseButton.RightButton or (
                button == Qt.MouseButton.LeftButton
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier
            )
            if button in (
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.RightButton,
                Qt.MouseButton.MiddleButton,
            ):
                self.click(y // tile * SIZE + x // tile, flag)

    class Window(QWidget):
        def __init__(self, initial_seed):
            super().__init__()
            self.seed = initial_seed
            self.board = Board(initial_seed)
            self.setWindowTitle("Minesweeper")
            self.setStyleSheet("QWidget { background: #f6f8fa; }")
            self.header = QLabel()
            self.header.setFont(QFont("Helvetica", 15, QFont.Weight.Bold))
            self.header.setStyleSheet("color: #182b41;")
            self.board_view = BoardWidget(self.click)
            self.board_view.board = self.board
            footer = QLabel(
                "Start on +    ·    Click to reveal    ·    Right-click to flag"
            )
            footer.setStyleSheet("color: #435c78;")
            retry = QPushButton("Retry")
            retry.clicked.connect(lambda: self.restart(False))
            next_board = QPushButton("Next board")
            next_board.clicked.connect(lambda: self.restart(True))
            buttons = QHBoxLayout()
            buttons.addWidget(retry)
            buttons.addStretch()
            buttons.addWidget(next_board)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(16, 14, 16, 14)
            layout.addWidget(self.header)
            layout.addWidget(self.board_view)
            layout.addWidget(footer)
            layout.addLayout(buttons)
            layout.setSizeConstraint(layout.SizeConstraint.SetFixedSize)
            self.draw()

        def click(self, cell, flag):
            if self.board.status == "playing":
                self.board.play(cell, flag)
                self.draw()

        def restart(self, next_board):
            self.seed += int(next_board)
            self.board = Board(self.seed)
            self.board_view.board = self.board
            self.draw()

        def draw(self):
            title = {"playing": "Minesweeper", "won": "You won", "lost": "Game over"}
            self.header.setText(
                f"{title[self.board.status]}    ·    Seed {self.seed}"
                f"    ·    Flags {len(self.board.flags)}/{MINES}"
            )
            self.board_view.update()

    app = QApplication(sys.argv)
    window = Window(seed)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
