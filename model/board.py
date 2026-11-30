"""
model/board.py  —  [팀원 담당] 28칸 보드 (규칙 문서: 보드와 칸 종류)
"""
from common.constants import BOARD_SIZE
from model.tile import make_tile


class Board:
    def __init__(self, kinds: list):
        """kinds: board.json의 칸 종류 28개 (0번 = 출발)"""
        if len(kinds) != BOARD_SIZE:
            raise ValueError(f"보드는 {BOARD_SIZE}칸이어야 합니다 (현재 {len(kinds)}칸).")
        self.tiles = [make_tile(kind) for kind in kinds]

    def tile_at(self, index: int):
        """주어진 인덱스의 Tile 객체를 돌려준다 (순환 인덱스 지원)."""
        return self.tiles[index % BOARD_SIZE]

    def move(self, position: int, steps: int) -> tuple:
        """(새 위치, 출발 칸을 지났는지)를 돌려준다.
        출발 칸에 정확히 멈춰도 '지났다'로 본다. 새 위치는 (position + steps) % BOARD_SIZE"""
        raw_next = position + steps
        new_position = raw_next % BOARD_SIZE
        passed_start = (steps > 0) and (raw_next >= BOARD_SIZE)
        return new_position, passed_start
