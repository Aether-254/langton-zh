"""Replay each distinct witness and compare tables. Standard Python 3."""
import argparse
import json
from pathlib import Path

L = 104

def require(test, detail):
    if not test:
        raise ValueError(detail)

def prove(marks, T, shift):
    """Compare colours on all future reads before and after a translated lap."""
    u, v = shift
    require(abs(u) == abs(v) == 2, shift)
    grid = set(marks)
    x, y, d = 0, 0, 0
    lap = set()
    turns = []
    for i in range(T + L):
        p = x, y
        if i == T:
            initial, pose = grid.copy(), (x, y, d)
        if i >= T:
            lap.add(p)
        turns.append(p in grid)
        d = (d + (-1 if p in grid else 1)) % 4
        grid.symmetric_difference_update((p,))
        x += (0, 1, 0, -1)[d]
        y += (1, 0, -1, 0)[d]
    require((x-u, y-v, d) == pose, ("pose", marks, T, shift))
    require(T == 0 or turns[T-1] != turns[T+L-1], ("earlier onset", marks, T))

    # Future reads are contained in lap + k*shift, k >= 0. Points on
    # one such ray have constant v*x - u*y and fixed x mod |u|.
    # Retain the earliest x along the directed ray in each class.
    start = {}
    def key(a, b):
        return v*a-u*b, a % abs(u)
    for a, b in lap:
        k = key(a, b)
        start[k] = min(start.get(k, u*a), u*a)
    shifted = {(a-u, b-v) for a,b in grid}
    for a, b in initial ^ shifted:
        k = key(a, b)
        require(k not in start or u*a < start[k], ("future conflict", marks, T, a, b))

def integer(a):
    return type(a) is int

def check(file, checked, known):
    cells = {}
    with open(file) as src:
        for line in src:
            row = json.loads(line)
            n,r,lists,T,shift,black = (row[k] for k in ["n","R","lists_exact_n","steps","shift","black"])
            require(all(map(integer, (n,r,lists,T))) and min(n,r,lists,T)>=0, row)
            require((n,r) not in cells, ("duplicate", n,r))
            require(len(shift)==2 and all(map(integer,shift)), row)
            marks = tuple(sorted(tuple(p) for p in black))
            require(len(set(marks))==len(marks)<=n, row)
            require(all(integer(x) and abs(x)<=r for p in marks for x in p)
                    and all(len(p)==2 for p in marks), row)
            answer = T, tuple(shift)
            if marks not in checked:
                prove(marks,*answer)
                checked[marks] = answer
            require(checked[marks] == answer, ("different answers", row))
            cells[n,r] = lists,T,marks
    N,R = max(n for n,r in cells),max(r for n,r in cells)
    require(len(cells)==(N+1)*(R+1), ("incomplete rectangle", file))
    for (n,r),(count,T,marks) in sorted(cells.items()):
        require(n or count==1, ("empty start", n,r))
        require(n!=1 or 1<=count<=(2*r+1)**2, ("one mark", n,r))
        require(r or count==int(n<=1), ("origin only", n,r))
        require(not r or count>=cells[n,r-1][0], ("decreasing count", n,r))
        radius = max((abs(x) for p in marks for x in p),default=0)
        require(cells[len(marks),radius][1]==T, ("misplaced witness",n,r))
        for prev in ((n-1,r),(n,r-1)):
            if prev in cells:
                require(cells[prev][1]<=T, ("decreasing maximum", n,r))
        require(known.setdefault((n,r),(count,T))==(count,T), ("disagree",file,n,r))
    print(file, len(cells), "rows verified, last maximum", cells[N,R][1], flush=True)
    return cells

if __name__=="__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("tables",nargs="+")
    arg.add_argument("--export",type=Path,help="write first table for sample.cpp")
    opt = arg.parse_args()
    saved,known,first = {},{},None
    for table in opt.tables:
        result = check(table,saved,known)
        if first is None:
            first = result
    print(len(saved), "distinct witnesses proved,",len(known),"distinct cells")
    if opt.export:
        with opt.export.open("x") as out:
            for (n,r),(_,T,b) in sorted(first.items()):
                print(n,r,T,*saved[b][1],len(b),*(x for p in b for x in p),file=out)
