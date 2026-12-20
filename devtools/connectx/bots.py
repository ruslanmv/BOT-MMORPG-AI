"""Our ConnectX bot ("searcher") for Kaggle's official local engine.

Plain game-tree search (no learning, no network): bitboards, alpha-beta negamax with
iterative deepening inside a time budget, centre-first move order, a transposition
table and a small threat-counting score at the search horizon.
"""

from __future__ import annotations

import time

W, H = 7, 6
H1 = H + 1  # one spare bit per column
ORDER = (3, 2, 4, 1, 5, 0, 6)
BUDGET_S = 0.8
WIN = 1_000_000
BOTTOM = sum(1 << (c * H1) for c in range(W))
FULL = BOTTOM * ((1 << H) - 1)


def top_bit(col: int) -> int:
    return 1 << (H - 1 + col * H1)


def bottom_bit(col: int) -> int:
    return 1 << (col * H1)


def column_mask(col: int) -> int:
    return ((1 << H) - 1) << (col * H1)


def won(bb: int) -> bool:
    for shift in (1, H1, H1 - 1, H1 + 1):
        m = bb & (bb >> shift)
        if m & (m >> (2 * shift)):
            return True
    return False


def from_kaggle(board, mark):
    """(mine, mask) bitboards from Kaggle's row-major board (row 0 is the top)."""
    mine = mask = 0
    for r in range(H):
        for c in range(W):
            v = board[r * W + c]
            if v:
                bit = 1 << (c * H1 + (H - 1 - r))
                mask |= bit
                if v == mark:
                    mine |= bit
    return mine, mask


def threats(bb: int, empty: int) -> int:
    """Count three-in-a-line windows of ``bb`` whose fourth cell is empty."""
    n = 0
    for s in (1, H1, H1 - 1, H1 + 1):
        a, b, c, d = bb, bb >> s, bb >> (2 * s), bb >> (3 * s)
        e0, e1, e2, e3 = empty, empty >> s, empty >> (2 * s), empty >> (3 * s)
        n += bin(
            (e0 & b & c & d) | (a & e1 & c & d) | (a & b & e2 & d) | (a & b & c & e3)
        ).count("1")
    return n


CENTER = column_mask(3)


def evaluate(cur: int, mask: int) -> int:
    opp = cur ^ mask
    empty = FULL & ~mask
    score = 4 * (threats(cur, empty) - threats(opp, empty))
    score += bin(cur & CENTER).count("1") - bin(opp & CENTER).count("1")
    return score


class Timeout(Exception):
    pass


class Searcher:
    def __init__(self):
        self.tt: dict[tuple[int, int], tuple[int, int, int]] = {}

    def negamax(self, cur, mask, depth, alpha, beta, ply):
        if time.perf_counter() > self.deadline:
            raise Timeout
        moves = [c for c in ORDER if not mask & top_bit(c)]
        if not moves:
            return 0
        for c in moves:
            move = (mask + bottom_bit(c)) & column_mask(c)
            if won(cur | move):
                return WIN - ply
        if depth == 0:
            return evaluate(cur, mask)
        key = (cur, mask)
        hit = self.tt.get(key)
        best_first = None
        if hit is not None:
            d, val, bm = hit
            best_first = bm
            if d >= depth:
                return val
        if best_first is not None and best_first in moves:
            moves.remove(best_first)
            moves.insert(0, best_first)
        best, best_move = -WIN * 2, moves[0]
        opp = cur ^ mask
        for c in moves:
            move = (mask + bottom_bit(c)) & column_mask(c)
            nmask = mask | move
            val = -self.negamax(opp, nmask, depth - 1, -beta, -alpha, ply + 1)
            if val > best:
                best, best_move = val, c
            if val > alpha:
                alpha = val
            if alpha >= beta:
                break
        if abs(best) < WIN - 100:  # store only non-mate scores (window-dependent mates)
            self.tt[key] = (depth, best, best_move)
        return best

    def choose(self, cur, mask) -> int:
        self.deadline = time.perf_counter() + BUDGET_S
        moves = [c for c in ORDER if not mask & top_bit(c)]
        best = moves[0]
        for c in moves:  # take a win
            if won(cur | ((mask + bottom_bit(c)) & column_mask(c))):
                return c
        opp = cur ^ mask
        for c in moves:  # block the opponent's win
            if won(opp | ((mask + bottom_bit(c)) & column_mask(c))):
                return c
        depth = 1
        try:
            while depth <= 42:
                scores = []
                for c in moves:
                    move = (mask + bottom_bit(c)) & column_mask(c)
                    v = -self.negamax(opp, mask | move, depth - 1, -WIN * 2, WIN * 2, 1)
                    scores.append((v, c))
                v, c = max(scores, key=lambda x: (x[0], -ORDER.index(x[1])))
                best = c
                moves.sort(key=lambda m: -dict((cc, vv) for vv, cc in scores)[m])
                if v >= WIN - 100:
                    break
                depth += 1
        except Timeout:
            pass
        return best


def searcher(obs, config):
    mine, mask = from_kaggle(obs.board, obs.mark)
    return int(Searcher().choose(mine, mask))
