import numpy as np,json,sys,time
from gnmfit import *
T0=z['template_vertex_positions'][idx].astype(float); ID=z['vertex_identity_basis'][:,idx].astype(float); EX=z['expression_basis'][:,idx].astype(float)
JT=z['template_joint_positions'].astype(float); JI=z['joint_identity_basis'].astype(float); N={n:i for i,n in enumerate(names)}
LOOK=[i for n,i in N.items() if 'look' in n]
eye=[G['left_eye'],G['right_eye']]
part=np.ones(len(idx)); part[G['ears']]=.02; part[T0[:,1]<.19]=.02; part[(~G['hockey_mask'])&(~G['tongue'])&(~G['teeth'])&(~G['eyes'])]*=.25
part[G['teeth']]=.05; part[G['left_orbital_region']|G['right_orbital_region']]*=2.; part[G['upper_lip']|G['lower_lip']]*=2.
F=1040.; C=np.array([640,360.])
def rot(v):
    a=np.linalg.norm(v); K=np.array([[0,-v[2],v[1]],[v[2],0,-v[0]],[-v[1],v[0],0]])
    return np.eye(3)+K if a<1e-9 else np.eye(3)+np.sin(a)/a*K+(1-np.cos(a))/a**2*K@K
def skew(p): o=np.zeros(p.shape[:-1]+(3,3)); o[...,0,1]=-p[...,2];o[...,0,2]=p[...,1];o[...,1,0]=p[...,2];o[...,1,2]=-p[...,0];o[...,2,0]=-p[...,1];o[...,2,1]=p[...,0]; return o
def proj(X): return F*X[:,:2]/X[:,2:]+C
def dproj(X):
    J=np.zeros((len(X),2,3)); J[:,0,0]=J[:,1,1]=F/X[:,2]; J[:,:,2]=-F*X[:,:2]/X[:,2:]**2; return J
FLIP=np.diag([1.,-1,-1])
def huber(r,s,k=2.5): e=np.linalg.norm(r,axis=1)/s; return np.where(e<k,1,k/np.maximum(e,1e-9))
def boxed(A,b,x,lo,hi,sweeps=40):
    r=b-A@x; d=np.diag(A)
    for _ in range(sweeps):
        m=0
        for i in range(len(b)):
            n=min(hi[i],max(lo[i],x[i]+r[i]/d[i])); s=n-x[i]
            if s: r-=A[:,i]*s; x[i]=n; m=max(m,abs(s))
        if m<1e-4: break
    return x
LAM=np.full(68,.35); LAM[[N[n] for n in N if 'tongue' in n]]=1.; 
for n in ('cheek_puff_l','cheek_puff_r','cheek_suck_l','cheek_suck_r','jaw_thrust','lips_toward','chin_raiser_t'): LAM[N[n]]=2.
HI=np.ones(68)*1.15; HI[LOOK]=0; LO=np.zeros(68)
class Fit:
    def __init__(s,iden): s.i=iden; s.b=T0+np.einsum('k,kvc->vc',iden,ID); s.j=JT+np.einsum('k,kjc->jc',iden,JI); s.w=np.zeros(68); s.g=np.zeros((2,2)); s.R=FLIP.copy(); s.t=None; s.o=np.zeros((len(idx),2))
    def shape(s,w,g):
        X=s.b+np.tensordot(w,EX,1)
        for k in (0,1): c=s.j[2+k]; X[eye[k]]=(X[eye[k]]-c)@rot([g[k,1],g[k,0],0]).T+c
        return X-s.j[1]
    def step(s,p,sig,n=4,prior=None,Q=None):
        sg=np.maximum(sig,.8)
        if s.t is None:
            m=part>.3; v=np.ptp(p[m],0)[1]/np.ptp(s.shape(s.w,s.g)[m],0)[1]; Z=F/v; c=p[m].mean(0); s.t=np.array([(c[0]-C[0])/v,(c[1]-C[1])/v,Z])+[0,np.mean(s.shape(s.w,s.g)[m,1]),0]
        for _ in range(n):
            Y=s.shape(s.w,s.g); X=Y@s.R.T+s.t; r=p-s.o-proj(X); wt=part*huber(r,sg)/sg**2; D=dproj(X); DR=D@s.R
            Jw=np.einsum('vab,kvb->vak',DR,EX); Jp=np.concatenate([-D@skew(Y@s.R.T),D],2)
            Je=np.zeros((len(p),2,4))
            for k in (0,1):
                S=skew(Y[eye[k]]+s.j[1]-s.j[2+k]); Je[eye[k],:,2*k]=-np.einsum('vab,vbc->vac',DR[eye[k]],S)[:,:,1]; Je[eye[k],:,2*k+1]=-np.einsum('vab,vbc->vac',DR[eye[k]],S)[:,:,0]
            Jq=np.concatenate([Jp,Je],2); q=np.sqrt(wt)[:,None,None]; A=(Jw*q).reshape(-1,68); B=(Jq*q).reshape(-1,10); y=(r*q[:,:,0]).ravel()
            Hqq=B.T@B; Hqq[np.arange(6),np.arange(6)]+=1e-6; Hqq[np.arange(6,10),np.arange(6,10)]+=30; bq=B.T@y; bq[6:]-=30*(s.g.ravel()-(0 if prior is None else .0))
            V=np.linalg.solve(Hqq,np.c_[B.T@A,bq]); H=A.T@A-(A.T@B)@V[:,:-1]; h=A.T@y-(A.T@B)@V[:,-1]+H@s.w
            H=H+np.diag(LAM*60)
            if prior is not None: H=H+np.diag(1/Q); h=h+prior/Q
            w=boxed(H,h,s.w.copy(),LO,HI); d=V[:,-1]-V[:,:-1]@(w-s.w); s.w=w; s.R=rot(d[:3])@s.R; s.t=s.t+d[3:6]; s.g=np.clip(s.g+d[6:].reshape(2,2),-.8,.8)
        s.r=r; s.X=X; return s.w
    def rigid(s): return s.R@FLIP
def learn(P,S,rounds=6):
    i=np.zeros(ID.shape[0]); fs=[Fit(i) for _ in P]
    for k in range(rounds):
        H=np.eye(len(i))*400.; h=np.zeros(len(i))
        for f,p,s_ in zip(fs,P,S):
            f.b=T0+np.einsum('k,kvc->vc',i,ID); f.j=JT+np.einsum('k,kjc->jc',i,JI); f.step(p,s_,3)
            sg=np.maximum(s_,.8); X=f.shape(f.w,f.g)@f.R.T+f.t; r=p-proj(X); q=np.sqrt(part*huber(r,sg))/sg; D=dproj(X)@f.R
            A=(np.einsum('vab,kvb->vak',D,ID-JI[:,1][:,None])*q[:,None,None]).reshape(-1,len(i)); y=(r*q[:,None]).ravel(); H+=A.T@A; h+=A.T@y+A.T@(A@i)
            f.e=np.median(np.linalg.norm(r,axis=1)[part>.3])
        i=np.linalg.solve(H,h)
    print('identity',np.abs(i).max().round(2),'px',np.mean([f.e for f in fs]).round(2)); return i,fs
