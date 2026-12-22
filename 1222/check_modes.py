from graded import *
for i in range(8):
    p = dict(kind=i%7,mode=i,curve=i%4,reverse=bool(i%2),stretch=1.25,n=88,lo=1.3,hi=2.3)
    m = solve(compute(p))
    assert m.is_volume
    print(i,m.parts,m.pore)
m=solve(compute(dict(shape=5,dims=(144,12,12),lo=1.6,n=160)))
assert m.is_volume
print('ellipse',m.parts)
