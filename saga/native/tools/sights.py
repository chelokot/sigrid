import numpy as np,struct,os
g=np.load('track/glr.npz'); b=np.load('track/body.npz')['j3']; h=np.load('track/hands.npz'); t=g['t']/1000
p,s=g['p'].astype('<f8'),g['s']; sz=np.ptp(p,axis=1).max(1)*1.2; blur=(s*sz[:,None]).astype('<f8') if s.ndim==2 else None
hk={int(k):i for i,k in enumerate(h['k'])}; print('hands',h['k'].min(),h['k'].max(),h['uv'].shape,s.shape,b.shape)
pal=np.load('track/palms.npy'); PAL={(int(a),int(c)) for a,c in pal[:,:2]}
def row(k):
    o=b''
    if np.median(s[k])<.05: o+=b'\1'+struct.pack('<Q',729)+p[k].tobytes()+struct.pack('<Q',729)+blur[k].tobytes()
    else: o+=b'\0'
    if k%2==0:
        j=b[k].astype('<f4'); up=(j[5]+j[6]-j[9]-j[10])/2; n=np.cross(j[5]-j[6],up); o+=b'\1'+struct.pack('<f',np.arctan2(n[0],-n[2]))+j[[7,8]].tobytes()+j[[62,41]].tobytes()+j[[5,6]].tobytes()
    else: o+=b'\0'
    for c in (0,1):
        i=hk.get(k)
        if i is None or not ((h['ver'][i,c]>.5).all() and ((h['uv'][i,c]>0)&(h['uv'][i,c]<[1280,720])).all(1).sum()>=12 and any((k+q,c) in PAL for q in (-1,0,1))): o+=b'\0'; continue
        o+=b'\1'+b''.join(h[n][i,c].astype('<f4').tobytes() for n in('uv','xyz','vis'))+struct.pack('<ff',h['z'][i,c],h['ver'][i,c].min())
    return o
def at(x): return int(np.argmin(abs(t-x)))
os.makedirs('sights',exist_ok=True)
for name,a,z in (('winks',29.5,47),('faces',52,58),('smiles',68,110),('mouth',110,139),('arms',206,266),('looks',192,203),('rant',158,191)):
    a,z=at(a),at(z); open(f'sights/{name}.bin','wb').write(struct.pack('<Q',z-a)+b''.join(row(k) for k in range(a,z))); print(name,a,z-a)
i=[hk[k] for k in hk]; w=h['z'][:,:]; print('hand depth pct',np.nanpercentile(w,[5,50,95]).round(2)); f=np.load('track/fit.npz')['T'][:,2]; print('face z',np.nanpercentile(f,[5,50,95]).round(2))
for n,(a,z) in {'arms1':(206,221),'arms2':(221,236),'arms3':(236,251),'arms4':(251,266)}.items():
    a,z=at(a),at(z); open(f'sights/{n}.bin','wb').write(struct.pack('<Q',z-a)+b''.join(row(k) for k in range(a,z)))
