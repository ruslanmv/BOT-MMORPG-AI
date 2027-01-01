"""Go back and fix it: the network plays, and every mistake becomes a lesson.

The network plays by itself. When Tux is lost or stuck, the game goes back a moment and looks for a
small change after which the network can play on by itself. What it did well and every fix are
the lessons of the next round (the ideas behind this: DAgger and expert iteration). Only made and
practice levels are used for lessons.

    python -m devtools.supertux_player.coach START.pt OUT.pt MINUTES
"""

import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch
from torch import nn

from .build import ROOT
from .learn import NUMBERS, PLAIN, Player, line, numbers, test
from .levels import levels
from .search import idea
from .world import COLS, MOVES, ROWS, World

STUCK = 16 * 5  # choices without new ground
BACK = (6, 12, 20, 32, 48, 72, 100)  # how far to go back, a little first
AHEAD, TAIL = 40, 24  # a fix is good if the network lives on for this long after it


class Coach:
    def __init__(self, state, rng):
        torch.set_num_threads(1)
        self.net, self.rng, self.w = Player().eval(), rng, World()
        self.net.load_state_dict(state)

    def own(self, f, seen, last, calm=2.0):
        """The network's own move; a little chance keeps it from running in circles."""
        with torch.inference_mode():
            logits, _ = self.net(torch.tensor(seen)[None], torch.from_numpy(numbers(f, last))[None])
        p = (logits[0] * calm).softmax(0).numpy().astype(np.float64)
        return int(self.rng.choice(len(MOVES), p=p / p.sum()))

    def attempt(self, f, seen, last, plan, steps, calm=2.0):
        """Plan first, then the network alone. Returns (fine, closest, moves)."""
        moves, near = [], f["to_go"]
        for k in range(steps):
            last = plan[k] if k < len(plan) else self.own(f, seen, last, calm)
            f, seen = self.w.act(MOVES[last])
            moves.append(last)
            near = min(near, f["to_go"])
            if f["state"]:
                return f["state"] > 0, -1e6 if f["state"] > 0 else near, moves
        return True, near, moves

    def fix(self, f, seen, last, need, tries):
        """From here: a change after which Tux gets further than before and lives."""
        best = None
        for k in range(tries):
            self.w.save()
            if k % 3 == 0:
                plan, calm = [], 0.7  # the network itself, a bit braver
            else:
                plan, calm = idea(self.rng, last)[: int(self.rng.integers(6, AHEAD))], 2.0
            fine, near, moves = self.attempt(f, seen, last, plan, len(plan) + AHEAD + TAIL, calm)
            self.w.back()
            if fine and near < need and (best is None or near < best[0] - 2):
                best = near, moves, plan
                if k > tries // 2:
                    break
        if not best:
            return None
        # random plans hold many moves that change nothing: keep only the shortest start that still helps
        _, moves, plan = best
        for n in (1, 2, 4, 6, 9, 12, 16, 20, 25, 30, 35):
            if n >= len(plan):
                break
            self.w.save()
            fine, near, short = self.attempt(f, seen, last, plan[:n], n + AHEAD + TAIL)
            self.w.back()
            if fine and near < need:
                moves, plan = short, plan[:n]
                break
        return moves, len(plan) or len(moves) - TAIL

    def game(self, name, seed, limit=45.0):
        """One level with going back. Returns what Tux saw, the moves, which were fixes, and how it went."""
        begin = time.time()
        self.w.load(name, seed)
        self.w.save()
        f, seen = self.w.again(seed)
        start = best = f["to_go"]
        seens, nums, moves, fixed, closest, quick = [], [], [], [], [], []
        lost = stuck = 0
        alone = None  # how far the network came before the first help
        idle, end, helped = 0, "time", 0
        while start < 1e8 and time.time() - begin < limit and len(moves) < 16 * 240:
            help_ = helped > 0
            helped -= 1
            if quick:
                last = quick.pop(0)
            else:
                last = self.own(f, seen, moves[-1] if moves else 0)
            seens.append(seen)
            nums.append(numbers(f, moves[-1] if moves else 0))
            moves.append(last)
            fixed.append(help_)
            f, seen = self.w.act(MOVES[last])
            if f["to_go"] < best - 0.1:
                best, idle = f["to_go"], 0
            else:
                idle += 1
            closest.append(best)
            if f["state"] > 0:
                end = "finish"
                break
            if f["state"] == 0 and idle <= STUCK:
                continue
            # lost or stuck: go back
            quick = []
            lost, stuck = lost + (f["state"] < 0), stuck + (f["state"] == 0)
            alone = best if alone is None else alone
            base = len(moves) - (idle if f["state"] == 0 else 0)
            for j, back in enumerate(BACK):
                at = max(0, base - back)
                self.w.back()
                self.w.save()
                f, seen = self.w.again(seed)
                for m in moves[:at]:
                    f, seen = self.w.act(MOVES[m])
                got = self.fix(f, seen, moves[at - 1] if at else 0, best - 2, 12 + 6 * j)
                if got or not at:
                    break
            if not got:
                end = "no way found"
                del seens[base:], nums[base:], moves[base:], fixed[base:]
                break
            del seens[at:], nums[at:], moves[at:], fixed[at:], closest[at:]
            best, idle, quick, helped = closest[-1] if closest else start, 0, got[0][:-TAIL], got[1]
        if end != "finish":  # the last moments may already be a trap
            cut = max(0, len(moves) - 40)
            del seens[cut:], moves[cut:], nums[cut:], fixed[cut:]
        way = 1.0 if end == "finish" else 1 - best / max(start, 1)
        told = dict(end=end, way=way, alone=1.0 if alone is None and end == "finish" else 1 - (alone or best) / max(start, 1),
                    lost=lost, stuck=stuck, blocks=(start - best if end != "finish" else start), n=len(moves), took=time.time() - begin)  # fmt: skip
        return (np.array(seens, np.uint8).reshape(-1, 3, ROWS, COLS), np.array(nums, np.float32).reshape(-1, NUMBERS),
                np.array(moves, np.int64), np.array(fixed, bool), told)  # fmt: skip


def collect(job):
    """Several levels one after the other, until the time is over."""
    state, names, seed, seconds = job
    rng = np.random.default_rng(seed)
    torch.manual_seed(seed)
    c, out, until = Coach(state, rng), [], time.time() + seconds
    while time.time() < until:
        try:
            out.append(c.game(names[rng.integers(len(names))], int(rng.integers(1 << 30))))
        except (RuntimeError, BrokenPipeError):
            c.w.close()
            c.w = World()
    c.w.close()
    return out


def study(net, opt, data, minutes):
    m, n, a, x = data
    torch.set_num_threads(4)
    net.train()
    begin, right, seen = time.time(), 0, 0
    while time.time() - begin < 60 * minutes:
        p = torch.randint(len(a), (512,))
        keep = torch.ones(len(p), NUMBERS)
        keep[torch.rand(len(p)) < 0.3, PLAIN:] = 0
        logits, _ = net(m[p], n[p] * keep)
        each = nn.functional.cross_entropy(logits, a[p], label_smoothing=0.02, reduction="none")
        weight = 1 + 3 * x[p].float()  # a fix teaches more than what it could do already
        loss = (each * weight).sum() / weight.sum()
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        right += (logits.argmax(1) == a[p]).sum().item()
        seen += len(p)
    torch.set_num_threads(1)
    return right / seen, seen


def main(start, out, minutes, seconds=240, learn=2.0, most=700_000):
    net = Player()
    net.load_state_dict(torch.load(start, weights_only=True))
    opt = torch.optim.AdamW(net.parameters(), 3e-4, weight_decay=0.01)
    made = tuple(f"made/{f.stem}" for f in sorted((ROOT / "made/made").glob("*.stl")))
    names = made + levels("practice") * max(1, len(made) // 300)
    begin, games, best, r = time.time(), [], -1.0, 0
    with ProcessPoolExecutor(4) as pool:
        while time.time() - begin < 60 * minutes:
            state = {k: v.detach().clone() for k, v in net.state_dict().items()}
            new = [g for part in pool.map(collect, [(state, names, 100 * r + w, seconds) for w in range(4)]) for g in part]
            told = [g[4] for g in new]
            games += [g[:4] for g in new if len(g[2]) > 30]
            while sum(len(g[2]) for g in games) > most:
                games.pop(0)
            data = [torch.from_numpy(np.concatenate([g[i] for g in games])) for i in range(4)]
            same, seen = study(net, opt, data, learn)
            r += 1
            trouble = sum(t["lost"] + t["stuck"] for t in told) / max(1, sum(t["blocks"] for t in told)) * 100
            print(r, f"{(time.time() - begin) / 60:.0f} min, {len(told)} levels, solved {np.mean([t['end'] == 'finish' for t in told]):.2f},",
                  f"alone {np.mean([t['alone'] for t in told]):.3f}, mistakes per 100 blocks {trouble:.2f},",
                  f"{len(data[2])} moments ({data[3].float().mean():.2f} fixes), same {same:.3f}, {seen} studied", flush=True)  # fmt: skip
            torch.save(net.state_dict(), str(out).replace(".pt", "-last.pt"))
            if r % 3 == 0:
                done = test(pool, net.state_dict(), "check")
                score = float(np.mean([g["way"] + (g["end"] == "finish") for g in done]))
                print("  check:", line(done), flush=True)
                if score > best:
                    best = score
                    torch.save(net.state_dict(), out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]))
