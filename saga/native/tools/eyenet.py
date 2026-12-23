import numpy as np,torch,sys,time
from torch import nn; torch.set_num_threads(2); torch.manual_seed(0)
d=np.load('work/track/eyes.npz'); x=d['x'].astype(np.float32); a=d['ap']; t=d['t']; c=np.nanmedian(a[(t>1)&(t<6)],0); y=np.clip(a/c,0,2.6).astype(np.float32)
wink=((t>29.8)&(t<42.5)); jump=np.zeros(len(t),bool); odd=np.abs(np.log((y[:,0]+.15)/(y[:,1]+.15)))>.45
old=np.maximum(np.load('work/track/eyenet.npy'),0)
for e,(a_,b_) in ((0,(30.8,34.5)),(1,(36.3,41.2))):
    q=(t>a_)&(t<b_); own,oth=old[:,e],old[:,1-e]; shut=q&(own<.62)&(oth>own+.08); y[shut,e]=np.minimum(own[shut]*.35,.15); y[shut,1-e]=np.maximum(oth[shut],.8); wink[shut]=False; odd[shut]=False; print('winks',e,shut.sum())
special=np.zeros(len(t),bool); special|=((t>30.8)&(t<41.2)&~wink)
use=~wink&~odd; val=(np.floor(t/7)%5==0)&~special; print('train',(use&~val).sum(),'val',(use&val).sum(),'odd',odd.sum())
class Net(nn.Module):
    def __init__(s):
        super().__init__(); f=lambda i,o,k=2:nn.Sequential(nn.Conv2d(i,o,3,k,1),nn.BatchNorm2d(o),nn.ReLU())
        s.b=nn.Sequential(f(1,16,1),f(16,24),f(24,32),f(32,48),nn.Flatten(),nn.Dropout(.3),nn.Linear(48*4*6,48),nn.ReLU(),nn.Linear(48,1))
    def forward(s,x): x=(x-x.mean((1,2,3),keepdim=True))/(x.std((1,2,3),keepdim=True)+4.); return s.b(x)[:,0]
def aug(x):
    n=len(x); th=torch.randn(n)*.10; sc=1+torch.randn(n)*.08; sq=1+torch.randn(n)*.05; A=torch.zeros(n,2,3); A[:,0,0]=torch.cos(th)*sc; A[:,0,1]=-torch.sin(th)*sc*2/3; A[:,1,0]=torch.sin(th)*sc*1.5; A[:,1,1]=torch.cos(th)*sc*sq; A[:,0,2]=torch.randn(n)*.10; A[:,1,2]=torch.randn(n)*.12
    x=nn.functional.grid_sample(x,nn.functional.affine_grid(A,x.shape,align_corners=False),padding_mode='border',align_corners=False)
    g=torch.exp(torch.randn(n,1,1,1)*.25); x=255*(x/255).clamp(0,1)**g; r=torch.rand(n,1,1,1)<.35; b=nn.functional.avg_pool2d(x,3,1,1); x=torch.where(r,b,x)
    ramp=torch.linspace(-1,1,48)[None,None,None]*torch.randn(n,1,1,1)*18; return x+ramp+torch.randn_like(x)*torch.rand(n,1,1,1)*7
X=torch.from_numpy(x); Y=torch.from_numpy(y); tr=np.where(use&~val)[0]; w=1/np.maximum(np.histogram(y[tr].mean(1),20,(0,2.6))[0],25)[np.minimum((y[tr].mean(1)/.13).astype(int),19)]; w=w*np.where(special[tr],6.,1.); w/=w.sum()
net=Net(); opt=torch.optim.AdamW(net.parameters(),2e-3,weight_decay=2e-2); N=1100; sch=torch.optim.lr_scheduler.OneCycleLR(opt,4e-3,N); s=time.time()
for i in range(N):
    k=np.random.choice(tr,128,p=w); e=np.random.randint(0,2,128); l=nn.functional.smooth_l1_loss(net(aug(X[k,e][:,None])),Y[k,e],beta=.2); opt.zero_grad(); l.backward(); opt.step(); sch.step()
    if i%200==0: print(i,round(float(l),4),f'{time.time()-s:.0f}s',flush=True)
net.eval()
with torch.no_grad(): P=torch.stack([net(X[:,e][:,None]) for e in (0,1)],1).numpy()
v=use&val; print('val abs err',np.abs(P[v]-y[v]).mean().round(3),'corr',np.corrcoef(P[v].ravel(),y[v].ravel())[0,1].round(3))
q=(t>30)&(t<42); print([(round(float(T),1),round(float(A),1),round(float(B),1)) for T,(A,B) in zip(t[q],P[q])][::2])
r=np.log((np.maximum(P,0)+.12)/(np.maximum(P,0)[:,::-1]+.12)); 
for th in (.5,.7,.9,1.1): m=np.abs(r[:,0])>th; z=~wink; print(th,'wink L',int(((r[:,0]<-th)&(t>30)&(t<36)).sum()),'R',int(((r[:,0]>th)&(t>36)&(t<42)).sum()),'elsewhere',int((m&z).sum()),np.unique(t[m&z].round())[:30])
np.save('work/track/eyenet.npy',P)
net.cpu(); torch.onnx.export(net,torch.zeros(2,1,32,48),'work/track/eyes.onnx',input_names=['eye'],output_names=['open'],dynamo=False); print('ok')
