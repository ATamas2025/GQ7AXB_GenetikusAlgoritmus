"""Napi laboratóriumi kapacitástervezés, egy laboráns, saját GA."""
import argparse
import csv
import random
from functools import lru_cache

# Bemeneti adatok: itt módosítható a napi vizsgálati igény.
IGENY = {"A": 3, "B": 0, "C": 0, "D": 0,  # aszfalt mintavételi típusok
         "beton_tores": 4, "beton_beerkezes": 0, "beton_vizzaras": 0,
         "beton_fagy": 0, "bitumen": 1, "kozet": 2}
SURGOS_BETON = 0  # az első ennyi betonvizsgálat kötelező
NAP, EBED_KEZDET, EBED = 510, 300, 30
NETTO = NAP - EBED
KATEGORIAK = ("aszfalt", "beton", "bitumen", "kozet")
GEPEK = {"analizator": 1, "piknometer": 1, "exszikkator": 2, "szitasor": 1}
BETON_IDO = {"beton_tores": 18, "beton_beerkezes": 10,
             "beton_vizzaras": 15, "beton_fagy": 20}
MINTAVETEL = {"A": 8, "B": -120, "C": 10, "D": 60}


def munkak(igeny, surgos):
    lista, beton_db = [], 0
    for tipus, db in igeny.items():
        if db < 0: raise ValueError("Negatív mintaszám!")
        for _ in range(db):
            kat = "aszfalt" if tipus in MINTAVETEL else "beton" if tipus in BETON_IDO else tipus
            kotelezo = kat == "aszfalt" or (kat == "beton" and beton_db < surgos)
            lista.append((tipus, kat, kotelezo))
            beton_db += kat == "beton"
    return lista


def muveletek(jobs, sorrend):
    """Pozitív idő: ember dolgozik; negatív: gépi/várakozási idő."""
    ops, pik, bit, veg = [], {"aszfalt": [], "kozet": []}, [], {}
    def add(j, nev, idok, elo=(), gep=None):
        i = len(ops)
        ops.append((j, nev, tuple(idok), tuple(elo), gep))
        return i
    for j in sorrend:
        tipus, kat, _ = jobs[j]
        if kat == "aszfalt":
            m = add(j, "Mintavétel / melegítés", [MINTAVETEL[tipus]])
            e = add(j, "Előkészítés és kimérés", [22], [m])
            a = add(j, "Analizátor", [5,-50,5], [e], "analizator")
            s = add(j, "Áthelyezés és szárítás", [5,-40], [a])
            h = add(j, "Exszikkátor", [-30], [s], "exszikkator")
            k = add(j, "Kőváz előkészítés", [3], [h])
            k = add(j, "Gépi szitálás", [-20], [k], "szitasor")
            k = add(j, "Kézi szitálás és mérés", [10], [k])
            m = add(j, "Marshall készítés és hűtés", [10,-30], [e])
            m = add(j, "Marshall kipréselés és vízben tartás", [7,-60], [m])
            m = add(j, "Marshall visszamérés", [10], [m])
            pik[kat].append((j,e)); veg[j] = [k,m]
        elif kat == "beton":
            veg[j] = [add(j, tipus, [BETON_IDO[tipus]])]
        elif kat == "kozet":
            e = add(j, "Kőzetszárítás", [-60])
            l = add(j, "Lemezesség", [15], [e])
            s = add(j, "Kőzetszitálás", [30], [e], "szitasor")
            pik[kat].append((j,e)); veg[j] = [l,s]
        else:
            bit.append(j)
    # Két azonos típusú piknométeres minta egy közös ciklusban.
    for csoport in pik.values():
        for i in range(0,len(csoport),2):
            par = csoport[i:i+2]; n = len(par)
            p = add(par[0][0], "Piknométer: " + ", ".join(str(j+1) for j,_ in par),
                    [10*n,-40,10*n], [e for _,e in par], "piknometer")
            for j,_ in par: veg[j].append(p)
    # Bitumen: napi közös előkészítés és takarítás.
    if bit:
        e = add(bit[0], "Bitumen közös előkészítés", [120])
        meresek = []
        for j in bit:
            p = add(j, "Tűpenetráció", [30], [e])
            q = add(j, "Lágyuláspont", [20], [p])
            veg[j] = [q]; meresek.append(q)
        t = add(bit[0], "Bitumen közös takarítás", [60,-60], meresek)
        for j in bit: veg[j].append(t)
    for j in sorrend: add(j, "Adminisztráció", [8], veg[j])
    return ops


def utemezes(ops, sorrend):
    """Perces erőforrás-naptár bitmaszkokkal; egy ember, véges gépkapacitás."""
    ember = ((1 << EBED)-1) << EBED_KEZDET
    gepek = {g:[0]*db for g,db in GEPEK.items()}
    kesz, terv = {}, []
    rang = {j:i for i,j in enumerate(sorrend)}
    hatralevo = sorted(range(len(ops)), key=lambda i:(rang[ops[i][0]],i))
    while hatralevo:
        lehet = []
        for i in hatralevo:
            j, nev, idok, elo, gep = ops[i]
            if not all(e in kesz for e in elo): continue
            hossz, maszk = 0, 0
            for d in idok:
                if d > 0: maszk |= ((1 << d)-1) << hossz
                hossz += abs(d)
            foglalas = (1 << hossz)-1
            kezdet = max((kesz[e] for e in elo), default=0)
            for t in range(kezdet,NAP-hossz+1):
                if ember & (maszk << t): continue
                slot = next((s for s,m in enumerate(gepek[gep]) if not m & (foglalas << t)), None) if gep else 0
                if slot is None: continue
                lehet.append((t+5*rang[j],t,i,hossz,maszk,foglalas,slot)); break
            else: return None  # későbbi foglalások csak szűkítik a naptárt
        if not lehet: return None
        _,t,i,hossz,maszk,foglalas,slot = min(lehet)
        j,nev,idok,elo,gep = ops[i]
        ember |= maszk << t
        if gep: gepek[gep][slot] |= foglalas << t
        kesz[i] = t+hossz
        terv.append((t,t+hossz,j,nev,idok,gep,slot))
        hatralevo.remove(i)
    return sorted(terv)


class Optimalizalo:
    def __init__(self,jobs):
        self.jobs, self.n = jobs, len(jobs)
        self.bitek = max(1,self.n.bit_length())  # bináris sorrendkulcs/minta
        self.mutalhato = [i for i,j in enumerate(jobs) if not j[2]] + list(range(self.n,self.n*(1+self.bitek)))

    def init_population(self,meret):
        def egyed(alap=False):
            return [int(j[2] or (not alap and random.random()<.45)) for j in self.jobs] + [random.randrange(2) for _ in range(self.n*self.bitek)]
        return [egyed(True)] + [egyed() for _ in range(meret-1)]

    def dekodol(self,c):
        def kulcs(j):
            i = self.n+j*self.bitek
            return tuple(c[i:i+self.bitek]),j
        return tuple(sorted((j for j in range(self.n) if c[j] or self.jobs[j][2]),key=kulcs))

    @lru_cache(maxsize=30000)
    def ertekel(self,sorrend):
        ops = muveletek(self.jobs,sorrend)
        aktiv = sum(d for _,_,idok,_,_ in ops for d in idok if d>0)
        if aktiv > NETTO: return (0,-(aktiv-NETTO)),None
        terv = utemezes(ops,sorrend)
        if terv is None: return (0,-1),None
        db = tuple(sum(self.jobs[j][1]==k for j in sorrend) for k in KATEGORIAK)
        # Lexikografikus fitness: aszfalt > beton > bitumen > kőzet.
        return (1,*db,aktiv,-max((t[1] for t in terv),default=0)),terv

    def fitness(self,c): return self.ertekel(self.dekodol(c))[0]

    def selection(self,pop):
        return max(random.sample(pop,min(3,len(pop))),key=self.fitness)

    def crossover(self,a,b,rate=.9):
        if len(a)>1 and random.random()<rate:
            p=random.randrange(1,len(a)); return a[:p]+b[p:],b[:p]+a[p:]
        return a[:],b[:]

    def mutation(self,c,rate):
        if self.mutalhato and random.random()<rate:
            i=random.choice(self.mutalhato); c[i]=1-c[i]

    def run(self,pop_size=50,mutation_rate=.05,generations=100,seed=42):
        random.seed(seed); self.ertekel.cache_clear()
        pop=self.init_population(pop_size); history=[]
        for g in range(generations+1):
            best=max(pop,key=self.fitness); f=self.fitness(best)
            history.append((g,*f) if f[0] else (g,0,0,0,0,0,0,0))
            if g==generations: break
            uj=[best[:]]  # elitizmus
            while len(uj)<pop_size:
                a,b=self.crossover(self.selection(pop),self.selection(pop))
                self.mutation(a,mutation_rate); self.mutation(b,mutation_rate)
                uj.extend([a,b])
            pop=uj[:pop_size]
        return self.dekodol(best), self.ertekel(self.dekodol(best)),history


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--population',type=int,default=50); p.add_argument('--mutation',type=float,default=.05)
    p.add_argument('--generations',type=int,default=100); p.add_argument('--seed',type=int,default=42)
    p.add_argument('--experiments',action='store_true'); a=p.parse_args()
    if a.population<2 or a.generations<0 or not 0<=a.mutation<=1: p.error('Hibás GA-paraméter.')
    jobs=munkak(IGENY,SURGOS_BETON); ga=Optimalizalo(jobs)
    settings=[(a.population,a.mutation,a.seed)] if not a.experiments else [(n,r,s) for n in (20,50,100) for r in (.01,.05,.15) for s in (1,2,3)]
    legjobb = None
    with open('fitness.csv','w',newline='',encoding='utf-8-sig') as file:
        w=csv.writer(file,delimiter=';'); w.writerow(['populacio','mutacio','seed','generacio','ervenyes',*KATEGORIAK,'aktiv_perc','minusz_befejezes','fitness_pont'])
        for n,r,s in settings:
            sorrend,(f,terv),history=ga.run(n,r,a.generations,s)
            # A lexikografikus fitness számszerű, diagramhoz használható megfelelője.
            def pont(h):
                if not h[1]: return 0
                ertek=0
                for x in h[2:6]: ertek=ertek*(len(jobs)+1)+x
                return (ertek*(NETTO+1)+h[6])*(NAP+1)+NAP+h[7]+1
            w.writerows((n,r,s,*h,pont(h)) for h in history)
            if legjobb is None or f>legjobb[1][0]: legjobb=(sorrend,(f,terv))
            print(f'Populáció={n}, mutáció={r}, seed={s}: fitness={f}')
    sorrend,(f,terv)=legjobb
    if terv is None:
        with open('munkaterv.csv','w',encoding='utf-8-sig') as file: file.write('Nincs érvényes terv.\n')
        print('Túl sok a feladat! Túlórázni kéne... sírunk a sarokban!')
        print('A keresés nem talált érvényes napi tervet; ez nem bizonyítja, hogy nincs ilyen.'); return
    print(f'Elvégezhető: {len(sorrend)}/{len(jobs)} minta, aktív munka: {f[-2]}/{NETTO} perc')
    if len(sorrend)==len(jobs): print('Juhúú, jók vagyunk! Beleférünk a munkaidőbe!')
    else: print('Túl sok a feladat! Túlórázni kéne... sírunk a sarokban! A kiválasztott terv viszont belefér.')
    print('Halasztott:', ', '.join(f'{j+1}: {t[0]}' for j,t in enumerate(jobs) if j not in sorrend) or 'nincs')
    with open('munkaterv.csv','w',newline='',encoding='utf-8-sig') as file:
        w=csv.writer(file,delimiter=';'); w.writerow(['kezdet_perc','veg_perc','minta','muvelet','aktiv','gep'])
        for start,end,j,nev,idok,gep,slot in terv:
            t=start
            for d in idok:
                w.writerow([t,t+abs(d),j+1,nev,int(d>0),gep or '']); t+=abs(d)
            print(f'{start:3}-{end:3} perc | {j+1:2}. minta | {nev}')


if __name__=='__main__': main()
