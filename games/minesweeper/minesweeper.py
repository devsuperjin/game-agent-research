"""Run with Python 3 and Tkinter. Pass a board seed as the first argument."""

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
    import tkinter as tk

    root = tk.Tk()
    root.title("Minesweeper")
    root.resizable(False, False)
    root.configure(bg="#f6f8fa", padx=16, pady=14)
    header = tk.Label(root, bg="#f6f8fa", fg="#182b41", font=("Helvetica", 15, "bold"))
    header.pack(anchor="w", pady=(0, 10))
    tile = 40
    canvas = tk.Canvas(
        root, width=SIZE * tile, height=SIZE * tile, highlightthickness=0
    )
    canvas.pack()
    colors = [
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
    board = Board(seed)

    def draw():
        canvas.delete("all")
        title = {"playing": "Minesweeper", "won": "You won", "lost": "Game over"}
        header.config(
            text=f"{title[board.status]}    ·    Seed {seed}    ·    Flags {len(board.flags)}/{MINES}"
        )
        for cell in sorted(CELLS):
            row, col = divmod(cell, SIZE)
            x, y = col * tile, row * tile
            bg, fg, label = "#435c78", "white", ""
            if cell in board.visible:
                count = board.visible[cell]
                bg, fg, label = "#e3eaf1", colors[count] or bg, str(count or "")
            elif board.status == "lost" and cell in board.mines:
                bg, label = "#c44237", "*"
            elif cell in board.flags:
                fg, label = "#ffdc84", "F"
            elif cell == CENTER and not board.visible:
                bg, label = "#187568", "+"
            canvas.create_rectangle(
                x, y, x + tile, y + tile, fill=bg, outline="#f6f8fa"
            )
            canvas.create_text(
                x + tile // 2,
                y + tile // 2,
                text=label,
                fill=fg,
                font=("Helvetica", 18, "bold"),
            )

    def click(event, flag=False):
        if 0 <= event.x < SIZE * tile and 0 <= event.y < SIZE * tile:
            board.play(event.y // tile * SIZE + event.x // tile, flag)
            draw()

    def restart(next_board=False):
        nonlocal seed, board
        seed += int(next_board)
        board = Board(seed)
        draw()

    canvas.bind("<Button-1>", click)
    for button in ("<Button-2>", "<Button-3>", "<Control-Button-1>"):
        canvas.bind(button, lambda event: click(event, True))
    tk.Label(
        root,
        text="Start on +    ·    Click to reveal    ·    Right-click to flag",
        bg="#f6f8fa",
        fg="#435c78",
    ).pack(pady=10)
    tk.Button(root, text="Retry", command=restart).pack(side="left")
    tk.Button(root, text="Next board", command=lambda: restart(True)).pack(side="right")
    draw()
    root.mainloop()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
