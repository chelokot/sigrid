from fitrun import *
from seq import frames
d=np.load('track/fit.npz'); f=Fit(d['iden']); F=900.; j=f.j; W,H=48,32; MM=46.
def cut(im,R,t,e):
    X=R@(j[2+e]-j[1])+t; c=F*X[:2]/X[2]+np.array([640,360.]); q=F/X[2]*MM/1e3/W; ux,uy=R[:2,0]*q,-R[:2,1]*q
    if e==1: ux=-ux
    A=np.float32([[ux[0],uy[0],c[0]-ux[0]*W/2-uy[0]*H/2],[ux[1],uy[1],c[1]-ux[1]*W/2-uy[1]*H/2]])
    import cv2
    return cv2.warpAffine(im,A,(W,H),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
if __name__=='__main__':
    import cv2
    sg=np.median(s,1); ok=(sg<.03)&np.isfinite(d['T'][:,2])&(d['T'][:,2]>.1); ks=np.where(ok)[0]; O=np.zeros((len(ks),2,H,W),np.uint8)
    for n,im in enumerate(frames(ks,4)):
        g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY); R=d['R'][ks[n]]@FLIP
        for e in (0,1): O[n,e]=cut(g,R,d['T'][ks[n]],e)
    np.savez_compressed('track/eyes.npz',k=ks,x=O,ap=np.load('track/aperture.npy')[ks],t=d['t'][ks]); print(O.shape)
    pick=[np.argmin(abs(d['t'][ks]-x)) for x in (3,31.5,31.6,32.3,33,33.8,36.5,36.7,37.5,38.7,40.6,45,50,55)]
    cv2.imwrite('/tmp/claude-1000/-var-home-chelokot--t3-scratch-2026-12-22-10-15-5-6-a04bed4c/25dc6364-469f-4498-bcec-4c2205d2d232/scratchpad/eyes.png',cv2.resize(np.vstack([np.hstack([O[p,e] for p in pick]) for e in (0,1)]),None,fx=2.6,fy=2.6))
