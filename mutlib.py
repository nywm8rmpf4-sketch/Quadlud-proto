import itertools
adj={i:{j for j in range(81) if abs(i//9-j//9)+abs(i%9-j%9)==1} for i in range(81)}
def conn(A):
 A=set(A);seen={min(A)}; todo=list(seen)
 while todo:
  for y in adj[todo.pop()] & (A-seen):seen.add(y);todo.append(y)
 return seen==A
def tr(i,k):
 r,c=divmod(i,9)
 if k>=4:c=8-c
 for _ in range(k%4):r,c=c,8-r
 return r*9+c
def canon(cages,geom=False):
 return min(tuple(sorted((tuple(sorted(tr(i,k) for i in a)),0 if geom else total) for a,total in cages)) for k in range(8))
def sig(c):return tuple(sum(len(a)==n for a,_ in c) for n in range(1,5))
def distinct(A,sol):return len({sol[i] for i in A})==len(A)
def cage(A,sol):return (tuple(sorted(A)),sum(sol[i] for i in A))
def check(cs,sol):
 assert sorted(i for a,t in cs for i in a)==list(range(81)); assert sum(t for a,t in cs)==405
 assert all(1<=len(a)<=4 and conn(a) and distinct(a,sol) and sum(sol[i] for i in a)==t for a,t in cs)
def moves(cs,sol):
 for i,(a,_) in enumerate(cs):
  if len(a)!=1:continue
  for j,(b,_) in enumerate(cs):
   if i==j or not(adj[a[0]]&set(b)) or (len(b)==1 and j<i):continue
   orig=1+(len(b)==1);U=set(a)|set(b); parts=[]
   if len(U)<=4 and distinct(U,sol):parts.append([cage(U,sol)])
   if 4<=len(U)<=5:
    for size in range(2,len(U)-1):
     for A in itertools.combinations(sorted(U),size):
      B=U-set(A)
      if min(U) not in A or not(2<=len(B)<=4) or not conn(A) or not conn(B) or not distinct(A,sol) or not distinct(B,sol):continue
      parts.append([cage(A,sol),cage(B,sol)])
   for ps in parts:yield orig,i,j,ps
