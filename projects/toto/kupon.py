#!/usr/bin/env python3
"""Spor Toto kupon iyileştirici.
Kullanım: python3 kupon.py data.json   -> data.json içine "oneri" yazar, özet basar.
İhtimal = bahis oranlarından (marj orantılı çıkarılır). Oran yoksa oynanma yüzdesinden kaba tahmin (tahmini=true).
Kalabalık = oynanma^1.43 (6 haftanın gerçek kazanan sayılarına oturtuldu).
Hedef 14 ve 15 (26.12.2026'dan beri): kolon listesi 14+ ihtimalini, az oynanan kolonlara hafif ağırlıkla, büyütür; sistem kuponu yalnızca 14+ ihtimalini büyütür.
Yüzdeler oranlarla çok uyumsuzsa (2026-27 17. ve 20. haftalar gibi bozuk veri) yüzdeler yok sayılır, yalnızca tutma ihtimaline göre kupon kurulur."""
import sys,json,numpy as np
KAPPA,RHO,US=1.43,0.75,0.64          # kalabalık keskinliği, havuz/satış, yüzde->ihtimal üssü
PAY={12:.20,13:.17,14:.18,15:.45}    # 13. haftadan beri havuz payları (resmi ikramiyelerden çözüldü)
OPS=[(0,),(1,),(2,),(0,1),(0,2),(1,2),(0,1,2)]
AD="1X2"
def ihtimal(oran,oyn):
    P=[];T=[]
    for o,q in zip(oran,oyn):
        ok=o and len(o)==3 and all(x and x>1 for x in o)
        if ok: a=1/np.array(o,float)
        elif q and all(x is not None for x in q): a=np.maximum(np.array(q,float),.005)**US
        else: a=np.array([.445,.245,.31])
        P.append(a/a.sum());T.append(not ok)
    return np.array(P),T
def kalabalik(oyn,P):
    C=[]
    for q,p in zip(oyn,P):
        a=np.maximum(np.array(q,float),.005) if q and all(x is not None for x in q) else p**(1/US)
        a=(a/a.sum())**KAPPA;C.append(a/a.sum())
    return np.array(C)
def uyumsuzluk(oran,oyn):
    v=[]                              # sağlam haftalarda 0,03-0,09; bozuk 20. haftada 0,41
    for o,q in zip(oran,oyn):
        if o and q and all(x and x>1 for x in o) and all(x is not None for x in q):
            a=1/np.array(o,float);a/=a.sum();b=np.maximum(np.array(q,float),.01);b/=b.sum();v.append(float((a*np.log(a/b)).sum()))
    return float(np.mean(v)) if len(v)>=5 else None
class Sim:
    def __init__(s,P,C,havuz,devir=0,pay=PAY,n=60000,seed=1):
        r=np.random.default_rng(seed);s.P=P
        u=r.random((n,15));s.y=(u[:,:,None]>P.cumsum(1)[None,:,:2]).sum(2)
        c=C[np.arange(15),s.y];d=np.zeros((5,n));d[0]=1   # d[j]: j yanlış
        for i in range(15):
            q=c[:,i]
            for j in (4,3,2,1): d[j]=d[j]*q+d[j-1]*(1-q)
            d[0]*=q
        N=havuz/(10*RHO);s.lam=N*d[:4]
        s.pool=np.array([pay[15]*havuz+devir,pay[14]*havuz,pay[13]*havuz,pay[12]*havuz])
    def ev(s,k,detay=False):
        M=np.zeros((15,3),bool)
        for i,a in enumerate(k): M[i,list(a)]=True
        hit=M[np.arange(15),s.y];miss=15-hit.sum(1);ix=np.flatnonzero(miss<=3);h=hit[ix]
        c=np.zeros((4,len(ix)));c[0]=1
        for i,a in enumerate(k):
            z=len(a);A=np.where(h[:,i],1.,0.);B=np.where(h[:,i],z-1.,z)
            if z==1 and h[:,i].all(): continue
            for j in (3,2,1): c[j]=c[j]*A+c[j-1]*B
            c[0]=c[0]*A
        L=s.lam[:,ix];g=np.where(c>0,c*s.pool[:,None]/(c+L),0)
        g[0]=np.where(c[0]>0,s.pool[0]*(1-np.exp(-L[0]))/np.maximum(L[0],1e-12),0)
        n=len(miss)
        if not detay: return g.sum()/n
        t=g.sum(0);return dict(ev=t.sum()/n,ev15=g[0].sum()/n,p12=len(ix)/n,p13=(miss<=2).mean(),p14=(miss<=1).mean(),p15=(miss==0).mean(),med=float(np.median(t)) if len(t) else 0)
def p14(k,P):
    """Sistem kuponunun 14 veya 15 tutturma ihtimali."""
    a,b=1.,0.
    for i,o in enumerate(k): h=sum(P[i][j] for j in o);a,b=a*h,b*h+a*(1-h)
    return a+b
def kolon(k): return int(np.prod([len(a) for a in k]))
def ara(f,k,maxk,taban=None):
    """Yerel arama: tek maç ve ikili değişimler, ilk iyileşme."""
    best=f(k);rng=np.random.default_rng(3);iyi=True
    while iyi:
        iyi=False
        H=[((i,a),) for i in range(15) for a in OPS]+[((i,a),(j,b)) for i in range(15) for j in range(i) for a in OPS for b in OPS if len(a)*len(b)>1]
        for t in rng.permutation(len(H)):
            z=list(k)
            for i,a in H[t]: z[i]=a
            if z==list(k) or kolon(z)>maxk or (taban and not taban(z)): continue
            v=f(z)
            if v>best*(1+1e-6): best=v;k=z;iyi=True
    return k
def oner(P,maxk=50): return ara(lambda k:p14(k,P),[(int(p.argmax()),) for p in P],maxk)
def yaz(k): return ["".join(AD[j] for j in a) for a in k]
LISTE,ANA,ALFA=50,30,.2               # liste uzunluğu, ana kupon (ilk 30 satır), az oynanan kolona verilen ağırlık
US3=3**np.arange(14,-1,-1)
def coz(i): return ((np.asarray(i)[...,None]//US3)%3).astype(np.int8)
def komsu(q):
    """Kolonun kendisi ve ondan tek maçla ayrılan 30 sonuç: bunlardan biri gelirse kolon 14+ yapar."""
    q=np.atleast_2d(q).astype(int);b=q@US3;o=[b]
    for i in range(15):
        for d in (1,2): o.append(b+((q[:,i]+d)%3-q[:,i])*US3[i])
    return np.stack(o,1)
def dagilim(P):
    """3^15 sonucun her biri için tam isabet ve tek hata ihtimali."""
    a=np.ones(1,np.float32);b=np.zeros(1,np.float32);P=np.asarray(P,np.float32)
    for i in range(15): b=(np.multiply.outer(b,P[i])+np.multiply.outer(a,1-P[i])).ravel();a=np.multiply.outer(a,P[i]).ravel()
    return a,b
def hedef14(P,C,havuz,devir=0,n=LISTE,aday=30000):
    """Açgözlü 14 kapsaması. Liste sıralıdır: ilk k satır, k kolonluk kupondur. İhtimaller tam hesaptır, simülasyon değil."""
    p,_=dagilim(P);l0,l1=dagilim(C);N=havuz/(10*RHO)
    o14=PAY[14]*havuz/(1+N*l1);o15=(PAY[15]*havuz+devir)/(1+N*l0);w=p*o14**ALFA
    b=w.reshape((3,)*15);t=b.copy()
    for i in range(15): t+=b.sum(i,keepdims=True)-b
    A=coz(np.argpartition(-t.ravel(),aday)[:aday]);del t
    kom=komsu(A);acik=w.copy();sec=[]
    for _ in range(n):
        v=acik[kom].sum(1);i=int(v.argmax());sec.append(i);acik[kom[i]]=0
    def ozet(k):
        z=kom[sec[:k]];u,ad=np.unique(z,return_counts=True);tam=np.isin(u,z[:,0]);v=p[u].astype(float)
        g=(ad-tam)*o14[u]+tam*o15[u];s=np.argsort(g);c=v[s].cumsum();return dict(p14=round(float(v.sum()),5),p15=round(float(v[tam].sum()),6),ortanca=round(float(g[s][np.searchsorted(c,c[-1]/2)])))
    return A[sec],ozet
def olc(S,K):
    """Kolon listesinin 12+ ihtimali ve tutarsa ortanca ikramiyesi (seçimde kullanılmayan örneklemle)."""
    c=np.zeros((4,len(S.y)))
    for q in K:
        w=15-(S.y==q).sum(1)
        for j in range(4): c[j]+=w==j
    t=(c*S.pool[:,None]/np.maximum(c+S.lam,1e-12)).sum(0);h=c.sum(0)>0
    return dict(p12=float(h.mean()),p13=float((c[:3].sum(0)>0).mean()),p14=float((c[:2].sum(0)>0).mean()),med=float(np.median(t[h])) if h.any() else 0,evKucuk=float((c[1:]*S.pool[1:,None]/(c[1:]+S.lam[1:])).sum(0).mean()))
def main(yol):
    D=json.load(open(yol,encoding="utf-8"));m=D["maclar"]
    oran=[x.get("oran") for x in m];oyn=[x.get("oyn") for x in m]
    u=uyumsuzluk(oran,oyn);sup=u is not None and u>.2
    if sup: oyn=[None]*len(m)
    P,T=ihtimal(oran,oyn);C=kalabalik(oyn,P)
    dv=float(D.get("devir") or 0);hv=float(D.get("havuzTahmini") or 100e6);maxk=int(float(D.get("butce") or 500)//float(D.get("kolonFiyat") or 10))
    k=oner(P,maxk)
    S=Sim(P,C,hv,dv,n=400000,seed=99);r=S.ev(k,True)
    D["oneri"]={"secim":yaz(k),"kolon":kolon(k),"tutar":kolon(k)*float(D.get("kolonFiyat") or 10),"p12":round(r["p12"],4),"p13":round(r["p13"],4),"p14":round(r["p14"],5),"p15":round(r["p15"],6),"ortanca":round(r["med"]),"evKucuk":round(r["ev"]-r["ev15"]),"ev":round(r["ev"]),"ihtimal":[[round(float(x),3) for x in p] for p in P],"tahmini":T,"eksikOran":int(sum(T)),"yuzdeSupheli":sup}
    F,oz=hedef14(P,C,hv,dv);fk=float(D.get("kolonFiyat") or 10);D.pop("filtreli",None)
    D["hedef14"]={"kolonlar":["".join(AD[j] for j in q) for q in F],"ana":ANA,"secenek":[dict(kolon=n,tutar=n*fk,p12=round(olc(S,F[:n])["p12"],4),**oz(n)) for n in (ANA,LISTE)]}
    s=json.dumps({a:b for a,b in D.items() if a!="maclar"},ensure_ascii=False)[:-1]+',"maclar":[\n'+",\n".join(json.dumps(x,ensure_ascii=False) for x in m)+"\n]}\n"
    json.loads(s);open(yol,"w",encoding="utf-8").write(s)
    o=D["oneri"];print(o["kolon"],"kolon",o["tutar"],"TL | 12+ %.1f%%"%(100*o["p12"]),"| oranı eksik maç:",o["eksikOran"],"| UYARI: oynanma yüzdeleri bozuk görünüyor, kullanılmadı" if sup else "")
    for x,a in zip(m,o["secim"]): print(x["no"],x["mac"],"→",a)
    print("Sistem kuponu 14+ %.2f%%"%(100*o["p14"]))
    for f in D["hedef14"]["secenek"]: print("KOLON LİSTESİ:",f["kolon"],"kolon",f["tutar"],"TL | 14+ %.2f%% | 15 %.3f%% | 12+ %.1f%%"%(100*f["p14"],100*f["p15"],100*f["p12"]),"| 14+ tutarsa ortanca",f["ortanca"],"TL")
if __name__=="__main__": main(sys.argv[1])
