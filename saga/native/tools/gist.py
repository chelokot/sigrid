import sys, struct, numpy as np
def load(path):
    b=open(path,'rb').read(); p=8; n=struct.unpack_from('<Q',b)[0]; out=[]
    for _ in range(n):
        s={}
        if b[p]: 
            p+=1; m=struct.unpack_from('<Q',b,p)[0]; p+=8; s['at']=np.frombuffer(b,'<f8',2*m,p).reshape(-1,2); p+=16*m; p+=8; s['blur']=np.frombuffer(b,'<f8',m,p); p+=8*m
        else: p+=1
        if b[p]: p+=1; s['yaw']=struct.unpack_from('<f',b,p)[0]; p+=4*19
        else: p+=1
        s['hands']=[None,None]
        for h in range(2):
            if b[p]: p+=1; v=np.frombuffer(b,'<f4',21*6+2,p); p+=4*128; s['hands'][h]=dict(flat=v[:42].reshape(-1,2),depth=v[126],sure=v[127])
            else: p+=1
        out.append(s)
    return out
if __name__=='__main__':
    s=load(sys.argv[1])
    for k in range(int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4])):
        f=s[k]; print(k, 'blur %.2f'%np.median(f['blur']) if 'at' in f else 'no face', 'size %.0f'%np.ptp(f['at'][:,1]) if 'at' in f else '', 'yaw %.2f'%f['yaw'] if 'yaw' in f else '', [None if h is None else (h['flat'][9].round().tolist(),round(float(h['depth']),2),round(float(h['sure']),2)) for h in f['hands']])
