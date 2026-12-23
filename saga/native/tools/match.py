import sys; sys.path.insert(0,'..')
import numpy as np,json
from scipy.spatial import cKDTree
from scipy.optimize import nnls
import os; os.chdir('..')
from gnmfit import z,names
A='assets/'; man=json.load(open(A+'sigrid.json')); raw=np.memmap(A+'sigrid.bin',np.uint8)
TY={'float32':np.float32,'uint16':np.uint16,'uint8':np.uint8,'uint32':np.uint32}
def arr(n): e=man['arrays'][n]; t=TY[e['type']]; k=int(np.prod(e['shape'])); return np.frombuffer(raw[e['offset']:e['offset']+k*np.dtype(t).itemsize].tobytes(),t).reshape(e['shape'])
P=arr('skin.position').astype(float); NN=arr('skin.normal').astype(float); mo=arr('skin.morph').view(np.float16).reshape(54,-1,4)[:,:len(P),:3].astype(float); SH=man['shapes']; D=mo[0::2]
mask=arr('skin.scalp')[:,0]
face=(P[:,1]>1.47)&(P[:,2]>-.02)&(mask>-.5); print('face verts',face.sum())
eyeS=np.array(man['eyes'])[:,:3]; eyeG=z['template_joint_positions'][2:4].astype(float)
V=z['template_vertex_positions'].astype(float); I=z['vertex_identity_basis'].astype(float); E=z['expression_basis'].astype(float); gn=[str(x) for x in z['vertex_group_names']]; g=lambda n:z['vertex_groups'][gn.index(n)]>.5
t=eyeS.mean(0)-eyeG.mean(0); ids=np.where(g('hockey_mask')&g('skin')&~g('mouth_sock')&~g('eye_sockets'))[0]; print(len(ids),'t',t)
Pf=P[face]; Nf=NN[face]; tree=cKDTree(Pf); i=np.zeros(I.shape[0]); tr=t.copy()
tri=z['triangles']; 
def normals(X):
    n=np.zeros_like(X); f=np.cross(X[tri[:,1]]-X[tri[:,0]],X[tri[:,2]]-X[tri[:,0]])
    for k in range(3): np.add.at(n,tri[:,k],f)
    return n/np.linalg.norm(n,axis=1,keepdims=True).clip(1e-12)
lipG={'u':g('upper_lip'),'l':g('lower_lip')}
for it in range(25):
    X=V+np.einsum('k,kvc->vc',i,I)+tr; n=normals(X)[ids]; d,j=tree.query(X[ids],k=12); al=np.einsum('vkc,vc->vk',Nf[j],n); c=np.where(al>.5,d,9.); b=c.argmin(1); q=j[np.arange(len(ids)),b]; ok=c[np.arange(len(ids)),b]<(.02 if it<8 else .008)
    r=(Pf[q]-X[ids])[ok]; w=np.repeat(1/(1+(np.linalg.norm(r,axis=1)/.002)**2),3)
    J=np.concatenate([I[:,ids[ok]].reshape(len(i),-1),np.tile(np.eye(3),(1,ok.sum()))],0).T; H=(J*w[:,None]).T@J; H[np.arange(len(i)),np.arange(len(i))]+=2e-6*len(r)*.05; h=J.T@(w*r.ravel()); h[:len(i)]-=2e-6*len(r)*.05*i
    s=np.linalg.solve(H+1e-9*np.eye(len(H)),h); i+=s[:-3]; tr+=s[-3:]
print('icp mm',np.median(np.linalg.norm(r,axis=1))*1e3,'matched',ok.mean(),'id',np.abs(i).max())
X=V+np.einsum('k,kvc->vc',i,I)+tr; keep=ids[ok]; at=np.where(face)[0][q[ok]]

half=1/(1+np.exp(-P[at,0]/.004)); mid={'jaw','close','shift'}; col={}
for k,nm in enumerate(SH):
    if nm in mid: col[nm]=D[k][at]; continue
    if nm[-1] in 'LR' and nm[:-1] in('smile','browOuter','browDown'): col[nm[:-1]+'_'+nm[-1].lower()]=D[k][at]; continue
    col[nm+'_l']=D[k][at]*half[:,None]; col[nm+'_r']=D[k][at]*(1-half)[:,None]
own=lambda *a:[x+'_s' for x in a]
allow={'brow_lowerer':own('browDown'),'inner_brow_raiser':own('browInner','browOuter'),'outer_brow_raiser':own('browOuter'),'cheek_raiser':own('cheek','squint'),'lid_tightener':own('squint','cheek'),'nose_wrinkler':own('sneer','upperUp'),
 'lip_corner_puller':own('smile','dimple','stretch'),'dimpler':own('dimple','stretch','smile'),'lip_corner_depressor':own('frown','lowerDown'),'lip_stretcher':own('stretch','frown','lowerDown','dimple'),'upper_lip_raiser':own('upperUp','shrug'),'lower_lip_depressor':own('lowerDown'),
 'lip_pucker':own('pucker','press','shrug'),'lip_tightener':own('pucker','press'),'lip_pressor':own('press','dimple','roll','rollUp'),'cheek_puff':own('puff','press'),'lip_funneler_b':own('funnel','lowerDown','pucker'),'lip_funneler_t':own('funnel','upperUp','shrug','pucker'),'lip_suck_b':own('roll','press'),'lip_suck_t':own('rollUp','press'),
 'chin_raiser_b':['chin_l','chin_r','frown_l','frown_r'],'chin_raiser_t':['shrug_l','shrug_r'],'jaw_drop':['jaw','lowerDown_l','lowerDown_r','funnel_l','funnel_r','frown_l','frown_r'],'lips_toward':['close','roll_l','roll_r','rollUp_l','rollUp_r'],'mouth_right':['shift','dimple_r','press_l'],'mouth_left':['-shift','dimple_l','press_r'],'jaw_sideways_right':['shift'],'jaw_sideways_left':['-shift']}
out={}
for key,al in allow.items():
    pair=[n for n in (key+'_l',key+'_r') if n in names] or ([key[:-1]+'l'+key[-1],key[:-1]+'r'+key[-1]] if key[-2:] in('_b','_t') and key not in names else [key]); res=[]
    for nm in pair:
        side='l' if (nm.endswith('_l') or nm[-2:] in('lb','lt')) else 'r'; cs=[a.replace('_s','_'+side) for a in al]; y=E[names.index(nm)][keep].ravel(); A_=np.stack([(-col[c[1:]] if c[0]=='-' else col[c]).ravel() for c in cs],1); reg=np.eye(len(cs))*np.linalg.norm(A_,axis=0).mean()*.1
        x,_=nnls(np.r_[A_,reg],np.r_[y,np.zeros(len(cs))]); res.append((x,np.linalg.norm(A_@x-y)/np.linalg.norm(y)))
    x=np.mean([r[0] for r in res],0); out[key]={a.replace('_s',''):round(float(v),2) for a,v in zip(al,x)}; print(f"{key:22s} err {np.mean([r[1] for r in res]):.2f}",out[key])
json.dump(out,open('work/track/match.json','w'))
