import numpy as np,json,os
W=os.path.abspath('models/weights/')+'/'
z=np.load(W+'gnm/gnm_openxr_head.npz'); names=[str(n) for n in z['expression_names']]
idx=np.array(json.load(open(W+'glr/metadata.json'))['signatures'][0]['tasks'][0]['landmarks']['landmark_indices'])
G={str(n):z['vertex_groups'][i][idx]>.5 for i,n in enumerate(z['vertex_group_names'])}
if __name__=='__main__':
    print(names)
    for k,v in G.items(): print(k,v.sum(),end='; ')
    t=z['template_vertex_positions'][idx]; print('\nbounds',t.min(0),t.max(0))
    E=z['expression_basis'][:,idx]; print({n:round(float(np.linalg.norm(e,axis=1).max()*1e3),1) for n,e in zip(names,E)})
    for e in ('left_eye','right_eye'):
        v=z['template_vertex_positions'][z['vertex_groups'][list(z['vertex_group_names']).index(e)]>.5]; print(e,v.min(0),v.max(0))
